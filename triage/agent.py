"""Disclosure triage agent.

Step 1: Claude reads the disclosure and writes several keyword searches, one
per angle of the invention (actives, form, process, effect).
Step 2: each search runs over the eligible prior-art pool; the results are
fused into one shortlist.
Step 3: Claude reads the disclosure and the shortlist, breaks the invention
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
SHORTLIST = 60
PER_QUERY = 25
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


class SearchPlan(BaseModel):
    queries: list[str] = Field(description="4 to 6 keyword searches, each 4 to 12 words, each on a different angle")


PLAN_SYSTEM = """You plan a prior-art search for an invention disclosure from a skin care R&D team.
Write 4 to 6 keyword searches over patent titles and abstracts, each on a different angle of the invention:
the key actives or ingredients, the product form or delivery system, the process, the claimed effect, and
the closest generic category. Use the words patent abstracts use (include synonyms and chemical names)."""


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


def _parse(client: anthropic.Anthropic, system: str, content: str, schema, effort: str):
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=system,
        thinking={"type": "adaptive"},
        output_config={"effort": effort},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": content}],
        output_format=schema,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"no output (stop_reason={resp.stop_reason})")
    return resp.parsed_output


def fuse(rankings: list[list[str]], k: int, c: int = 60) -> list[str]:
    """Reciprocal rank fusion of several ranked lists."""
    score: dict[str, float] = {}
    for ranking in rankings:
        for i, pid in enumerate(ranking):
            score[pid] = score.get(pid, 0.0) + 1.0 / (c + i + 1)
    return [pid for pid, _ in sorted(score.items(), key=lambda x: (-x[1], x[0]))][:k]


def plan_and_search(client: anthropic.Anthropic, index: BM25, disclosure: dict, allowed: set[str]) -> tuple[list[str], list[str]]:
    plan = _parse(client, PLAN_SYSTEM, f"<disclosure>\n{disclosure_text(disclosure)}\n</disclosure>", SearchPlan, "low")
    rankings = [[pid for pid, _ in index.rank(q, k=PER_QUERY, allowed=allowed)] for q in plan.queries]
    rankings.append(keyword_rank(index, disclosure, allowed, PER_QUERY))
    return plan.queries, fuse(rankings, SHORTLIST)


def triage(client: anthropic.Anthropic, index: BM25, pool: dict, disclosure: dict, allowed: set[str]) -> tuple[Memo, list[str], list[str]]:
    queries, shortlist = plan_and_search(client, index, disclosure, allowed)
    cands = "\n\n".join(
        f"[{pid}] priority {pool[pid]['priority_date']}\nTitle: {pool[pid]['title']}\nAbstract: {pool[pid]['abstract'][:1200]}"
        for pid in shortlist
    )
    msg = f"<disclosure>\n{disclosure_text(disclosure)}\n</disclosure>\n\n<shortlist>\n{cands}\n</shortlist>"
    memo = _parse(client, SYSTEM, msg, Memo, "medium")
    valid = set(shortlist)
    memo.references = [r for r in memo.references if r.pub in valid][:TOP_K]
    return memo, shortlist, queries
