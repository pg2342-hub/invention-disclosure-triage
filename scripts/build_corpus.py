"""Build the closed test corpus from public Google Patents pages.

Targets are found by walking citation links outward from a few seed patents
(US skin care patents found by a web search), keeping granted US patents in
skin care CPC groups with at least three examiner-cited references. The pool
is every reference cited on any target (examiner and applicant), so each
target's references sit among the other targets' references from the same field.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
from collections import deque

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from triage import gpatents  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
SEEDS = ["US11083683B2", "US11497697B2", "US11001607B2", "US11103443B2",
         "US11571378B2", "US11110049B2", "US11052032B2"]
GRANTED_US = re.compile(r"^US\d{7,8}B[12]$")
CPC_OK = ("A61Q19", "A61K8")
PRIORITY_RANGE = ("2012-01-01", "2022-12-31")


MAX_CITATIONS = 80  # skip patents whose applicants listed hundreds of references


def eligible_examiner_refs(p: dict) -> list[str]:
    """Examiner-cited references with a priority date before the patent's own."""
    return [c["pub"] for c in p["citations"] if c["examiner"] and c["priority_date"] and c["priority_date"] < p["priority_date"]]


def family_key(p: dict) -> tuple:
    return (p["priority_date"], tuple(sorted(eligible_examiner_refs(p))))


def is_target(p: dict) -> bool:
    ex = eligible_examiner_refs(p)
    return (
        bool(GRANTED_US.match(p["pub"]))
        and any(c.startswith(CPC_OK) for c in p["cpcs"])
        and PRIORITY_RANGE[0] <= p["priority_date"] <= PRIORITY_RANGE[1]
        and len(ex) >= 3
        and len(p["citations"]) <= MAX_CITATIONS
        and bool(p["abstract"])
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", type=int, default=24)
    ap.add_argument("--max-fetch", type=int, default=450)
    args = ap.parse_args()

    queue, seen, targets, fetched = deque(SEEDS), set(SEEDS), [], 0
    while queue and len(targets) < args.targets and fetched < args.max_fetch:
        pub = queue.popleft()
        try:
            p = gpatents.get_patent(pub)
            fetched += 1
        except Exception as e:  # noqa: BLE001
            print("skip", pub, e, flush=True)
            continue
        if is_target(p) and family_key(p) not in {family_key(t) for t in targets}:
            targets.append(p)
            print(f"target {pub} ({p['priority_date']}): {sum(c['examiner'] for c in p['citations'])} examiner refs", flush=True)
        for c in p["cited_by"] + p["citations"]:
            n = c["pub"]
            if GRANTED_US.match(n) and n not in seen:
                seen.add(n)
                queue.append(n)
    print(f"{len(targets)} targets after {fetched} fetches", flush=True)

    target_ids = {t["pub"] for t in targets}
    ref_ids: list[str] = []
    for t in targets:
        for c in t["citations"]:
            if c["pub"] not in target_ids and c["pub"] not in ref_ids:
                ref_ids.append(c["pub"])
    print(f"{len(ref_ids)} unique cited references", flush=True)

    pool, failed = {}, []
    for i, pub in enumerate(ref_ids):
        try:
            r = gpatents.get_patent(pub)
            pool[pub] = {k: r[k] for k in ("pub", "title", "abstract", "priority_date", "publication_date", "assignee", "cpcs")}
        except Exception as e:  # noqa: BLE001
            failed.append(pub)
            print("ref fail", pub, e, flush=True)
        if i % 50 == 0:
            print(f"refs {i}/{len(ref_ids)}", flush=True)

    DATA.mkdir(exist_ok=True)
    keep = ("pub", "title", "abstract", "priority_date", "publication_date", "assignee", "cpcs", "first_claim", "description_excerpt", "citations")
    (DATA / "targets.json").write_text(json.dumps([{k: t[k] for k in keep} for t in targets], indent=1))
    (DATA / "pool.json").write_text(json.dumps(pool, indent=1))
    (DATA / "corpus_meta.json").write_text(json.dumps({
        "built": dt.date.today().isoformat(),
        "source": "Google Patents public /patent/ pages",
        "seeds": SEEDS, "target_rule": {"granted_us": True, "cpc_prefix": CPC_OK, "priority_range": PRIORITY_RANGE, "min_earlier_examiner_refs": 3, "max_citations": MAX_CITATIONS, "one_per_family": True},
        "targets": len(targets), "pages_fetched_for_targets": fetched,
        "pool": len(pool), "pool_fetch_failed": failed,
    }, indent=1))


if __name__ == "__main__":
    main()
