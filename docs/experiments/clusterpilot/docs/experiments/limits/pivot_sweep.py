"""Can a different starting point help when both endpoint queries are incomplete?"""

import argparse
from functools import cache

import pivots
import skew
from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair import LINKS, paged
from pair_sweep import check, stable
from routes import ask
from scan_budget import measure

METHODS = ("switch", "frontier", "neighbors", "copies")


def local_path(reader, src, dst, cap, kind):
    """Spend half the scans on endpoints. Only use a branch to prove a positive."""
    log = []
    scans = us = 0
    candidates = []

    def result(status, via=None):
        return {
            "scans": scans,
            "us": us,
            "pages": len(log),
            "status": status,
            "via": via,
            "trace": digest(log),
            "candidates": len(candidates),
        }

    def query(start, reverse, budget):
        nonlocal scans, us
        a, t = ask(reader, start, dst, reverse, budget)
        us += t
        scans += a["scans"]
        decision = a["decision"]
        log.append([start, reverse, budget, decision, a["scans"], a["links"]])
        if isinstance(decision, dict):
            assert decision["connected"]["omitted"] == 0
            return [e[0] for e in a["links"]]
        assert decision in ("no_path_in_scope", "unknown")
        return decision

    for reverse in (False, True):
        v = query(src, reverse, cap // 4)
        if isinstance(v, list):
            return result("found", v)
        if v == "no_path_in_scope":
            return result("absent")
    nearby, t = pivots.nearby(reader, src, kind, cap - scans)
    scans += nearby["scans"]
    us += t
    log.append([src, kind, nearby["links"], nearby["scans"], nearby["truncated"]])
    for edge, _, role, node in nearby["links"]:
        if role not in LINKS or node == src:
            continue
        if node == dst:
            return result("found", [edge])
        candidates.append((edge, node))
    for i, (edge, node) in enumerate(candidates):
        share = (cap - scans) // (len(candidates) - i)
        if not share:
            break
        suffix = query(node, False, share)
        if isinstance(suffix, list):
            # In these fixtures, any simple suffix from an immediate neighbor
            # to the goal cannot cross the original source. Validate the joined
            # path against the independent directed graph in sweep().
            return result("found", [edge, *suffix])
    return result("incomplete")


def attempts():
    for cap in (32, 128, 512):
        for seed in (107, 149, 197):
            for case, depth, a, b, shape in skew.samples(cap):
                g, src, dst = skew.fixture(case, depth, a, b, shape, seed)
                nodes, links, _ = reachable(g, dst)
                expected = "found" if src in nodes else "absent"
                with opened(g) as k:
                    for m in METHODS:
                        if m == "switch":
                            r = measure(k, src, dst, cap, m)
                        elif m == "frontier":
                            r = paged(k, src, dst, m, limit=8, width=cap // 8)
                        else:
                            r = local_path(
                                k,
                                src,
                                dst,
                                cap,
                                None if m == "neighbors" else "has_copy",
                            )
                        assert r["scans"] <= cap and r["pages"] <= 8
                        assert r["status"] in (expected, "incomplete")
                        if r["status"] == "found":
                            check(links, src, dst, r["via"])
                        yield {
                            "case": case,
                            "cap": cap,
                            "depth": depth,
                            "out": a,
                            "in": b,
                            "shape": shape,
                            "seed": seed,
                            "method": m,
                            "expected": expected,
                            **r,
                        }


@cache
def outcome(case):
    """Enumerate possible witnesses offline. Access to a replica is not a negative proof."""
    g, s, t = pivots.workspace(case)
    nodes, links, dist = reachable(g, t)
    truth = "依赖" if s in nodes else "未见"
    with opened(g) as k:
        tool = pivots.Tools(k, s, t, "nearby")
        nearby = tool.call(["copies", {"project": f"n{s}"}])
        candidates = {f"n{s}": (s, [])}
        for e, u, kind, v in nearby["links"]:
            assert u == f"n{s}" and kind == "has_copy"
            candidates[v] = int(v[1:]), [int(e[1:])]
        reachable_from = []
        traces = []
        for ref, (start, prefix) in candidates.items():
            for rev in (False, True):
                action = [
                    "dependency_route",
                    {"from": ref, "to": f"n{t}", "reverse": rev},
                ]
                r = tool.call(action)
                traces.append([action, r])
                q = r["decision"]
                if isinstance(q, dict):
                    assert truth == "依赖" and q["connected"] == {
                        "hops": dist[start],
                        "omitted": 0,
                    }
                    check(links, s, t, prefix + [int(v[1:]) for v in r["shown"]])
                    reachable_from.append([ref, rev])
                elif q == "no_path_in_scope":
                    assert start not in nodes
                    if start == s:
                        reachable_from.append([ref, rev])
                else:
                    assert q == "unknown" and r["truncated"]
    return {
        "case": case,
        "truth": truth,
        "two": any(v[0] == f"n{s}" for v in reachable_from),
        "any": bool(reachable_from),
        "witnesses": reachable_from,
        "copies": nearby,
        "trace": digest(traces),
    }


def sweep():
    source = iter(
        q for q in read(ROOT / "evidence/skew.jsonl") if q["method"] in METHODS
    )
    for item in attempts():
        if item["method"] in ("switch", "frontier"):
            assert stable(item) == stable(next(source))
        yield item
    assert next(source, None) is None
    for case in pivots.CASES:
        yield {"menu": outcome(case)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    target = ROOT / "evidence/pivots.jsonl"
    if args.replay:
        rows = read(target)
        for n, r in enumerate(sweep()):
            assert stable(r) == stable(rows[n])
        assert len(rows) == n + 1
        print("verified", n + 1)
    else:
        rows = list(sweep())
        with target.open("x") as f:
            for r in rows:
                f.write(compact(r) + "\n")
        print("measured", len(rows))
