"""Check the scoped adapter against an independent all-pairs closure of pinned manifests."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from collections import defaultdict
from pathlib import Path

from prepare import HERE

# isort: split
from lab import W, digest

from grade import archive

SOURCES = {
    "eb1232fa45450988a203f0c90acc06d2aa12cd10": "7cf509c287517c70a7843765cd55b3b8853cfe1ed23eac6370125041fcbbfba2",
    "314c49648334b24bbf0da8e8444c761fe8e99122": "8a6d732d94caf986430a2c6ac22b346ce088270a397a65297613647bb4625235",
}


def extract(rev, sha):
    body = subprocess.check_output(
        ["git", "-C", W / "host", "show", rev + ":node-rs/Cargo.lock"]
    )
    assert hashlib.sha256(body).hexdigest() == sha
    data = tomllib.loads(body.decode())["package"]

    def identity(x):
        return x["name"], x["version"], x.get("source", "local")

    ids = defaultdict(set)
    for r in data:
        for label in (r["name"], r["name"] + " " + r["version"]):
            ids[label].add(identity(r))
    edges = set()
    for r in data:
        for target in r.get("dependencies", []):
            assert len(ids[target]) == 1
            edges.add((identity(r), next(iter(ids[target]))))
    return set(map(identity, data)), edges


def closure(n, relations):
    inf = n + 1
    d = [[0 if i == j else inf for j in range(n + 1)] for i in range(n + 1)]
    for _, a, b in relations:
        d[a][b] = 1
    for k in range(1, n + 1):
        for i in range(1, n + 1):
            if d[i][k] >= inf:
                continue
            for j in range(1, n + 1):
                d[i][j] = min(d[i][j], d[i][k] + d[k][j])
    expect = {}
    for root in range(1, n + 1):
        for reverse in [True, False]:
            direction = "incoming" if reverse else "outgoing"
            deps = {j: (d[j][root] if reverse else d[root][j]) for j in range(1, n + 1)}
            deps = {k: v for k, v in deps.items() if v < inf}
            edges = {e for e, a, b in relations if (b if reverse else a) in deps}
            expect[root, direction] = (deps, edges)
    return expect


def run(dest, publish):
    (prev, old), (nodes, new) = [extract(*x) for x in SOURCES.items()]
    assert (
        prev < nodes
        and old < new
        and (len(prev), len(nodes), len(old), len(new)) == (116, 150, 251, 315)
    )
    ids = {name: i for i, name in enumerate(sorted(nodes), 1)}
    edges = {i: (ids[a], ids[b]) for i, (a, b) in enumerate(sorted(new), 1)}
    old_rows = {(ids[a], ids[b]) for a, b in old}
    common, added = (
        [[i, a, b] for i, (a, b) in edges.items() if ((a, b) in old_rows) == present]
        for present in (True, False)
    )
    n = len(nodes)
    data = {"nodes": n, "common": common, "added": added}
    exe = Path(
        os.environ.get("PROJECT_BIN", HERE.parents[2] / "target/release/project")
    )
    with tempfile.TemporaryDirectory() as tmp:
        args = [exe, Path(tmp) / "switch.sqlite"] if publish else [exe]
        phases = json.loads(
            subprocess.check_output(args, input=json.dumps(data).encode())
        )
    oracle = {"old": closure(n, common), "new": closure(n, common + added)}
    modes = ("registered", "checked", "strict")
    rows = []
    for phase in phases:
        name = phase["task"]
        version = (
            "new"
            if name in ("upgrade-seen", "upgrade", "restored-unchecked", "restored")
            else "old"
        )
        summary = {}
        for mode in modes:
            observations = []
            for row in phase["rows"]:
                if row["mode"] != mode:
                    continue
                root = row["root"]
                direction = row["direction"]
                wanted, expected = oracle[version][root, direction]
                got = {root: 0}
                for e in row["edges"]:
                    a, b = edges[e]
                    if direction == "incoming":
                        a, b = b, a
                    assert a in got
                    got.setdefault(b, got[a] + 1)
                assert set(got) == set(row["nodes"])
                assert (
                    len(set(row["edges"]))
                    == len(row["edges"])
                    == row["scans"] - row["blocked"]
                )
                extra = len(set(got) - set(wanted))
                omitted = len(set(wanted) - set(got))
                distance = sum(got[k] != wanted[k] for k in got.keys() & wanted.keys())
                observations.append(
                    {
                        "root": root,
                        "direction": direction,
                        "extra": extra,
                        "missing": omitted,
                        "changed_distance": distance,
                        "changed_edges": len(expected ^ set(row["edges"])),
                        "exact": (got == wanted and set(row["edges"]) == expected),
                        "calls": row["calls"],
                        "blocked": row["blocked"],
                        "result": digest([sorted(got.items()), sorted(row["edges"])]),
                        "expected": digest([sorted(wanted.items()), sorted(expected)]),
                    }
                )
            assert len(observations) == n * 2
            summary[mode] = observations
        r = {
            "task": name,
            "revision": phase["revision"],
            "pending": len(phase["pending"]),
            "partial": phase["partial"],
            "modes": summary,
        }
        if publish:
            assert all(
                x["exact"] and not x["blocked"] for m in summary.values() for x in m
            )
            r["sync"] = phase["sync"]
        rows.append(r)
        print(
            name,
            phase["revision"],
            r["pending"],
            r["partial"],
            [
                (
                    sum(x["exact"] for x in y),
                    sum(x["extra"] for x in y),
                    sum(x["missing"] for x in y),
                    sum(x["blocked"] for x in y),
                )
                for y in summary.values()
            ],
        )
    assert len(rows) == (4 if publish else 8)
    archive(dest, "published" if publish else "project", rows)


if __name__ == "__main__":
    run(Path(sys.argv[1]), "--publish" in sys.argv[2:])
