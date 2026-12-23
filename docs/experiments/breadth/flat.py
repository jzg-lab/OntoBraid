"""Reproduce the graph scoring rule without graph storage for causal attribution."""

import ijson
import math
from shared import W, WORD, collections, json, words


def rank(texts, query):
    terms = dict.fromkeys(words(query))
    docs = []
    length = []
    for text in texts:
        tokens = WORD.findall(text.lower())
        length.append(len(tokens))
        docs.append(collections.Counter(t for t in tokens if t in terms))
    n = len(docs)
    avg = max(1, sum(length) / n)
    scores = [0.0] * n
    for term in terms:
        df = sum(term in row for row in docs)
        weight = math.log((n + 1) / (df + 0.5))
        for i, row in enumerate(docs):
            if term in row:
                tf = row[term]
                scores[i] += (
                    weight * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length[i] / avg))
                )
    return sorted(
        (i for i in range(n) if scores[i] > 0),
        key=lambda i: (scores[i], i),
        reverse=True,
    )[:10]


if __name__ == "__main__":
    totals = {}
    for tag, name in [("small", "long-s-mirror.json"), ("medium", "long-m.json")]:
        count = 0
        different = []
        with (W / name).open("rb") as f, (W / (tag + ".jsonl")).open() as ref:
            for i, (r, x) in enumerate(
                zip(ijson.items(f, "item"), map(json.loads, ref), strict=True)
            ):
                texts = [
                    " ".join(t["content"] for t in h if t["role"] == "user")
                    for h in r["haystack_sessions"]
                ]
                order = rank(texts, r["question"])
                if order != x["weighted"]["top"]:
                    different.append(i)
                count += 1
        assert count == 500
        totals[tag] = {"n": count, "different": different}
        print(tag, totals[tag], flush=True)
    with (W / "flat.json").open("x") as f:
        json.dump(totals, f)
