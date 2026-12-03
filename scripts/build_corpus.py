"""Build the closed test corpus from public Google Patents pages.

Targets: granted US patents in one skin care CPC group with at least three
examiner-cited references. Pool: every reference cited on any target
(examiner and applicant), so each target's references sit among the others'
references from the same technical field.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from triage import gpatents  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"

QUERY = {
    "cpc": "A61Q19/08",
    "country": "US",
    "status": "GRANT",
    "type": "PATENT",
    "language": "ENGLISH",
    "after": "priority:20170101",
    "before": "priority:20201231",
    "num": "100",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", type=int, default=24)
    ap.add_argument("--max-candidates", type=int, default=80)
    ap.add_argument("--probe", action="store_true", help="fetch a few pages and print the parse")
    args = ap.parse_args()

    cands = gpatents.search(QUERY, pages=1)
    print(f"search returned {len(cands)} candidates", flush=True)
    if args.probe:
        DATA.mkdir(exist_ok=True)
        sample = [gpatents.get_patent(p) for p in cands[:2]]
        (DATA / "probe.json").write_text(json.dumps({"candidates": cands[:20], "sample": sample}, indent=2))
        return

    targets = []
    for pub in cands[: args.max_candidates]:
        try:
            p = gpatents.get_patent(pub)
        except Exception as e:  # noqa: BLE001
            print("skip", pub, e, flush=True)
            continue
        ex = [c for c in p["citations"] if c["examiner"]]
        if len(ex) >= 3 and p["abstract"] and p["priority_date"]:
            targets.append(p)
            print(f"target {pub}: {len(ex)} examiner refs, {len(p['citations'])} total", flush=True)
        if len(targets) >= args.targets:
            break

    target_ids = {t["pub"] for t in targets}
    ref_ids: list[str] = []
    for t in targets:
        for c in t["citations"]:
            if c["pub"] not in target_ids and c["pub"] not in ref_ids:
                ref_ids.append(c["pub"])
    print(f"{len(targets)} targets, {len(ref_ids)} unique cited references", flush=True)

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
    slim_targets = [{k: t[k] for k in ("pub", "title", "abstract", "priority_date", "publication_date", "assignee", "cpcs", "first_claim", "description_excerpt", "citations")} for t in targets]
    (DATA / "targets.json").write_text(json.dumps(slim_targets, indent=1))
    (DATA / "pool.json").write_text(json.dumps(pool, indent=1))
    (DATA / "corpus_meta.json").write_text(json.dumps({
        "built": dt.date.today().isoformat(),
        "source": "Google Patents public pages (patents.google.com)",
        "query": QUERY,
        "targets": len(slim_targets),
        "pool": len(pool),
        "pool_fetch_failed": failed,
    }, indent=1))


if __name__ == "__main__":
    main()
