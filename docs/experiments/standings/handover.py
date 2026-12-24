"""Replay change notifications over four real Rust/SQLite query traces. No writes to the host."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from measure import UP, HERE, archive, load, previous, digest

sys.path.insert(1, str(UP / "live-paths"))
from project import SOURCES, extract, closure


def data():
    (prev, old), (nodes, new) = [extract(*x) for x in SOURCES.items()]
    assert prev < nodes and old < new
    ids = {x: i for i, x in enumerate(sorted(nodes), 1)}
    edges = {i: (ids[a], ids[b]) for i, (a, b) in enumerate(sorted(new), 1)}
    core = {(ids[a], ids[b]) for a, b in old}
    same, added = (
        [[i, a, b] for i, (a, b) in edges.items() if ((a, b) in core) == state]
        for state in [True, False]
    )
    assert (len(nodes), len(same), len(added)) == (150, 251, 64)
    return edges, dict(nodes=len(nodes), common=same, added=added)


def replay():
    edges, info = data()
    binary = HERE.parents[2] / "target/release/project"
    with tempfile.TemporaryDirectory() as d:
        raw = subprocess.check_output(
            [binary, Path(d) / "db.sqlite"], input=json.dumps(info).encode()
        )
    phases = json.loads(raw)
    assert [r["task"] for r in phases] == ["old", "upgrade", "rollback", "restored"]
    manifests = load(previous("live-paths", "published"))
    fresh = []
    for phase, before in zip(phases, manifests, strict=True):
        assert phase["sync"] == before["sync"] and phase["task"] == before["task"]
        assert phase["sync"]["consistent"] == phase["sync"]["keys"]
        wanted = info["common"] + (
            info["added"] if phase["task"] in ("upgrade", "restored") else []
        )
        oracle = closure(info["nodes"], wanted)
        state = {}
        checks = {(r["root"], r["direction"]): r for r in before["modes"]["strict"]}
        for q in phase["rows"]:
            if q["mode"] != "strict":
                continue
            assert not q["blocked"] and q["scans"] == len(set(q["edges"]))
            root, way = q["root"], q["direction"]
            index = 0 if way == "outgoing" else 1
            distances = {root: 0}
            for e in q["edges"]:
                a, b = edges[e]
                if index:
                    a, b = b, a
                distances.setdefault(b, distances[a] + 1)
            key = root, way
            assert oracle[key] == (distances, set(q["edges"])) and set(
                distances
            ) == set(q["nodes"])
            signature = digest([sorted(distances.items()), sorted(q["edges"])])
            assert signature == checks[key]["expected"] == checks[key]["result"]
            assert q["calls"] == checks[key]["calls"] and key not in state
            state[key] = q | dict(signature=signature)
        assert len(state) == 300
        fresh.append(state)
    changes = {k for k, a, b in info["added"]}
    dropped = {e for e in changes if e % 4 == 0}
    assert dropped and changes - dropped
    rows = []
    for phase, (old, now) in enumerate(zip(fresh[:-1], fresh[1:], strict=True), 1):
        for (root, direction), q in old.items():
            idx = 0 if direction == "outgoing" else 1
            previous_ids = set(q["edges"])
            nodes = set(q["nodes"])
            expanded = {edges[e][idx] for e in previous_ids}
            assert root in nodes and expanded <= nodes
            touched = {edges[e][idx] for e in changes}
            notified = {edges[e][idx] for e in changes - dropped}
            # Derive all decisions before reading the current full response.
            retry = {
                "fresh": True,
                "copy": False,
                "quoted": bool(previous_ids & changes),
                "root": root in touched,
                "branches": bool(expanded & touched),
                "visited": bool(nodes & touched),
                "lossy": bool(nodes & notified),
                "checked": bool(dropped) or bool(nodes & notified),
            }
            current = now[(root, direction)]
            changed = current["signature"] != q["signature"]
            rows.append(
                dict(
                    key=f"{phase}.{root}.{direction}",
                    phase=phase,
                    root=root,
                    direction=direction,
                    changed=changed,
                    called=retry,
                    calls=current["calls"],
                    scanned=current["scans"],
                    visited=len(nodes),
                    leaves=len(nodes - expanded),
                    dropped=len(dropped),
                    previous=q["signature"],
                    actual=current["signature"],
                )
            )
    assert len(rows) == 900
    archive("handover", rows)
    for k in retry:
        print(
            k,
            sum(r["called"][k] or not r["changed"] for r in rows),
            sum(r["called"][k] for r in rows),
            sum(r["calls"] for r in rows if r["called"][k]),
        )


if __name__ == "__main__":
    replay()
