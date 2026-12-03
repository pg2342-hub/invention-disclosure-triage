"""Build docs/index.html from data/results.json (layout CSS from the shared starter)."""
from __future__ import annotations

import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = "invention-disclosure-triage"
def E(text) -> str:
    """Escape for HTML, and replace en and em dashes from generated text (house style bans them)."""
    t = str(text)
    t = re.sub(r"(?<=\d)\u2013(?=\d)", " to ", t)
    t = re.sub(r"(?<=F\d)\u2013(?=F\d)", " to ", t)
    t = re.sub(r"\s*\u2014\s*", ", ", t)
    t = re.sub(r"\s*\u2013\s*", ", ", t)
    return html.escape(t)

REC = {"proceed_to_draft": "Proceed to draft", "narrow_scope": "Narrow the scope", "hold": "Hold"}


def starter_css() -> str:
    s = (ROOT / "scripts" / "starter.html").read_text()
    return re.search(r"<style>(.*?)/\* ---- page-specific", s, re.S).group(1)


PAGE_CSS = """
.cell{cursor:pointer}
.ws[hidden]{display:none}
.ws{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:16px;margin-top:8px}
.pane{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:20px 22px;min-width:0}
.pane h3{margin:0 0 4px;font:300 21px/1.25 var(--serif)}
.pane .sub{color:var(--ink-2);font-size:13px;margin:0 0 12px}
.dl dt{font:500 12px/1.3 var(--mono);color:var(--ink-2);margin-top:12px;text-transform:uppercase;letter-spacing:.04em}
.dl dd{margin:3px 0 0;font-size:15px}
.feat{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 4px}
.feat span{font:400 13px/1.35 var(--sans);border:1px solid var(--rule);border-radius:10px;padding:5px 9px;background:var(--paper)}
.feat span b{font:500 12px var(--mono);margin-right:4px}
.feat span.new{background:var(--green-wash);border-color:var(--green-wash)}
.refs{list-style:none;margin:8px 0 0;padding:0;counter-reset:r}
.refs li{counter-increment:r;padding:10px 0;border-top:1px solid var(--rule-soft)}
.refs li::before{content:counter(r);font:500 12px var(--mono);color:var(--ink-2);margin-right:8px}
.refs .pn{font:500 13px var(--mono)}
.refs .ex{font:500 11px/1 var(--mono);background:var(--green-wash);color:var(--green);border-radius:999px;padding:3px 7px;margin-left:6px;white-space:nowrap}
.refs .why{max-width:none;font-size:14px}
.refs .ft{font:400 12px var(--mono);color:var(--ink-2)}
.rec{display:inline-flex;align-items:center;min-height:28px;padding:0 12px;border-radius:999px;font:500 13px/1 var(--mono);border:1.5px solid var(--ink)}
.rec.proceed_to_draft{background:var(--green-wash);color:var(--green);border-color:var(--green-wash)}
.rec.hold{background:var(--ink);color:var(--paper)}
.missed{font-size:14px;color:var(--ink-2);margin-top:12px}
.review{font:500 12px var(--mono);color:var(--ink-2);margin-top:14px}
.curve svg{width:100%;height:auto;display:block}
.curve text{font-family:var(--sans);font-size:12px;fill:var(--ink-2);font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
#cases td.tx{min-width:260px;max-width:none}
#cases td.n,#cases td.v{white-space:nowrap}
table.t{border-collapse:collapse;width:100%;font-size:14px}
table.t th,table.t td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--rule-soft);vertical-align:top}
table.t th{font:500 12px var(--mono);color:var(--ink-2)}
@media (max-width:1000px){.ws{grid-template-columns:minmax(0,1fr)}}
"""


def squares(cases: list, setup: str, label: str) -> str:
    cells = []
    for i, c in enumerate(cases, 1):
        ok = c[setup]["passed"]
        cells.append(f'<a class="cell {"pass" if ok else "fail"}" href="#case-{i}" data-case="{i}" '
                     f'aria-label="{E(label)} case {i} {"passed" if ok else "failed"}"></a>')
    return "".join(cells)


