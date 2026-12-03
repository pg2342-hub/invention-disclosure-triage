"""Check robots.txt and one public patent page on Google Patents (plain client, no spoofing)."""
import json, pathlib, requests
H = {"User-Agent": "invention-disclosure-triage/0.1 (research demo)"}
out = {}
r = requests.get("https://patents.google.com/robots.txt", headers=H, timeout=30)
out["robots"] = {"status": r.status_code, "text": r.text[:3000]}
r = requests.get("https://patents.google.com/patent/US10000000B2/en", headers=H, timeout=30)
out["page"] = {"status": r.status_code, "len": len(r.text), "has_backwardReferences": "backwardReferences" in r.text,
               "has_examinerCited": "examinerCited" in r.text, "has_citedBy": "forwardReferences" in r.text}
pathlib.Path("data").mkdir(exist_ok=True)
pathlib.Path("data/diag.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1)[:4000])
