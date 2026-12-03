import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from triage import agent, gpatents  # noqa: E402
from triage.search import BM25  # noqa: E402
from scripts.run_eval import score, truth  # noqa: E402

HTML = """<html><body>
<span itemprop="title">Topical retinol emulsion</span>
<time itemprop="priorityDate" datetime="2018-03-01">2018-03-01</time>
<time itemprop="publicationDate" datetime="2021-05-04">2021-05-04</time>
<section itemprop="abstract"><div class="abstract">A stable emulsion with encapsulated retinol.</div></section>
<section itemprop="claims"><div class="claim">1. A composition comprising retinol.</div></section>
<section itemprop="description">Background text here.</section>
<ul itemprop="classifications"><li><span itemprop="Code">A61Q19/08</span></li></ul>
<table>
<tr itemprop="backwardReferences"><td><span itemprop="publicationNumber">US1234567A</span><span itemprop="examinerCited">*</span></td>
<td itemprop="priorityDate">2010-01-01</td><td itemprop="publicationDate">2012-01-01</td><td itemprop="title">Old retinol cream</td></tr>
<tr itemprop="backwardReferences"><td><span itemprop="publicationNumber">WO2015000001A1</span></td>
<td itemprop="priorityDate">2014-01-01</td><td itemprop="publicationDate">2015-01-01</td><td itemprop="title">Peptide serum</td></tr>
</table></body></html>"""


def test_parse_patent():
    p = gpatents.parse_patent(HTML, "US999B2")
    assert p["title"] == "Topical retinol emulsion"
    assert p["priority_date"] == "2018-03-01"
    assert p["abstract"].startswith("A stable emulsion")
    assert p["cpcs"] == ["A61Q19/08"]
    assert [c["pub"] for c in p["citations"]] == ["US1234567A", "WO2015000001A1"]
    assert [c["examiner"] for c in p["citations"]] == [True, False]


def test_bm25_ranks_matching_doc_first():
    idx = BM25({"a": "encapsulated retinol emulsion stability", "b": "hair dye oxidation", "c": "retinol"})
    assert idx.rank("retinol emulsion", k=1)[0][0] == "a"
    assert [p for p, _ in idx.rank("retinol", k=3, allowed={"b"})] == ["b"]


def test_eligible_pool_uses_priority_date():
    pool = {"old": {"priority_date": "2010-01-01"}, "new": {"priority_date": "2019-01-01"}, "T": {"priority_date": "2000-01-01"}}
    assert agent.eligible_pool(pool, {"pub": "T", "priority_date": "2018-03-01"}) == {"old"}


def test_truth_and_score():
    t = {"citations": [{"pub": "A", "examiner": True}, {"pub": "B", "examiner": True}, {"pub": "C", "examiner": False}, {"pub": "D", "examiner": True}]}
    gold, excluded = truth(t, {"A", "B", "C"})
    assert gold == ["A", "B"] and excluded == ["D"]
    s = score(["X", "B", "Y"], gold)
    assert s["recall"] == 0.5 and s["passed"] and s["ranks"] == [2]
    assert not score(["X"], gold)["passed"]


def test_fuse_prefers_docs_ranked_high_in_many_lists():
    assert agent.fuse([["a", "b", "c"], ["b", "a"], ["b"]], k=2) == ["b", "a"]
