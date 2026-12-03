"""Disclosure triage agent.

Step 1: keyword search narrows the eligible prior-art pool to a shortlist.
Step 2: Claude reads the disclosure and the shortlist, breaks the invention
into features, maps each reference to the features it discloses, and writes a
novelty memo for attorney review. Nothing in the memo is final: every memo is
marked for review by the IP manager or attorney before it is used.
"""
from __future__ import annotations

import os
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from .search import BM25

MODEL = os.environ.get("TRIAGE_MODEL", "claude-opus-5-5")
SHORTLIST = 40
TOP_K = 10


class Feature(BaseModel):
    id: str = Field(description="F1, F2, ...")
    text: str = Field(description="One feature of the invention, in plain words")


class RefFinding(BaseModel):
    pub: str = Field(description="Publication number exactly as given in the candidate list")
    features_disclosed: list[str] = Field(description="Feature ids this reference appears to disclose")
    why: str = Field(description="One or two sentences grounded in the reference abstract")


class Memo(BaseModel):
    summary: str
    features: list[Feature]
    references: list[RefFinding] = Field(description="Closest references, most relevant first, at most 10")
    likely_new: list[str] = Field(description="Feature ids no shortlisted reference appears to disclose")
    recommendation: Literal["proceed_to_draft", "narrow_scope", "hold"]
    rationale: str
    questions_for_inventor: list[str]


SYSTEM = """You triage invention disclosures for an in-house IP team at a consumer skin care company.
You get one disclosure and a shortlist of earlier patent documents (title and abstract only).
Your memo goes to an IP manager or patent attorney, who reviews it before anyone acts on it.

Do this:
1. Break the disclosure into 3 to 6 features that together define what is claimed to be new. Be specific (actives, amounts, ratios, forms, process steps, effects).
2. Pick up to 10 shortlisted documents closest to the disclosure, most relevant first. For each, list which features its abstract appears to disclose and say why in one or two sentences. Base this only on the text you were given.
3. List features that no shortlisted document appears to disclose.
4. Recommend proceed_to_draft (the combination looks new), narrow_scope (core features are disclosed; a narrower version may still be new), or hold (the core appears fully disclosed).
5. Write the questions the attorney should ask the inventor.

Only cite publication numbers from the shortlist. Abstracts are partial, so say "appears to" rather than asserting what a document claims."""


def eligible_pool(pool: dict, target: dict) -> set[str]:
    """References whose priority date is before the target's, excluding the target itself."""
    tp = target["priority_date"]
    return {pid for pid, r in pool.items() if pid != target["pub"] and r.get("priority_date") and r["priority_date"] < tp}


def doc_text(r: dict) -> str:
    return f"{r.get('title', '')}. {r.get('abstract', '')}"


def build_index(pool: dict) -> BM25:
    return BM25({pid: doc_text(r) for pid, r in pool.items()})


def disclosure_text(d: dict) -> str:
    return "\n".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in d.items() if k != "pub")


def keyword_rank(index: BM25, disclosure: dict, allowed: set[str], k: int) -> list[str]:
    return [pid for pid, _ in index.rank(disclosure_text(disclosure), k=k, allowed=allowed)]


def triage(client: anthropic.Anthropic, index: BM25, pool: dict, disclosure: dict, allowed: set[str]) -> tuple[Memo, list[str]]:
    shortlist = keyword_rank(index, disclosure, allowed, SHORTLIST)
    cands = "\n\n".join(
        f"[{pid}] priority {pool[pid]['priority_date']}\nTitle: {pool[pid]['title']}\nAbstract: {pool[pid]['abstract'][:1200]}"
        for pid in shortlist
    )
    msg = f"<disclosure>\n{disclosure_text(disclosure)}\n</disclosure>\n\n<shortlist>\n{cands}\n</shortlist>"
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": msg}],
        output_format=Memo,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"no memo (stop_reason={resp.stop_reason})")
    memo = resp.parsed_output
    valid = set(shortlist)
    memo.references = [r for r in memo.references if r.pub in valid][:TOP_K]
    return memo, shortlist
