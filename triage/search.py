"""Small BM25 keyword search over title + abstract (no external index)."""
from __future__ import annotations

import math
import re
from collections import Counter

_STOP = set("""a an the of and or to in on for with by from at as is are was were be been this that these those
it its into which wherein thereof such said can may also than more less one two first second about having comprising
composition compositions method methods use using used skin""".split())


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z][a-z0-9\-]{2,}", text.lower()) if t not in _STOP]


class BM25:
    def __init__(self, docs: dict[str, str], k1: float = 1.5, b: float = 0.75):
        self.ids = list(docs)
        self.toks = [tokens(docs[i]) for i in self.ids]
        self.k1, self.b = k1, b
        self.avg = sum(map(len, self.toks)) / max(1, len(self.toks))
        df = Counter()
        for t in self.toks:
            df.update(set(t))
        n = len(self.toks)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        self.tf = [Counter(t) for t in self.toks]

    def rank(self, query: str, k: int = 10, allowed: set[str] | None = None) -> list[tuple[str, float]]:
        q = set(tokens(query))
        scores = []
        for i, pid in enumerate(self.ids):
            if allowed is not None and pid not in allowed:
                continue
            tf, dl, s = self.tf[i], len(self.toks[i]), 0.0
            for w in q:
                if w in tf:
                    f = tf[w]
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avg))
            scores.append((pid, s))
        scores.sort(key=lambda x: (-x[1], x[0]))
        return scores[:k]
