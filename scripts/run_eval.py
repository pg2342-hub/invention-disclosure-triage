"""Recall check: does triage surface the references the examiner later cited?

For each target, the ground truth is the set of examiner-cited references that
are in the pool and have an earlier priority date. A setup "finds" a reference
when it appears in that setup's top 10. A case passes at recall of at least
half. Two setups run on the same cases: keyword search alone (top 10 by BM25 on
the disclosure text) and the triage agent (Claude plans several searches,
the fused shortlist of 60 goes back to Claude, which picks the top 10).

Cases are split once by publication number: the first 6 in sorted order are a
dev set used while writing the prompt; the rest are the test set, reported
separately and never used for tuning.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import anthropic

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from triage import agent  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
PASS_RECALL = 0.5
GATE_SHARE = 0.6  # set before the test set was run: GO when at least 60% of cases pass
N_DEV = 6


def truth(target: dict, allowed: set[str]) -> tuple[list[str], list[str]]:
    ex = [c["pub"] for c in target["citations"] if c["examiner"]]
    return [p for p in ex if p in allowed], [p for p in ex if p not in allowed]


def score(found: list[str], gold: list[str]) -> dict:
    hit = [g for g in gold if g in found]
    rec = len(hit) / len(gold) if gold else None
    ranks = [found.index(g) + 1 for g in hit]
    return {"hits": hit, "recall": rec, "passed": rec is not None and rec >= PASS_RECALL, "ranks": ranks}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--keyword-only", action="store_true")
    args = ap.parse_args()

    targets = sorted(json.loads((DATA / "targets.json").read_text()), key=lambda t: t["pub"])
    pool = json.loads((DATA / "pool.json").read_text())
    disclosures = json.loads((DATA / "disclosures.json").read_text())
    index = agent.build_index(pool)
    client = None if args.keyword_only else anthropic.Anthropic()
    out_path = DATA / "results.json"
    prev = json.loads(out_path.read_text()) if out_path.exists() else {}
    prev_cases = {c["pub"]: c for c in prev.get("cases", [])}

    cases = []
    for i, t in enumerate(targets):
        split = "dev" if i < N_DEV else "test"
        if t["pub"] not in disclosures:
            continue
        allowed = agent.eligible_pool(pool, t)
        gold, excluded = truth(t, allowed)
        if not gold:
            continue
        d = disclosures[t["pub"]]
        kw = agent.keyword_rank(index, d, allowed, agent.TOP_K)
        case = {
            "pub": t["pub"], "split": split, "title": t["title"], "priority_date": t["priority_date"],
            "disclosure": d, "gold": gold, "gold_excluded": excluded, "eligible_pool": len(allowed),
            "keyword": {"top10": kw, **score(kw, gold)},
        }
        run_agent = client is not None and (args.only == "all" or args.only == split)
        if run_agent:
            memo, shortlist, queries = agent.triage(client, index, pool, d, allowed)
            top = [r.pub for r in memo.references]
            case["agent"] = {"top10": top, **score(top, gold), "memo": memo.model_dump(), "queries": queries,
                             "shortlist_size": len(shortlist), "shortlist_has": [g for g in gold if g in shortlist]}
            print(f"{split} {t['pub']}: keyword {case['keyword']['recall']:.2f}  agent {case['agent']['recall']:.2f}", flush=True)
        elif t["pub"] in prev_cases and "agent" in prev_cases[t["pub"]]:
            case["agent"] = prev_cases[t["pub"]]["agent"]
        cases.append(case)

    def summary(split: str, setup: str) -> dict:
        cs = [c for c in cases if c["split"] == split and setup in c]
        g = sum(len(c["gold"]) for c in cs)
        h = sum(len(c[setup]["hits"]) for c in cs)
        passed = sum(c[setup]["passed"] for c in cs)
        return {"cases": len(cs), "passed": passed, "gold_refs": g, "found": h,
                "micro_recall": round(h / g, 3) if g else None,
                "go": bool(cs) and passed >= GATE_SHARE * len(cs)}

    res = {
        "rule": f"A case passes when the top {agent.TOP_K} include at least {int(PASS_RECALL*100)}% of the examiner-cited references in the pool.",
        "gate": f"GO when at least {int(GATE_SHARE*100)}% of cases pass.",
        "model": agent.MODEL,
        "summary": {s: {k: summary(s, k) for k in ("keyword", "agent")} for s in ("dev", "test")},
        "cases": cases,
    }
    out_path.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["summary"], indent=1))


if __name__ == "__main__":
    main()
