# Invention disclosure triage

Turns a scientist's invention disclosure into a novelty memo with cited prior art, for an IP manager or patent attorney to review, and checks whether the memo finds the references a patent examiner later cited.

Demo: https://pranavgudise.dev/invention-disclosure-triage/

## How it works
1. Claude reads the disclosure and plans 4 to 6 keyword searches, one per angle of the invention.
2. Each search runs (BM25) over the earlier documents in the pool; the results are fused into a 60-document shortlist.
3. Claude reads the shortlisted abstracts, breaks the disclosure into features, maps each reference to the features it appears to disclose, and recommends proceed, narrow, or hold. Every memo is a draft for human review.

## The recall check
- 24 granted US skin care patents (CPC A61Q19 or A61K8), found by walking citation links from seven seed patents on public Google Patents pages (`/patent/` pages only, as robots.txt allows).
- For each patent, Claude writes an inventor-style disclosure from the title, abstract, and description, skipping the background section and removing every patent number. Claims are not used.
- The pool is every reference cited by any of the 24 patents. A reference is eligible only if its priority date is earlier than the patent's.
- Answer key: the examiner-cited references in the pool. A case passes when the top 10 hold at least half of them; GO when at least 60% of cases pass (both fixed before the test run).
- Split: the first 6 patents by number are a dev set used while writing prompts; the other 18 are the test set, run once.

Results (test set, 18 cases): keyword search alone found 12 of 101 examiner-cited references in its top 10 (1 case passed); the triage agent found 29 of 101 (4 cases passed). Both are NO-GO under the gate. See the demo page for every memo and the breakdown of misses.

## Run it
```
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
python scripts/build_corpus.py      # about 25 minutes, one request per second
python scripts/make_disclosures.py
python scripts/run_eval.py --only test
python scripts/build_demo.py
pytest -q
```

## Limits
The pool is closed (the references cited by these 24 patents), so this measures ranking among close neighbors, not discovery across a full patent database. Examiner citations are one answer key, not the only right answer.
