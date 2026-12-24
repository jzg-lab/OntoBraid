"""Equal active-edge budgets. One path is sufficient, ignorance remains distinct."""

import argparse

from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair import paged, pair_graph
from pair_sweep import check, stable
from routes import ask

METHODS = ("forward", "reverse", "switch", "interleave")


def samples(cap):
    for delta in (-1, 0, 1):
        for n in (cap // 2 + delta, cap + delta):
            for state in ("plain", "gap"):
                yield n, 0, 0, state
        for n in (cap // 2 - 5 + delta, cap - 5 + delta):
            for a, b in ((n, 0), (0, n), (n, n)):
                for state in ("plain", "gap"):
                    yield 5, a, b, state
    for state in (
        "hidden",
        "reverse",
        "expired",
        "relay",
        "cycle",
        "denied",
        "duplicate",
    ):
        yield 7, 3, 5, state


def measure(k, s, t, cap, method):
    if method == "interleave":
        # Eight opportunities to continue a traversal or meet the opposite search.
        return paged(k, s, t, "both", limit=8, width=cap // 8)
    sides = (False, True) if method == "switch" else (method == "reverse",)
    calls = []
    status = "incomplete"
    us = 0
    scans = 0
    via = None
    for rev in sides:
        answer, cost = ask(k, s, t, rev, cap // len(sides))
        us += cost
        scans += answer["scans"]
        decision = answer["decision"]
        calls.append([rev, answer["scans"], decision])
        if isinstance(decision, dict):
            status = "found"
            assert decision["connected"]["omitted"] == 0 and not answer["truncated"]
            via = [e[0] for e in answer["links"]]
            break
        if decision == "no_path_in_scope":
            assert not answer["truncated"]
            status = "absent"
            break
        assert decision == "unknown" and answer["truncated"]
    return {
        "status": status,
        "via": via,
        "scans": scans,
        "pages": len(calls),
        "us": us,
        "out_pages": sum(not v[0] for v in calls),
        "trace": digest(calls),
    }


def sweep():
    for cap in (32, 128, 512):
        for seed in (17, 53, 89):
            for d, a, b, shape in samples(cap):
                g, s, t = pair_graph(d, a, b, shape, seed)
                nodes, links, _ = reachable(g, t)
                expected = "found" if s in nodes else "absent"
                with opened(g) as k:
                    for m in METHODS:
                        r = measure(k, s, t, cap, m)
                        assert r["scans"] <= cap and r["status"] in (
                            expected,
                            "incomplete",
                        )
                        if r["status"] == "found":
                            check(links, s, t, r["via"])
                        yield {
                            "cap": cap,
                            "depth": d,
                            "out": a,
                            "in": b,
                            "shape": shape,
                            "seed": seed,
                            "method": m,
                            "expected": expected,
                            **r,
                        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/scan-budget.jsonl"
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
