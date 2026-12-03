"""Check which public patent bulk-data URLs are reachable (HEAD only)."""
import json, pathlib, requests
base = "https://s3.amazonaws.com/data.patentsview.org/download/"
names = ["g_patent", "g_patent_abstract", "g_application", "g_cpc_current", "g_us_patent_citation"]
out = {}
for n in names:
    u = f"{base}{n}.tsv.zip"
    try:
        r = requests.head(u, timeout=30, allow_redirects=True)
        out[n] = {"url": u, "status": r.status_code, "bytes": r.headers.get("Content-Length"), "modified": r.headers.get("Last-Modified")}
    except Exception as e:  # noqa: BLE001
        out[n] = {"url": u, "error": str(e)}
pathlib.Path("data").mkdir(exist_ok=True)
pathlib.Path("data/diag.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
