"""Matched first-page and final-page controls. Results never guide a live query."""

import argparse

from common import ROOT, compact, digest, read
from graph import opened
from intersection import WIDTH, expected, fixture, run
from pair_sweep import check, stable


def last(n, overlap):
    a, b = 4 * n, 4 * n + 1
    base = [3, 4]
    members = base + list(range(5, n + 2)) + [a]
    consumers = base + list(range(2 * n, 3 * n - 3)) + [a if overlap else b]
    assert len(members) == len(consumers) == n
    edges = [[i + 1, p, "concept_of", 1, None] for i, p in enumerate(members)]
    edges.extend([i + n + 1, p, "requires", 2, None] for i, p in enumerate(consumers))
    nodes = [[1, "@concept", "本月发布"], [2, "database", "底稿库"]]
    nodes.extend(
        [x, "project", "项目" + str(x)] for x in sorted(set(members + consumers + [b]))
    )
    return {"nodes": nodes, "edges": edges, "visible": None, "allowed": None}, 1, 2


def verify(graph, c, db, info, limits):
    links, evidence, truth = expected(graph, c, db)
    assert len(truth) == info["expected"]
    with opened(graph) as k:
        for first in (0, 1):
            for limit in limits:
                received = []
                row, items = run(
                    k, c, db, limit, "adaptive", first=first, observe=received
                )
                assert len(received) == row["calls"] <= limit
                assert items.keys() <= truth and (
                    not row["complete"] or items.keys() == truth
                )
                for project, (member, path) in items.items():
                    assert links[member] == project
                    check(evidence, project, db, path)
                yield {
                    **info,
                    "start": ("members", "consumers")[first],
                    "limit": limit,
                    "visible": digest(received),
                    **row,
                }


def sweep():
    for cap in (8, 32):
        for n in (cap - 2, cap - 1, cap):
            for small in ("members", "consumers"):
                x, y = (n, 4096) if small == "members" else (4096, n)
                for m in (0, 2, n):
                    for seed in (941, 1433):
                        graph, c, db = fixture("direct", x, y, m, seed)
                        graph["mapped"] = seed == 1433
                        info = {
                            "case": "first",
                            "small": small,
                            "n": n,
                            "cap": cap,
                            "expected": m,
                            "seed": seed,
                            "mapped": graph["mapped"],
                        }
                        yield from verify(graph, c, db, info, (cap, cap + 1))

        n = cap // 2 * WIDTH + 1
        before = {}
        for mapped in (False, True):
            for overlap in (False, True):
                graph, c, db = last(n, overlap)
                graph["mapped"] = mapped
                info = {
                    "case": "last",
                    "n": n,
                    "cap": cap,
                    "expected": 2 + int(overlap),
                    "mapped": mapped,
                }
                for row in verify(graph, c, db, info, range(cap, cap + 3)):
                    key = (row["start"], row["limit"], overlap)
                    if mapped:
                        assert before[key] == dict(stable(row), mapped=False)
                    else:
                        before[key] = stable(row)
                    if overlap:
                        other = before[key[:2] + (False,)]
                        # Only the last database page differs. Alternation reaches
                        # that page one read earlier when starting at the database.
                        first_difference = cap + (
                            1 if row["start"] == "consumers" else 2
                        )
                        assert (row["visible"] == other["visible"]) == (
                            row["limit"] < first_difference
                        )
                    if row["limit"] == cap:
                        assert row["hits"] == 2 and not row["complete"]
                    elif row["limit"] == cap + 1:
                        assert not row["complete"]
                    elif row["limit"] == cap + 2:
                        assert row["complete"] and row["hits"] == row["expected"]
                    yield row


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/intersection-control.jsonl"
    rows = list(sweep())
    assert len(rows) == 288 + 48
    if args.replay:
        assert list(map(stable, rows)) == list(map(stable, read(path)))
        print("verified", len(rows))
    else:
        with path.open("x") as f:
            for row in rows:
                f.write(compact(row) + "\n")
        print("measured", len(rows))
