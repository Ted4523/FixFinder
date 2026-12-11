"""Local BM25 retrieval over troubleshooting passages, followed by metadata reranking."""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SNAPSHOT_YEAR = 2026
LIBRARIES = ("numpy", "pandas")
WORD = re.compile(r"[a-zA-Z_][\w]*(?:\.[a-zA-Z_][\w]*)*")
ENV = re.compile(r"\b(numpy|pandas)\s*(?:==|=|\s+v?)\s*(\d+(?:\.\d+){0,2})(?![.\w])", re.I)
STOP = set("a an and after as at by for from has in is it of on or the to when with while no does not my line file traceback recent most call last".split())
GENERIC = set("pandas numpy error typeerror attributeerror valueerror futurewarning deprecationwarning module object unexpected argument keyword attribute got function missing using fails".split())


def version_key(value):
    if not re.fullmatch(r"\d{1,4}(?:\.\d{1,4}){0,2}", value):
        raise ValueError("Enter a stable release such as 2.1 or 1.24.4.")
    return tuple(int(n) for n in (value.split(".") + ["0", "0"])[:3])


def terms(text):
    words = []
    for match in WORD.findall(text.lower()):
        parts = match.split(".")
        if parts[0] == "np":
            parts[0] = "numpy"
        elif parts[0] == "pd":
            parts[0] = "pandas"
        if len(parts) > 1:
            words.append(".".join(parts))
        words.extend(p for p in parts if p not in STOP)
    return words


class Index:
    def __init__(self, records=None):
        if records is None:
            records = json.loads((DATA / "documents.json").read_text(encoding="utf8"))
        self.docs = {d["id"]: d for d in records}
        if not records or len(records) != len(self.docs):
            raise ValueError("The corpus must contain nonempty, unique records.")
        self.postings = defaultdict(dict)
        self.lengths = {}
        for d in records:
            tokens = terms(" ".join([d["title"], d["title"], d["symptom"], d["fix"], d["example"]]))
            self.lengths[d["id"]] = len(tokens)
            for term, freq in Counter(tokens).items():
                self.postings[term][d["id"]] = freq
        self.average = sum(self.lengths.values()) / len(records)
        self.idf = {term: math.log1p((len(records) - len(posting) + 0.5) / (len(posting) + 0.5))
                    for term, posting in self.postings.items()}

    def search(self, query, library="", version=""):
        query = query.strip()
        if not query or len(query) > 8000:
            raise ValueError("Enter an error or stack trace between 1 and 8,000 characters.")
        if library and library not in LIBRARIES:
            raise ValueError("Choose pandas, NumPy, or both libraries.")
        # Explicit controls win. Only infer from an unambiguous package/version pair.
        envs = {(pkg.lower(), v) for pkg, v in ENV.findall(query) if not library or pkg.lower() == library}
        if len(envs) == 1:
            pkg, v = next(iter(envs))
            library, version = library or pkg, version or v
        if version and not library:
            raise ValueError("Choose the library whose version you entered.")
        target = version_key(version) if version else None
        lines = [s for s in ENV.sub(" ", query).splitlines()
                 if not s.strip().startswith(('File "', "Traceback (")) and not s.strip().startswith("^")]
        tokens = set(terms(" ".join(lines)))
        scores = defaultdict(float)
        anchors = set()
        for token in sorted(tokens):
            for doc_id, tf in self.postings.get(token, {}).items():
                if library and self.docs[doc_id]["library"] != library:
                    continue
                if token not in GENERIC:
                    anchors.add(doc_id)
                length_ratio = self.lengths[doc_id] / self.average
                scores[doc_id] += self.idf[token] * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length_ratio))
        ordered = sorted(anchors, key=lambda i: (-scores[i], i))[:50]
        baseline = []
        for doc_id in ordered:
            d = self.docs[doc_id]
            label = "Version unspecified"
            bonus = 0
            if target is not None:
                fits = version_key(d["minimum"]) <= target < version_key(d["before"])
                label = "In documented range" if fits else "Outside documented range"
                bonus = 0.30 if fits else -0.30
            closed = 0.04 if d["status"] == "closed" else 0
            recency = 0.04 / (1 + max(0, SNAPSHOT_YEAR - d["source_year"]))
            base = scores[doc_id]
            combined = base / scores[ordered[0]] + bonus + closed + recency
            baseline.append(dict(doc=d, bm25=base, score=combined, version_label=label))
        aware = sorted(baseline, key=lambda r: (-r["score"], -r["bm25"], r["doc"]["id"]))
        return dict(baseline=baseline, aware=aware, library=library, version=version)
