"""Separate native depth traversal costs from one-hop expansion costs."""

import argparse

from common import ROOT, compact, read
from graph import opened
from oracle import reachable
from pair import METHODS, paged, pair_graph
from pair_sweep import check, shapes, stable


def cases():
    for seed in (17, 53, 89):
        for d, a, b, pattern in shapes():
            yield seed, d, a, b, pattern, (8, 32, 128, 512)
    for n in (32767, 32768, 32769):
        for a, b in ((n, 0), (0, n), (n, n)):
            for pattern in ("plain", "gap"):
                yield 17, 5, a, b, pattern, (128, 512)


def sweep():
    for seed, d, a, b, shape, widths in cases():
        g, src, dst = pair_graph(d, a, b, shape, seed)
        nodes, links, _ = reachable(g, dst)
        with opened(g) as k:
            for w in widths:
                for m in METHODS:
                    r = paged(k, src, dst, m, width=w)
                    expected = "found" if src in nodes else "absent"
                    assert r["status"] == "incomplete" or r["status"] == expected
                    if r["status"] == "found":
                        check(links, src, dst, r["via"])
                    yield {
                        "depth": d,
                        "out": a,
                        "in": b,
                        "shape": shape,
                        "seed": seed,
                        "method": m,
                        "width": w,
                        "expected": expected,
                        **r,
                    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/paired-pages.jsonl"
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
                if n % 120 == 0:
                    f.flush()
                    print(n, flush=True)
            print("pairs", n)
