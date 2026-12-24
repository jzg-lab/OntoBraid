"""Read only the observed frontier, with no knowledge of hidden node degrees."""

import argparse

from common import ROOT, compact, read
from graph import opened
from oracle import reachable
from pair import paged, pair_graph
from pair_sweep import check, stable
from scan_budget import METHODS, measure


def samples(cap):
    for d in (cap // 2 + 1, cap, cap + 1):
        for pattern in ("plain", "gap", "cycle"):
            yield "chain", d, 0, 0, pattern
    for n in (cap - 9, 2 * cap, 8 * cap):
        for side, (a, b) in zip(("out", "in", "both"), ((n, 0), (0, n), (n, n))):
            for pattern in ("plain", "gap", "cycle"):
                yield side, 9, a, b, pattern
                yield "middle-" + side, 9, a, b, pattern


def fixture(case, d, a, b, pattern, seed):
    g, s, t = pair_graph(d, a, b, pattern, seed)
    if case.startswith("middle-"):
        # pair_graph appends all extra fan edges after the named core.
        head = g["edges"][1][3]
        tail = next(e[1] for e in g["edges"] if e[3] == t)
        for e in g["edges"][-(a + b) :]:
            if e[1] == s:
                e[1] = head
            elif e[3] == t:
                e[3] = tail
            else:
                raise AssertionError("malformed synthetic branch")
    return g, s, t


def sweep():
    for cap in (32, 128, 512):
        for seed in (107, 149, 197):
            for case, d, a, b, pattern in samples(cap):
                g, s, t = fixture(case, d, a, b, pattern, seed)
                nodes, links, _ = reachable(g, t)
                expected = "found" if s in nodes else "absent"
                assert (s in nodes) == (pattern != "gap")
                with opened(g) as k:
                    for m in (*METHODS, "frontier"):
                        r = (
                            paged(k, s, t, m, limit=8, width=cap // 8)
                            if m == "frontier"
                            else measure(k, s, t, cap, m)
                        )
                        assert r["scans"] <= cap and r["status"] in (
                            expected,
                            "incomplete",
                        )
                        if r["status"] == "found":
                            check(links, s, t, r["via"])
                        yield {
                            "case": case,
                            "cap": cap,
                            "depth": d,
                            "out": a,
                            "in": b,
                            "shape": pattern,
                            "seed": seed,
                            "method": m,
                            "expected": expected,
                            **r,
                        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/skew.jsonl"
    if args.replay:
        old = read(path)
        for n, r in enumerate(sweep()):
            assert stable(old[n]) == stable(r)
        assert len(old) == n + 1
        print("verified", len(old))
    else:
        with path.open("x") as out:
            for n, r in enumerate(sweep(), 1):
                out.write(compact(r) + "\n")
        print("measured", n)
