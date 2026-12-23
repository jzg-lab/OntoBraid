"""Transfer test on unmodified HotpotQA distractor validation paragraphs."""

import hashlib, math, sys, collections
import pyarrow.parquet as pq
from lab import W, write, rows
from shared import WORD, words

P = W / "hotpot.parquet"


def dataset(columns):
    if (
        hashlib.sha256(P.read_bytes()).hexdigest()
        != "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6"
    ):
        raise ValueError("unexpected input")
    return pq.read_table(P, columns=columns).to_pylist()


def norm(s):
    return " " + " ".join(WORD.findall(s.lower())) + " "


def predict(question, context):
    titles = context["title"]
    names = [norm(t) for t in titles]
    bodies = [norm(" ".join(s)) for s in context["sentences"]]
    # Title-weighted BM25 is deliberately a strong, graph-free baseline.
    doc = [
        collections.Counter(words(t + " " + t + " " + b))
        for t, b in zip(titles, bodies, strict=True)
    ]
    lens = [sum(c.values()) for c in doc]
    n = len(doc)
    avg = max(sum(lens) / n, 1)
    query = list(dict.fromkeys(words(question)))
    weights = {w: math.log((n + 1) / (sum(w in c for c in doc) + 0.5)) for w in query}
    scores = [
        sum(
            weights[w] * c[w] * 2.2 / (c[w] + 1.2 * (0.25 + 0.75 * length / avg))
            for w in query
        )
        for c, length in zip(doc, lens, strict=True)
    ]
    rank = sorted(range(n), key=lambda i: (-scores[i], i))
    a, b = rank[:2]
    q = norm(question)

    # True title mentions are discovered solely from candidate text.
    def links(src):
        return [
            i
            for i in rank
            if i != src and len(names[i].strip()) >= 3 and names[i] in bodies[src]
        ]

    direct = links(a)
    reverse = [i for i in rank if a in links(i)]
    shuffled = links(rank[-1])
    alt = next((i for i in shuffled if i != a), b)
    forced = direct[0] if direct else b
    # Only intervene when one title is explicit, the other isn't, and either
    # a unique bridge exists, or the candidate already ranks in the top four.
    candidate = next(iter(direct or reverse), b)
    allowed = (
        names[a] in q
        and names[b] not in q
        and (len(direct or reverse) == 1 or candidate in rank[:4])
    )
    gated = candidate if allowed else b
    return dict(
        order=rank, forced=forced, redirect=alt, gated=gated, linked=bool(direct)
    )


def run():
    data = dataset(["context", "question"])
    assert len(data) == 7405
    predictions = [predict(**r) for r in data]
    write(W / "hp.pred", predictions)


def evaluate():
    gold = dataset(["context", "supporting_facts", "type"])
    records = []
    for i, (t, p) in enumerate(zip(gold, rows(W / "hp.pred"), strict=True)):
        expected = set(t["supporting_facts"]["title"])
        docs = t["context"]["title"]
        a, b = p["order"][:2]

        def covered(other):
            return int(expected <= {docs[a], docs[other]})

        records.append(
            dict(
                index=i,
                group=t["type"],
                lexical=covered(b),
                forced=covered(p["forced"]),
                gated=covered(p["gated"]),
                redirect=covered(p["redirect"]),
                changed=p["gated"] != b,
                linked=p["linked"],
                available=expected <= set(docs),
                size=len(expected),
            )
        )
    write(W / "hp.graded", records)
    for g in ["all", "comparison", "bridge"]:
        part = [r for r in records if g == "all" or r["group"] == g]
        print(
            g,
            len(part),
            {
                k: sum(x[k] for x in part)
                for k in (
                    "lexical",
                    "forced",
                    "gated",
                    "redirect",
                    "changed",
                    "available",
                )
            },
        )
        for a in ("forced", "gated"):
            print(a, collections.Counter(x[a] - x["lexical"] for x in part))


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        run()
    elif sys.argv[1] == "grade":
        evaluate()
    else:
        raise ValueError("unknown mode")
