"""Compare the same pair scores after limiting possible entry points."""

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

from pairs import features

# isort: split
from hotpot import norm
from lab import W, unique, write
from shared import words
from transfer import from_shard

from grade import archive, sha
from novelty import inputs

HERE = Path(__file__).resolve().parent


def starts(question, doc):
    # Same first-step lexical scores as relations/transfer.py. Resolve ties by name.
    titles = doc["title"]
    n = len(titles)
    names = list(map(norm, titles))
    bodies = [norm(" ".join(s)) for s in doc["sentences"]]
    docs = [
        Counter(words(t + " " + t + " " + b))
        for t, b in zip(titles, bodies, strict=True)
    ]
    lengths = [sum(c.values()) for c in docs]
    avg = max(sum(lengths) / n, 1)
    query = list(dict.fromkeys(words(question)))
    weights = {w: math.log((n + 1) / (sum(w in c for c in docs) + 0.5)) for w in query}
    phrase = norm(question)
    direct = [len(name.strip()) >= 3 and name in phrase for name in names]
    score = [
        sum(
            weights[w] * c[w] * 2.2 / (c[w] + 1.2 * (0.25 + 0.75 * length / avg))
            for w in query
        )
        for c, length in zip(docs, lengths, strict=True)
    ]
    return sorted(range(n), key=lambda i: (not direct[i], -score[i], titles[i]))


def choose(q, doc, w):
    rank = starts(q, doc)
    indices, x = features(q, doc)
    scores = x @ w
    decisions = {}
    for n in (1, 2, 4, 10):
        allowed = set(rank[:n])
        active = [k for k, p in enumerate(indices) if not allowed.isdisjoint(p)]
        which = max(active, key=scores.__getitem__)
        decisions[str(n)] = list(indices[which])
    return rank, decisions


def prepare():
    frozen = inputs()
    weights = json.loads((W / "pair-weights.json").read_text())["weights"]["connected"]
    plans = unique(W / "pair-plan.jsonl")
    out = []
    for i, t in enumerate(from_shard("dev", ["question", "context"])):
        k = str(i)
        q, doc = t["question"], t["context"]
        assert hashlib.sha256(q.encode()).hexdigest() == plans[k]["question"]
        rank, pairs = choose(q, doc, weights)
        assert pairs["10"] == plans[k]["choices"]["connected"]
        reverse, other = choose(q, {s: v[::-1] for s, v in doc.items()}, weights)
        last = len(rank) - 1
        assert rank == [last - j for j in reverse]
        assert all(
            ids == sorted(last - j for j in other[s]) for s, ids in pairs.items()
        )
        out.append(
            {"key": k, "question": plans[k]["question"], "rank": rank, "pairs": pairs}
        )
    assert len(out) == 7405
    write(W / "starts-plan.jsonl", out)
    with (W / "starts-inputs.json").open("x") as f:
        json.dump(
            {"plan": sha(W / "starts-plan.jsonl"), "source": frozen["pair-plan.jsonl"]},
            f,
            sort_keys=True,
            indent=2,
        )
        f.write("\n")
    print(len(out), "orders identical")


def grade(dest):
    lock = json.loads((HERE / "starts-inputs.json").read_text())
    assert lock["source"] == inputs()["pair-plan.jsonl"]
    assert lock["plan"] == sha(W / "starts-plan.jsonl")
    plans = unique(W / "starts-plan.jsonl")
    records = []
    for i, t in enumerate(
        from_shard("dev", ["question", "context.title", "supporting_facts.title"])
    ):
        p = plans[str(i)]
        titles = t["context"]["title"]
        assert hashlib.sha256(t["question"].encode()).hexdigest() == p["question"]
        targets = set(t["supporting_facts"]["title"])
        identifiers = {j for j, name in enumerate(titles) if name in targets}
        assert len(targets) == len(identifiers) == 2
        rank = p["rank"]
        assert sorted(rank) == list(range(len(titles)))
        first = min(rank.index(j) for j in identifiers) + 1
        selected = {k: set(pair) == identifiers for k, pair in p["pairs"].items()}
        records.append(
            {
                "key": p["key"],
                "question": p["question"],
                "n": len(rank),
                "first": first,
                "hit": selected,
            }
        )
    assert len(records) == 7405
    archive(dest, "starts", records)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("use prepare or grade OUT")
