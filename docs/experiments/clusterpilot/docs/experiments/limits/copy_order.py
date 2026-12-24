"""Repeat a real decision with indistinguishable prefixes and different true branches."""

import argparse

import pivots
from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair_sweep import check

ORDERS = {
    "ends": ("project", "database", "copies"),
    "after_one": ("project", "copies", "database"),
    "first": ("copies", "project", "database"),
}
COUNTS = {"two": 2, "four": 4, "nine": 9}
LIMITS = (4, 5, 7)


def material(name, busy, active, mapped):
    g, s, t = pivots.workspace(name)
    g["mapped"] = mapped
    edges = g["edges"]
    copies = [v for _, u, k, v, _ in edges if u == s and k == "has_copy"]
    assert len(copies) == COUNTS[name] and edges[1][1] == copies[0]
    if active:
        edges[1][1] = copies[active - 1]
    else:
        edges[1][2] = "relay"
    if busy == "project":
        del edges[-512:]
    elif busy == "database":
        g["edges"] = [e for e in edges if e[1] != s or e[2] == "has_copy"]
    return g, s, t


def run(tool, s, t, order, limit):
    # Only questions and actual read-only responses are available to the policy.
    project, database = f"n{s}", f"n{t}"
    log = []

    def call(action):
        reply = tool.call(action)
        assert "error" not in reply
        log.append([action, reply])
        assert len(log) == tool.reads <= limit and tool.scans <= tool.reads * 64
        return reply

    def result(state, via=()):
        return {
            "state": state,
            "via": list(via),
            "calls": len(log),
            "scans": tool.scans,
            "trace": digest(log),
        }, log

    for step in ORDERS[order]:
        if len(log) == limit:
            break
        if step == "copies":
            page = call(["copies", {"project": project}])
            queries = [(v, [e]) for e, _, _, v in page["links"]]
        else:
            queries = [(project, [])]
        for ref, prefix in queries:
            if len(log) == limit:
                break
            reply = call(
                [
                    "dependency_route",
                    {"from": ref, "to": database, "reverse": step == "database"},
                ]
            )
            q = reply["decision"]
            if isinstance(q, dict):
                assert q["connected"]["omitted"] == 0
                return result("found", prefix + reply["shown"])
            if q == "no_path_in_scope" and not prefix:
                return result("absent")
            assert q in ("unknown", "no_path_in_scope")
    return result("unknown")


def sweep():
    sample = next(
        r for r in read(ROOT / "evidence/remote-pivots.jsonl") if r["n"] == 17
    )
    past = [
        [t["action"]["ask"][0], t["reply"][0]] for t in sample["turns"] if "reply" in t
    ]
    assert len(past) == 4 and sample["job"]["case"] == "two"
    for name, count in COUNTS.items():
        controls = {}
        for busy in ("both", "project", "database"):
            memory = {}
            for mapped in (False, True):
                for active in range(count + 1):
                    g, s, t = material(name, busy, active, mapped)
                    nodes, edges, _ = reachable(g, t)
                    assert (s in nodes) == bool(active)
                    with opened(g) as k:
                        for order in ORDERS:
                            for limit in LIMITS:
                                tool = pivots.Tools(k, s, t, "explained")
                                r, log = run(tool, s, t, order, limit)
                                key = active, order, limit
                                assert memory.setdefault(key, r) == r
                                if r["state"] == "found":
                                    assert active and len(r["via"]) == 9
                                    check(edges, s, t, [int(e[1:]) for e in r["via"]])
                                if r["state"] == "absent":
                                    assert not active and busy != "both"
                                if busy == "both":
                                    identity = order, limit
                                    negative = controls.setdefault(identity, log)
                                    if order == "ends":
                                        assert log[:3] == negative[:3]
                                        if name == "two" and active == 1:
                                            assert log[:4] == past
                                    if r["state"] == "unknown":
                                        assert log == negative
                                yield {
                                    "copies": count,
                                    "busy": busy,
                                    "active": active,
                                    "mapped": mapped,
                                    "method": order,
                                    "limit": limit,
                                    **r,
                                }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    opts = parser.parse_args()
    file = ROOT / "evidence/copy-order.jsonl"
    rows = list(sweep())
    assert len(rows) == 972
    if opts.replay:
        assert read(file) == rows
        print("verified", len(rows))
    else:
        with file.open("x") as stream:
            for row in rows:
                stream.write(compact(row) + "\n")
        print("measured", len(rows))
