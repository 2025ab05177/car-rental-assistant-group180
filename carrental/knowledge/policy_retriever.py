"""Tiny BM25 retriever over the rental-policy sections (retrieval-augmented answers with citations)."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ..config import DATA_DIR

STOP = {"the", "a", "an", "is", "are", "to", "of", "for", "and", "or", "in", "on", "at", "do", "does", "i", "my", "me",
        "you", "your", "it", "what", "how", "can", "will", "if", "be", "there", "any", "about", "tell", "explain",
        "please", "this", "that", "with", "as", "by", "from", "have", "has", "need", "want", "know", "get", "rule",
        "policy", "car", "rental", "rent", "much"}
SYN = {"license": "licence", "petrol": "fuel", "diesel": "fuel", "kilometre": "km", "kilometer": "km",
       "kilometres": "km", "kilometers": "km", "kms": "km", "mileage": "km", "cancel": "cancellation",
       "cancelled": "cancellation", "cancelling": "cancellation", "canceling": "cancellation",
       "delay": "late", "delayed": "late", "overdue": "late", "lateness": "late", "penalty": "charge",
       "charges": "charge", "fees": "charge", "fee": "charge", "refundable": "refund", "young": "age",
       "old": "age", "minimum": "min", "maximum": "max", "documents": "document", "extend": "extension"}


def _stem(w: str) -> str:
    for suf in ("ations", "ation", "ings", "ing", "edly", "ed", "ies", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        w = SYN.get(w, w)
        if w in STOP:
            continue
        out.append(_stem(SYN.get(w, w)))
    return out


class PolicyRetriever:
    def __init__(self, path: Path = DATA_DIR / "policies.json", min_score: float = 1.2):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.title = raw["title"]
        self.sections = raw["sections"]
        self.min_score = min_score
        self.docs = [tokenize(s["title"] + " " + s["text"]) + 2 * tokenize(s.get("keywords", "")) for s in self.sections]
        self.df = Counter(t for d in self.docs for t in set(d))
        self.avg = sum(len(d) for d in self.docs) / len(self.docs)

    def _score(self, q: list[str], doc: list[str], k1: float = 1.5, b: float = 0.75) -> float:
        n, tf, s = len(self.docs), Counter(doc), 0.0
        for t in set(q):
            if t not in tf:
                continue
            idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
            s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(doc) / self.avg))
        return s

    def search(self, query: str, k: int = 2) -> list[dict]:
        q = tokenize(query)
        scored = sorted(((self._score(q, d), s) for d, s in zip(self.docs, self.sections)), key=lambda x: -x[0])
        if not scored or scored[0][0] < self.min_score:
            return []
        best = scored[0][0]
        return [dict(s, score=round(sc, 2)) for sc, s in scored[:k] if sc >= 0.6 * best and sc >= self.min_score]