def recall_at(cases: list, setup: str, k: int) -> float:
    g = sum(len(c["gold"]) for c in cases)
    h = sum(sum(1 for x in c["gold"] if x in c[setup]["top10"][:k]) for c in cases)
    return h / g if g else 0.0


def curve_svg(cases: list) -> str:
    W, H, L, R, T, B = 640, 260, 48, 120, 16, 36
    pw, ph = W - L - R, H - T - B
    x = lambda k: L + (k - 1) / 9 * pw
    y = lambda v: T + (1 - v) * ph
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Share of examiner-cited references found within the top k results, k from 1 to 10">']
    for v in (0, .25, .5, .75, 1):
        parts.append(f'<line x1="{L}" x2="{L+pw}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--rule-soft)"/>'
                     f'<text x="{L-8}" y="{y(v)+4:.1f}" text-anchor="end">{int(v*100)}%</text>')
    for k in (1, 5, 10):
        parts.append(f'<text x="{x(k):.1f}" y="{H-12}" text-anchor="middle">top {k}</text>')
    ends = {st: y(recall_at(cases, st, 10)) for st in ("keyword", "agent")}
    if abs(ends["keyword"] - ends["agent"]) < 16:
        hi, lo = sorted(ends, key=lambda st: ends[st])
        mid = (ends[hi] + ends[lo]) / 2
        ends[hi], ends[lo] = mid - 9, mid + 9
    for setup, color, name in (("keyword", "var(--ink)", "Keyword search"), ("agent", "var(--green)", "Triage agent")):
        pts = [(x(k), y(recall_at(cases, setup, k))) for k in range(1, 11)]
        d = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f},{py:.1f}" for i, (px, py) in enumerate(pts))
        dash = ' stroke-dasharray="5 4"' if setup == "keyword" else ""
        parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.5"{dash}/>')
        for px, py in pts:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{color}"/>')
        lx, ly = pts[-1]
        ly = ends[setup]
        parts.append(f'<text x="{lx+10:.1f}" y="{ly+4:.1f}" style="fill:{color}">{name} {round(recall_at(cases, setup, 10)*100)}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def memo_html(c: dict, pool: dict) -> str:
    m = c["agent"]["memo"]
    gold = set(c["gold"])
    new = set(m["likely_new"])
    feats = "".join(f'<span class="{"new" if f["id"] in new else ""}"><b>{E(f["id"])}</b>{E(f["text"])}</span>' for f in m["features"])
    refs = []
    for r in m["references"]:
        t = pool.get(r["pub"], {}).get("title", "")
        ex = '<span class="ex">examiner cited</span>' if r["pub"] in gold else ""
        refs.append(f'<li><span class="pn">{E(r["pub"])}</span>{ex}<div>{E(t)}</div>'
                    f'<div class="ft">Features: {E(", ".join(r["features_disclosed"]) or "none")}</div>'
                    f'<div class="why">{E(r["why"])}</div></li>')
    missed = [g for g in c["gold"] if g not in c["agent"]["top10"]]
    miss = (f'<p class="missed">Examiner cited, not in this memo: {E(", ".join(missed))}</p>' if missed
            else '<p class="missed">Every examiner-cited reference in the pool is in this memo.</p>')
    qs = "".join(f"<li>{E(q)}</li>" for q in m["questions_for_inventor"])
    return (f'<h3>Novelty memo</h3><p class="sub">{E(m["summary"])}</p>'
            f'<span class="rec {E(m["recommendation"])}">{E(REC[m["recommendation"]])}</span>'
            f'<dl class="dl"><dt>Features (shaded: no shortlisted reference appears to disclose it)</dt><dd><div class="feat">{feats}</div></dd>'
            f'<dt>Why this recommendation</dt><dd>{E(m["rationale"])}</dd>'
            f'<dt>Closest references, most relevant first</dt><dd><ol class="refs">{"".join(refs)}</ol>{miss}</dd>'
            f'<dt>Questions for the inventor</dt><dd><ul>{qs}</ul></dd></dl>'
            f'<p class="review">Status: waiting for attorney review. Nothing here is used until a reviewer signs off.</p>')


def disclosure_html(c: dict) -> str:
    d = c["disclosure"]
    rows = "".join(f"<dt>{E(k.replace('_', ' '))}</dt><dd>{E(v)}</dd>" for k, v in d.items() if k != "title")
    return (f'<h3>{E(d["title"])}</h3><p class="sub">Generated disclosure for test case {E(c["pub"])} '
            f'(priority {E(c["priority_date"])}); {c["eligible_pool"]} earlier documents in reach</p><dl class="dl">{rows}</dl>')


def main() -> None:
    res = json.loads((ROOT / "data" / "results.json").read_text())
    pool = json.loads((ROOT / "data" / "pool.json").read_text())
    meta = json.loads((ROOT / "data" / "corpus_meta.json").read_text())
    test = [c for c in res["cases"] if c["split"] == "test" and "agent" in c]
    dev = [c for c in res["cases"] if c["split"] == "dev" and "agent" in c]
    S = res["summary"]["test"]
    n = len(test)
    SL = sum(len(c["agent"]["shortlist_has"]) for c in test)

    def row(setup: str, name: str, desc: str) -> str:
        s = S[setup]
        gate = '<span class="gate go">GO</span>' if s["go"] else '<span class="gate nogo">NO-GO</span>'
        return (f'<div class="vrow"><div class="vwho"><b>{name}</b><span>{desc}</span></div>'
                f'<div class="strip" role="group" aria-label="{name}: every case" style="grid-template-columns:repeat({n},minmax(0,1fr))">{squares(test, setup, name)}</div>'
                f'<div class="vscore"><b>{s["passed"]}</b><span>of {n} passed<br>{s["found"]} of {s["gold_refs"]} references found</span></div>{gate}</div>')

    order = sorted(range(n), key=lambda i: (-len(test[i]["agent"]["hits"]), test[i]["pub"]))
    seg = "".join(f'<button type="button" role="radio" aria-checked="{"true" if j == 0 else "false"}" data-i="{i}">Case {i+1}</button>'
                  for j, i in enumerate(order[:6]))
    views = "".join(f'<div class="ws" data-view="{i}"{" hidden" if j else ""}><div class="pane">{disclosure_html(test[i])}</div>'
                    f'<div class="pane">{memo_html(test[i], pool)}</div></div>' for j, i in enumerate(order[:6]))

    rows = []
    for i, c in enumerate(test, 1):
        rows.append(f'<tr id="case-{i}"><td class="n">{i}</td><td class="tx">{E(c["disclosure"]["title"])}<div class="ch">{E(c["pub"])}, priority {E(c["priority_date"])}</div></td>'
                    f'<td class="n">{c["eligible_pool"]}</td><td class="n">{len(c["gold"])}</td>'
                    f'<td class="v {"ok" if c["keyword"]["passed"] else "bad"}">{len(c["keyword"]["hits"])} of {len(c["gold"])}</td>'
                    f'<td class="v {"ok" if c["agent"]["passed"] else "bad"}">{len(c["agent"]["hits"])} of {len(c["gold"])}</td></tr>')
    D = res["summary"]["dev"]["agent"]
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Invention disclosure triage</title>
<meta name="description" content="A triage agent found {S['agent']['found']} of {S['agent']['gold_refs']} examiner-cited references in its top 10 on {n} held-out skin care patents; keyword search alone found {S['keyword']['found']}.">
<style>{starter_css()}{PAGE_CSS}</style></head><body><main>
<div class="head"><h1>Invention disclosure triage</h1>
<p class="lead">Turns a scientist's invention disclosure into a novelty memo with cited prior art, for an IP manager or patent attorney to review. To test it, each disclosure is written from a granted US patent, and the check is whether the memo finds the references the patent examiner later cited.</p></div>
<section class="verdict" aria-labelledby="verdict-h">
<div class="vhead"><h2 id="verdict-h">Same {n} held-out cases, same gate</h2><p>Case passes: <b>top 10 hold at least half of the examiner-cited references</b>. GO: <b>at least 60% of cases pass</b></p></div>
{row("keyword", "Keyword search alone", "Top 10 by keyword match on the disclosure text")}
{row("agent", "Triage agent", "Claude plans the searches, then reads 60 shortlisted abstracts and picks 10")}
<div class="legend"><span><i class="pass"></i>Passed</span><span><i class="fail"></i>Failed</span><span>Each square is one held-out case. Select one to find it in the table.</span></div>
</section>
<div class="layout"><div class="content">
<h2 id="memo">What a reviewer gets</h2>
<p class="point">Each memo breaks the disclosure into features, maps every reference to the features it appears to disclose, and recommends proceed, narrow, or hold. References the examiner actually cited are tagged so you can see what the agent caught and what it missed.</p>
<div class="seg" role="radiogroup" aria-label="Pick a case">{seg}</div>
{views}
<h2 id="curve">How fast it finds them</h2>
<p class="point">Share of examiner-cited references found within the top k results, across all {n} held-out cases.</p>
<div class="curve">{curve_svg(test)}</div>
<p class="note">Where the misses are: the planned searches put {SL} of the {S['agent']['gold_refs']} examiner-cited references into the 60-document shortlist, and the ranking step kept {S['agent']['found']} of those in the top 10. {S['agent']['gold_refs'] - SL} were never shortlisted (a search problem) and {SL - S['agent']['found']} were shortlisted but ranked out (a ranking problem), so a deployment would tune both, starting with search.</p>
<h2 id="cases">Every held-out case</h2>
<div class="scroll"><table class="t" id="cases"><thead><tr><th>#</th><th>Disclosure</th><th>In reach</th><th>Examiner refs</th><th>Keyword</th><th>Agent</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<h2 id="limits">What this does not show</h2>
<p class="point">The search runs over a closed pool of {meta['pool']} documents (every reference cited by any of the {meta['targets']} patents), not a full patent database, so it measures ranking among close neighbors, not discovery. Examiner citations are one answer key, not the only right answer: a memo can surface a strong reference the examiner did not cite. The prompt was written while looking at {len(dev)} separate dev cases (agent {D['passed']} of {D['cases']} passed); the {n} test cases above were run once.</p>
</div>
<aside class="side" aria-label="About this build">
<nav aria-label="On this page"><a href="#memo">What a reviewer gets</a><a href="#curve">How fast it finds them</a><a href="#cases">Every held-out case</a><a href="#limits">What this does not show</a></nav>
<div><h3>Data</h3><p>Patents, abstracts, dates, and examiner flags come from public Google Patents pages, gathered by walking citation links from seven US skin care patents. The disclosures are generated by Claude from each patent's title, abstract, and description with every patent number removed; no claims are used. Nothing here comes from a company's internal files.</p></div>
<div><h3>Run it yourself</h3><p>Python 3.12 and an Anthropic API key.</p><pre>pip install -r requirements.txt
python scripts/run_eval.py --only test
python scripts/build_demo.py</pre></div>
<div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside></div></main>
<script>
document.querySelectorAll('.cell').forEach(c=>c.addEventListener('click',()=>{{
 document.querySelectorAll('#cases tr.lit').forEach(r=>r.classList.remove('lit'));
 const row=document.getElementById('case-'+c.dataset.case); row&&row.classList.add('lit');
}}));
const seg=[...document.querySelectorAll('.seg button')];
seg.forEach(b=>b.addEventListener('click',()=>{{
 seg.forEach(x=>x.setAttribute('aria-checked',String(x===b)));
 document.querySelectorAll('[data-view]').forEach(v=>v.hidden=v.dataset.view!==b.dataset.i);
}}));
</script></body></html>"""
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    import subprocess, sys
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
