"""Validate the native mixed-edge route against independent directed reachability."""

import argparse
import random

from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair import pair_graph
from pair_sweep import check, stable
from paired_pages import cases
from routes import ask
from worlds import CASES, fixture


def random_graph(seed):
    r = random.Random(seed)
    n = r.randint(5, 50)
    flavors = ("service", "service", "project", "device", "replica", "database")
    nodes = [[i, r.choice(flavors), f"对象{i % 9}"] for i in range(1, n + 1)]
    nodes[0][1] = "project"
    nodes[1][1] = "database"
    edges = []
    for k in range(1, 1 + r.randint(n, 6 * n)):
        a, b = r.sample(range(1, n + 1), 2)
        options = ["requires", "requires", "relay"]
        if nodes[b - 1][1] == "device":
            options += ["hosted_on", "hosted_on"]
        if nodes[b - 1][1] == "replica" and nodes[a - 1][1] == "project":
            options += ["has_copy", "has_copy"]
        edges.append(
            [k, a, r.choice(options), b, r.choice([None, None, None, 100, 120])]
        )
    visible = [n for n, _, _ in nodes if n in (1, 2) or r.random() > 0.13]
    allowed = [e[0] for e in edges if r.random() > 0.12]
    return (
        {
            "nodes": nodes,
            "edges": edges,
            "visible": visible,
            "allowed": allowed,
            "mapped": False,
        },
        1,
        2,
    )


def worlds():
    for seed, d, a, b, kind, _ in cases():
        g, s, t = pair_graph(d, a, b, kind, seed)
        yield (
            {
                "series": "pair",
                "seed": seed,
                "kind": kind,
                "depth": d,
                "out": a,
                "in": b,
            },
            g,
            s,
            t,
        )
    for seed in (17, 53):
        for kind in CASES:
            yield {"series": "dual", "seed": seed, "kind": kind}, *fixture(kind, seed)
    for seed in range(120):
        yield {"series": "random", "seed": seed}, *random_graph(seed)
    # A five-hop chain plus these branches consumes exactly the indicated
    # number of active scans when queried from the crowded side.
    for scans in (99999, 100000, 100001):
        yield (
            {"series": "scan", "scans_needed": scans},
            *pair_graph(5, scans - 5, 0, "plain", 17),
        )


def sweep():
    for info, g, s, t in worlds():
        nodes, links, dist = reachable(g, t)
        length = dist.get(s)
        expiry = {k: end for k, _, _, _, end in g["edges"] if end}
        for mapped in (False, True):
            with opened({**g, "mapped": mapped}) as k:
                for rev in (False, True):
                    full, _time = ask(k, s, t, rev)
                    assert "error" not in full
                    seen = full["scans"]
                    if info["series"] == "scan" and not rev:
                        assert seen == min(100000, info["scans_needed"])
                    outputs = {1, 512}
                    if length is not None:
                        outputs.update(
                            x for x in (length - 1, length, length + 1) if 1 <= x <= 512
                        )
                    budgets = {(100000, w) for w in outputs}
                    budgets.update(
                        (z, 512) for z in (seen - 1, seen, seen + 1) if 1 <= z <= 100000
                    )
                    if info["series"] == "pair":
                        budgets.add((256 * 128, 512))
                    for scans, width in sorted(budgets):
                        v, us = (
                            (full, _time)
                            if scans == 100000 and width == 512
                            else ask(k, s, t, rev, scans, width)
                        )
                        decision = v["decision"]
                        path = [link[0] for link in v["links"]]
                        assert all(e == links[e[0]] for e in v["links"])
                        assert v["scans"] <= scans and len(path) <= width
                        assert not v["cursor"] and not v["unknown"]
                        assert v["truncated"] == (decision == "unknown")
                        expected_unknown = scans < seen or (
                            info["series"] == "scan"
                            and not rev
                            and info["scans_needed"] > 100000
                        )
                        if expected_unknown:
                            assert decision == "unknown" and not path
                        elif s not in nodes:
                            assert decision == "no_path_in_scope" and not path
                        else:
                            omitted = max(0, length - width)
                            assert decision == {
                                "connected": {"hops": length, "omitted": omitted}
                            }
                            full_path = [link[0] for link in full["links"]]
                            check(links, s, t, full_path)
                            assert len(full_path) == length
                            split = (width + 1) // 2
                            assert (
                                path == full_path[:split] + full_path[split + omitted :]
                            )
                            assert v["until"] == min(
                                [500] + [expiry[e] for e in full_path if e in expiry]
                            )
                        assert v["nodes"][0][0] == s
                        assert {c[0] for c in v["nodes"]} <= {s, t} | {
                            n for e in v["links"] for n in (e[1], e[3])
                        }
                        yield {
                            **info,
                            "mapped": mapped,
                            "reverse": rev,
                            "limit": scans,
                            "width": width,
                            "decision": decision,
                            "distance": length,
                            "scans": v["scans"],
                            "us": us,
                            "reply": digest(v),
                        }
                if g["visible"] is not None:
                    hidden = next(
                        (n for n, _, _ in g["nodes"] if n not in set(g["visible"])),
                        None,
                    )
                    if hidden is not None:
                        assert ask(k, s, hidden)[0] == {"error": "denied"}
                        assert ask(k, hidden, t, True)[0] == {"error": "denied"}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/routes.jsonl"
    if args.replay:
        records = read(path)
        for i, r in enumerate(sweep()):
            assert stable(records[i]) == stable(r)
        assert len(records) == i + 1
        print("verified routes", len(records))
    else:
        with path.open("x") as stream:
            for i, r in enumerate(sweep(), 1):
                stream.write(compact(r) + "\n")
                if i % 500 == 0:
                    stream.flush()
                    print(i, flush=True)
            print("complete", i)
