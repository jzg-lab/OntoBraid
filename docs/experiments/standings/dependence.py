"""Post-answer only. Cluster by shared gold supporting titles, without distributing titles."""

import hashlib
from measure import archive, byid, OUT
from second import from_shard, fingerprint


def clusters(questions):
    roots = {k: k for k in questions}

    def find(k):
        while roots[k] != k:
            roots[k] = roots[roots[k]]
            k = roots[k]
        return k

    used = {}
    for k, titles in questions.items():
        for h in sorted(titles):
            other = used.setdefault(h, k)
            one, two = sorted((find(k), find(other)), key=int)
            roots[two] = one
    return {i: find(i) for i in roots}


def run(split):
    completed = byid(
        OUT / ("second.jsonl.gz" if split == "second" else f"trees-{split}.jsonl.gz")
    )
    labels = {}
    for i, r in enumerate(from_shard(split, ["question", "supporting_facts.title"])):
        key = str(i)
        if key not in completed:
            continue
        q = r["question"]
        h = hashlib.sha256(q.encode()).hexdigest() if split == "dev" else fingerprint(q)
        assert completed[key]["question"] == h
        labels[key] = {fingerprint(x) for x in r["supporting_facts"]["title"]}
    assert labels.keys() == completed.keys() and all(
        0 < len(a) <= 2 for a in labels.values()
    )
    grouped = clusters(labels)
    assert grouped == clusters(dict(reversed(list(labels.items()))))
    archive(
        "groups-" + split,
        [
            dict(key=k, question=completed[k]["question"], cluster=v)
            for k, v in grouped.items()
        ],
    )
    print(split, len(completed), len(set(grouped.values())))


if __name__ == "__main__":
    for sample in ["dev", "unseen", "second"]:
        run(sample)
