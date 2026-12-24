"""Offline comparison of graph lookups. No model and no production workspace."""

import argparse

from common import ROOT, compact, read
from graph import opened
from oracle import reachable
from pair import METHODS, pair_graph, verify


def shapes():
    for depth in (3, 32, 255, 256, 257, 512):
        yield depth, 0, 0, "plain"
    for n in (8, 64, 254, 255, 256, 512, 4096):
        for a, b in ((n, 0), (0, n), (n, n)):
            for shape in ("plain", "gap"):
                yield 5, a, b, shape
    for shape in (
        "cycle",
        "reverse",
        "relay",
        "denied",
        "expired",
        "hidden",
        "duplicate",
    ):
        yield 7, 4, 8, shape


def check(links, src, dst, path):
    here = src
    used = {src}
    for k in path:
        _, u, _, v = links[k]
        assert u == here and v not in used
        used.add(v)
        here = v
    assert here == dst


def sweep():
    for seed in (17, 53, 89):
        for depth, a, b, shape in shapes():
            g, src, dst = pair_graph(depth, a, b, shape, seed)
            nodes, links, _ = reachable(g, dst)
            with opened(g) as k:
                for m in METHODS:
                    r = verify(k, src, dst, m)
                    status = r["status"]
                    expected = "found" if src in nodes else "absent"
                    assert status == "incomplete" or status == expected
                    if status == "found":
                        check(links, src, dst, r["via"])
                    yield {
                        "depth": depth,
                        "out": a,
                        "in": b,
                        "shape": shape,
                        "seed": seed,
                        "method": m,
                        "expected": expected,
                        **r,
                    }


def stable(record):
    return {k: v for k, v in record.items() if k != "us"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/pairs.jsonl"
    if args.replay:
        old = read(path)
        for n, r in enumerate(sweep()):
            assert stable(old[n]) == stable(r)
        assert len(old) == n + 1
        print("verified", len(old))
    else:
        with path.open("x") as f:
            for n, r in enumerate(sweep(), 1):
                f.write(compact(r) + "\n")
                if n % 30 == 0:
                    f.flush()
                    print(n, flush=True)
            print("pairs", n)
