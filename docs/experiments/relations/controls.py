"""Robustness of graph evidence with alternatives and randomly missing edges.

Predictions are saved before importing any evaluation code. Model calls are
unnecessary because this test asks what can fit in a bounded context.
"""

import random, sys
from collections import defaultdict
from lab import source, W, write, rows, unique
from facts import current, parse_log, Anchors
from walk import graph, order
from rank import Lexical


def predict():
    selected = unique(W / "paths.jsonl")
    arrays = []
    for i, row in enumerate(source()):
        facts = current(parse_log(row["context"]))
        finder = Anchors(facts)
        starts = [finder.find(q) for q in row["questions"]]
        keys = [f"{i}.{j}" for j in range(len(starts))]
        idx = Lexical(facts)
        ranks = [idx.rank(q) for q in row["questions"]]
        assert all(
            lex[:16] == selected[k]["orders"]["current"]
            for k, lex in zip(keys, ranks, strict=True)
        )
        for seed in range(10):
            wrong = graph(facts, starts, seed + 873, methods=["keys"])
            for j, (path, k) in enumerate(zip(wrong, keys, strict=True)):
                arrays.append([k, "wrong", seed, order(path, ranks[j], 4)[:8]])
            rng = random.Random(seed + 525)
            confidence = {f.serial: rng.random() for f in facts}
            # Hide connection metadata only. All original documents remain
            # searchable by the lexical fallback and first-hop facts are intact.
            for level in (10, 25, 50, 75, 100):
                edges = defaultdict(list)
                for f in facts:
                    if f.subject:
                        edges[f.subject].append(f)
                for j, (s, k) in enumerate(zip(starts, keys, strict=True)):
                    layer = {s}
                    seen = {s}
                    path = []
                    for depth in range(1, 5):
                        nxt = set()
                        for name in sorted(layer):
                            for f in edges[name]:
                                path.append((depth, f.serial))
                                if confidence[f.serial] * 100 >= level:
                                    nxt.add(f.value)
                        layer = nxt - seen
                        seen.update(nxt)
                    arrays.append([k, str(level), seed, order(path, ranks[j], 4)[:8]])
    write(W / "damage.private", arrays)


def evaluate():
    from audit import audited

    refs = audited()
    out = []
    summary = defaultdict(lambda: defaultdict(int))
    selected = unique(W / "paths.jsonl")
    for k, arm, seed, ids in rows(W / "damage.private"):
        r = refs[k]
        hit = set(r["serials"]).issubset(ids) and r["status"] == "match"
        if arm == "100":
            assert ids == selected[k]["orders"]["anchor"][:8]
        if r["status"] == "match" and "_mh_" in r["dataset"]:
            summary[arm][seed] += int(hit)
    for arm, d in summary.items():
        assert len(d) == 10
        out.append(dict(arm=arm, hits=[d[n] for n in range(10)]))
        print(arm, min(d.values()), sum(d.values()) / 10, max(d.values()))
    write(W / "damage.graded", out)
    budget = []
    for k, r in refs.items():
        row = selected[k]
        if r["status"] != "match":
            continue
        records = {
            a: [int(set(r["serials"]) <= set(rank[:n])) for n in [1, 2, 4, 8, 16]]
            for a, rank in row["orders"].items()
        }
        budget.append(dict(key=k, group=r["dataset"], coverage=records))
    write(W / "budget.graded", budget)


if __name__ == "__main__":
    {"predict": predict, "grade": evaluate}[sys.argv[1]]()
