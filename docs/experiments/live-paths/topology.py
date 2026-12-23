"""Generate scopes and compare a simple independent edge-set oracle with the actual Kernel."""

import json
import random
import subprocess
import sys
from pathlib import Path

from grade import archive

# isort: split
from lab import digest

SEED = 20261223
SIZES = (1, 2, 3, 7, 13, 19, 33, 70)


def generate(index):
    rng = random.Random(SEED + index)
    big = index == 32
    n = 332 if big else 18
    nodes = list(range(1, n + 1))
    allowed = [1] + [i for i in nodes[1:] if rng.random() > 0.12]
    if big:
        raw = [(1, j) for j in nodes[1:]]
        roots = [1, 2] if 2 in allowed else [1]
    else:
        raw = [(i, 1 + (i % n)) for i in nodes]
        raw += [tuple(rng.sample(nodes, 2)) for _ in range(55)]
        raw += raw[:7]
        roots = allowed[:6]
    choices = (
        ["ok"] * 6
        + ["missing"] * 2
        + ["disputed", "removed", "early", "expired", "other", "ended"]
    )
    edges = [[k, u, v, rng.choice(choices)] for k, (u, v) in enumerate(raw, 1)]
    return {
        "n": n,
        "roots": roots,
        "nodes": allowed,
        "edges": edges,
        "visible": [k for k, *_ in edges if rng.random() > 0.1],
        "page": 31 if big else SIZES[index % len(SIZES)],
    }


def oracle(data, root, direction, strict):
    accessible = set(data["nodes"])
    visible = set(data["visible"])
    usable, issues, registered = {}, {}, set()
    for k, u, v, s in data["edges"]:
        if (
            k not in visible
            or u not in accessible
            or v not in accessible
            or s == "ended"
        ):
            continue
        if direction == "incoming":
            u, v = v, u
        if s == "ok" or s == "missing" and not strict:
            usable[k] = (u, v)
            if s == "missing":
                registered.add(k)
        else:
            issues[k] = (u, v)
    reached = {root: 0}
    layer = {root}
    depth = 0
    while layer:
        depth += 1
        layer = {v for u, v in usable.values() if u in layer} - reached.keys()
        reached.update(dict.fromkeys(layer, depth))
    edges = {k: uv for k, uv in usable.items() if uv[0] in reached}
    gaps = {k for k, uv in issues.items() if uv[0] in reached}
    return reached, edges, gaps, registered & edges.keys()


def check(data, actual, index):
    expected = {
        (u, d, p)
        for u in data["roots"]
        for d in ("outgoing", "incoming")
        for p in ("when_observed", "require_observed")
    }
    assert (
        len(expected) == len(actual)
        and {(r["root"], r["direction"], r["policy"]) for r in actual} == expected
    )
    for r in actual:
        root, direction, mode = r["root"], r["direction"], r["policy"]
        reachable, edges, blocked, ordinary = oracle(
            data, root, direction, mode == "require_observed"
        )
        small, full = r["readings"]
        for p in (small, full):
            assert p["scans"] == len(edges) + len(blocked)
            assert p["blocked"] == len(blocked)
            assert p["registered"] == len(ordinary)
            assert p["nodes"] == sorted(reachable)
            assert p["edges"] == sorted(edges)
            assert set(p["gaps"]) <= blocked
            if not p["partial"]:
                assert p["gaps"] == sorted(blocked)
        assert full["calls"] == 1 and small["calls"] == max(
            1, (small["scans"] + data["page"] - 1) // data["page"]
        )
        assert [x[0] for x in r["routes"]] == [u for u in data["nodes"] if u != root]
        for dest, hops, route in r["routes"]:
            assert hops == reachable.get(dest, -1 if blocked else -2)
            assert len(route) == max(0, hops)
            node = root
            for edge in route:
                u, v = edges[edge]
                assert u == node
                node = v
            if hops >= 0:
                assert node == dest
        yield {
            "key": f"{index}.{root}.{direction}.{mode}",
            "input": digest(data),
            "mode": mode,
            "page": data["page"],
            "scans": small["scans"],
            "blocked": small["blocked"],
            "registered": small["registered"],
            "small_calls": small["calls"],
            "routes": len(r["routes"]),
            "connected": len(reachable) - 1,
            "unknown": sum(h == -1 for _, h, _ in r["routes"]),
            "expected": digest([sorted(reachable.items()), sorted(edges)]),
            "actual": digest(
                [
                    sorted([(root, 0)] + [(d, h) for d, h, _ in r["routes"] if h >= 0]),
                    full["edges"],
                ]
            ),
        }


def main(dest):
    exe = Path(__file__).resolve().parents[3] / "target/release/topology"
    all_rows = []
    for index in range(33):
        data = generate(index)
        try:
            actual = json.loads(
                subprocess.check_output([exe], input=json.dumps(data).encode())
            )
            all_rows.extend(check(data, actual, index))
        except Exception:
            print("replay index", index, flush=True)
            raise
    assert all(row["actual"] == row["expected"] for row in all_rows)
    print(
        "walks per page size",
        len(all_rows),
        "totals",
        {
            k: sum(x[k] for x in all_rows)
            for k in (
                "routes",
                "connected",
                "unknown",
                "small_calls",
                "scans",
                "blocked",
            )
        },
    )
    archive(dest, "topology", all_rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
