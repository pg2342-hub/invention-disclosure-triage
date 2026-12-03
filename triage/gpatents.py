"""Fetch and parse public patent pages from Google Patents.

Only public bibliographic data is read: title, abstract, dates, CPC codes,
description excerpt, and the backward citation table (with the examiner flag).
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse

import requests
from bs4 import BeautifulSoup

BASE = "https://patents.google.com"
HEADERS = {"User-Agent": "invention-disclosure-triage/0.1 (research demo)"}
_session = requests.Session()
_session.headers.update(HEADERS)


def _get(url: str, tries: int = 4, pause: float = 1.0) -> requests.Response:
    last = None
    for i in range(tries):
        r = _session.get(url, timeout=30)
        if r.status_code == 200:
            time.sleep(pause)
            return r
        last = r
        time.sleep(pause * (2 ** (i + 1)))
    raise RuntimeError(f"GET {url} -> {last.status_code if last else 'n/a'}")


def search(params: dict, pages: int = 1) -> list[str]:
    """Return publication numbers from the Google Patents search endpoint."""
    out: list[str] = []
    for page in range(pages):
        q = dict(params)
        q["page"] = str(page)
        inner = urllib.parse.urlencode(q)
        url = f"{BASE}/xhr/query?url={urllib.parse.quote(inner)}&exp="
        data = _get(url).json()
        for cluster in data.get("results", {}).get("cluster", []):
            for res in cluster.get("result", []):
                pn = res.get("patent", {}).get("publication_number")
                if pn:
                    out.append(pn)
    return out


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip() if node else ""


def parse_patent(html: str, pub: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup.find(attrs={"itemprop": "title"}))
    abstract = _text(soup.select_one('section[itemprop="abstract"]'))
    abstract = re.sub(r"^Abstract\s*", "", abstract)
    pri = soup.find("time", attrs={"itemprop": "priorityDate"})
    pubd = soup.find("time", attrs={"itemprop": "publicationDate"})
    desc = _text(soup.select_one('section[itemprop="description"]'))
    desc = re.sub(r"^Description\s*", "", desc)
    claims_sec = soup.select_one('section[itemprop="claims"]')
    first_claim = ""
    if claims_sec:
        c = claims_sec.select_one(".claim")
        first_claim = _text(c)
    cpcs = sorted({_text(s) for s in soup.select('[itemprop="classifications"] [itemprop="Code"]') if _text(s)})
    assignee = _text(soup.find(attrs={"itemprop": "assigneeOriginal"}))

    def refs(prop: str) -> list[dict]:
        rows = []
        for tr in soup.find_all("tr", attrs={"itemprop": prop}):
            num = _text(tr.find(attrs={"itemprop": "publicationNumber"}))
            if not num:
                continue
            ex = tr.find(attrs={"itemprop": "examinerCited"})
            rows.append({
                "pub": num,
                "examiner": bool(ex and "*" in _text(ex)),
                "priority_date": _text(tr.find(attrs={"itemprop": "priorityDate"})),
                "publication_date": _text(tr.find(attrs={"itemprop": "publicationDate"})),
                "title": _text(tr.find(attrs={"itemprop": "title"})),
            })
        return rows

    return {
        "pub": pub,
        "title": title,
        "abstract": abstract,
        "priority_date": pri.get("datetime", _text(pri)) if pri else "",
        "publication_date": pubd.get("datetime", _text(pubd)) if pubd else "",
        "assignee": assignee,
        "cpcs": cpcs,
        "first_claim": first_claim,
        "description_excerpt": desc[:6000],
        "citations": refs("backwardReferences"),
        "family_citations": refs("backwardReferencesFamily"),
    }


def get_patent(pub: str) -> dict:
    html = _get(f"{BASE}/patent/{pub}/en").text
    return parse_patent(html, pub)


if __name__ == "__main__":
    import sys
    print(json.dumps(get_patent(sys.argv[1]), indent=2)[:4000])
