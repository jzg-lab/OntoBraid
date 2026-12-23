"""Second source, fixed QA-blind retrieval controls on validation and a held-out shard."""

from collections import Counter
import hashlib, math, random, sys
import pyarrow.parquet as pq
from hotpot import norm
from lab import W, write, rows
from shared import words

SHARDS = {
    "dev": (
        "hotpot.parquet",
        "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6",
    ),
    "unseen": (
        "hotpot-extra.parquet",
        "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68",
    ),
}


def from_shard(split, columns):
    name, expected = SHARDS[split]
    p = W / name
    with p.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == expected
    for group in pq.ParquetFile(p).iter_batches(batch_size=250, columns=columns):
        yield from group.to_pylist()


def choose(q, context, seed):
    titles = context["title"]
    names = [norm(t) for t in titles]
    bodies = [norm(" ".join(s)) for s in context["sentences"]]
    docs = [
        Counter(words(t + " " + t + " " + b))
        for t, b in zip(titles, bodies, strict=True)
    ]
    n = len(titles)
    lens = [sum(c.values()) for c in docs]
    avg = max(sum(lens) / n, 1)
    query = list(dict.fromkeys(words(q)))
    weights = {w: math.log((n + 1) / (sum(w in c for c in docs) + 0.5)) for w in query}
    phrase = norm(q)
    direct = [len(names[i].strip()) >= 3 and names[i] in phrase for i in range(n)]
    enabled = [
        bool(words(t)) and len(names[i].strip()) >= 3 for i, t in enumerate(titles)
    ]
    score = [
        sum(
            weights[w] * c[w] * 2.2 / (c[w] + 1.2 * (0.25 + 0.75 * length / avg))
            for w in query
        )
        for c, length in zip(docs, lens, strict=True)
    ]
    # Upweight explicit mentions and the question terms that the first text does not answer.
    rank = sorted(range(n), key=lambda i: (not direct[i], -score[i], i))
    a = rank[0]
    extra = [sum(weights[w] for w in query if not docs[a][w] and d[w]) for d in docs]
    independent = sorted(
        rank[1:], key=lambda i: (not direct[i], -score[i] - extra[i], i)
    )
    b = independent[0]
    links = [i for i in independent if enabled[i] and names[i] in bodies[a]]
    # Degree-matched, wrong endpoints keep the first document and number of links fixed.
    rng = random.Random(seed)
    wrong = rng.sample(independent, len(links))
    wrong = next((i for i in independent if i in wrong), b)
    linked = links[0] if links else b
    # Two explicit, non-nested entities suggest parallel comparison.
    parallel = (
        direct[a]
        and direct[b]
        and names[a] not in names[b]
        and names[b] not in names[a]
    )
    compare = parallel or any(
        s in phrase
        for s in (
            " both ",
            " either ",
            " same ",
            " which of ",
            " or ",
            " than ",
            " more ",
            " first ",
            " earlier ",
            " later ",
            " older ",
            " younger ",
        )
    )
    return dict(
        first=a,
        independent=b,
        linked=linked,
        route=b if compare else linked,
        wrong=b if compare else wrong,
        parallel=compare,
        edges=len(links),
    )


def predict(split):
    out = []
    for i, x in enumerate(from_shard(split, ["question", "context"])):
        out.append(choose(x["question"], x["context"], 20261223 + i))
    write(W / (split + ".plan"), out)
    print(split, len(out), flush=True)


def grade(split):
    cases = from_shard(split, ["type", "context", "supporting_facts"])
    rec = []
    for i, (t, p) in enumerate(zip(cases, rows(W / (split + ".plan")), strict=True)):
        expected = set(t["supporting_facts"]["title"])
        docs = t["context"]["title"]

        def hit(b):
            return int(expected <= {docs[p["first"]], docs[b]})

        rec.append(
            dict(
                index=i,
                group=t["type"],
                parallel=p["parallel"],
                edges=p["edges"],
                **{k: hit(p[k]) for k in ["independent", "linked", "route", "wrong"]},
            )
        )
    write(W / (split + ".graded"), rec)
    for g in ["all", "bridge", "comparison"]:
        part = [t for t in rec if g == "all" or t["group"] == g]
        print(
            split,
            g,
            len(part),
            [
                sum(r[k] for r in part)
                for k in ["independent", "linked", "route", "wrong"]
            ],
            Counter(r["route"] - r["independent"] for r in part),
        )


if __name__ == "__main__":
    for s in SHARDS:
        {"predict": predict, "grade": grade}[sys.argv[1]](s)
