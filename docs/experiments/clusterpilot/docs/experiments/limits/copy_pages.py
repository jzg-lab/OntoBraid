"""Use existing Explore/Resume for replica probes. No answer key is sent to the policy."""

import argparse

import copy_order
from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair import LINKS, pair_graph
from pair_sweep import check
from routes import ask

ORDERS = ("page", "resume", "two_hops")
LIMITS = (4, 7, 8, 14, 24)
COUNTS = (4, 5, 8, 9, 16, 17, 32, 33, 63, 64, 65)
FANS = ("empty", "relay", "dead", "many")
SEEDS = (583, 1097)
SCANS = 64
WIDTH = 4


def new_sample(count, seed, position, noise):
    g, s, t = pair_graph(9, 512 + count - 1, 512, "plain", seed)
    nodes = {v[0]: v for v in g["nodes"]}
    edges = g["edges"]
    for edge in edges[9 : 9 + count - 1]:
        assert edge[1] == s
        edge[2] = "has_copy"
        nodes[edge[3]][1] = "replica"
    ordered = sorted(v for _, u, k, v, _ in edges if u == s and k == "has_copy")
    assert len(ordered) == count
    hot = (
        ordered[-1]
        if position == "last"
        else ordered[0]
        if position == "first"
        else None
    )
    if hot is not None:
        edges[1][1] = hot
    else:
        edges.pop(1)
    leaves = [v for _, u, k, v, _ in edges if u == s and k == "requires"]
    assert len(leaves) == 512
    next_id = max(e[0] for e in edges) + 1
    for ref in ordered:
        if noise == "many":
            targets = leaves[:128] if ref == ordered[0] else []
        elif noise in ("dead", "relay") and ref != hot:
            targets = leaves[:1]
        else:
            targets = []
        for target in targets:
            edges.append(
                [
                    next_id,
                    ref,
                    "relay" if noise == "relay" else "requires",
                    target,
                    None,
                ]
            )
            next_id += 1
    return g, s, t


def cases():
    for name, count in copy_order.COUNTS.items():
        for active in range(count + 1):
            yield (
                (count, 0, active, "original"),
                copy_order.material(name, "both", active, False),
            )
    for count in COUNTS:
        for seed in SEEDS:
            for position in ("first", "last", "none"):
                for noise in FANS:
                    yield (
                        (count, seed, position, noise),
                        new_sample(count, seed, position, noise),
                    )


def get_page(k, src, two_hops, cursor):
    if cursor is not None:
        return k.query(width=WIDTH, scans=SCANS, cursor=cursor)[0]
    steps = [{"direction": "outgoing", "kind": "has_copy"}]
    if two_hops:
        steps.append({"direction": "outgoing", "kind": None})
    request = {
        "op": "explore",
        "walk": {"root": {"at": k.at, "id": src}, "steps": steps, "repeat": False},
        "budget": {"output": WIDTH, "scans": SCANS},
    }
    return k.line(compact(request))["value"]


def run(k, s, t, method, limit):
    trace = []
    scans = pages = checks = 0
    seen = {}
    tried = set()
    cursor = None

    def observe(action, a):
        nonlocal scans
        assert not a.get("error") and not a["unknown"]
        scans += a["scans"]
        assert a["scans"] <= SCANS
        trace.append([action, {**a, "cursor": bool(a.get("cursor"))}])
        assert len(trace) <= limit

    def result(via=None):
        return {
            "calls": len(trace),
            "pages": pages,
            "checks": checks,
            "scans": scans,
            "found": bool(via),
            "via": via,
            "trace": digest(trace),
        }

    for reverse in (False, True):
        a, _ = ask(k, s, t, reverse, SCANS, 16)
        observe(["endpoint", reverse], a)
        assert a["decision"] == "unknown" and a["truncated"]

    while len(trace) < limit:
        second = method == "two_hops"
        a = get_page(k, s, second, cursor)
        observe(["next" if cursor else "explore", second], a)
        assert a["truncated"] == bool(a["cursor"]) and len(a["links"]) <= WIDTH
        pages += 1
        candidates = []
        for edge, src, kind, dst in a["links"]:
            if src == s:
                assert kind == "has_copy"
                seen[dst] = edge
                if not second:
                    candidates.append(dst)
            elif kind in LINKS:
                assert second and src in seen
                candidates.append(src)
        for ref in candidates:
            if ref in tried or len(trace) == limit:
                continue
            tried.add(ref)
            reply, _ = ask(k, ref, t, False, SCANS, 16)
            checks += 1
            observe(["branch", ref], reply)
            if isinstance(reply["decision"], dict):
                assert reply["decision"]["connected"]["omitted"] == 0
                return result([seen[ref], *[e[0] for e in reply["links"]]])
            assert reply["decision"] in ("unknown", "no_path_in_scope")
        cursor = a["cursor"]
        if not cursor or method == "page":
            break
    return result()


def sweep():
    past = {
        (v["copies"], v["active"], v["limit"]): v
        for v in read(ROOT / "evidence/copy-order.jsonl")
        if not v["mapped"] and v["busy"] == "both" and v["method"] == "ends"
    }
    for (count, seed, position, noise), (g, s, t) in cases():
        nodes, edges, _ = reachable(g, t)
        assert (s in nodes) == (position not in (0, "none"))
        original = {}
        for mapped in (False, True):
            g["mapped"] = mapped
            with opened(g) as k:
                ordered = sorted(
                    v
                    for _, src, kind, v, _ in g["edges"]
                    if src == s and kind == "has_copy"
                )
                page = get_page(k, s, False, None)
                ids = []
                while True:
                    ids.extend(v[-1] for v in page["links"])
                    if not page["cursor"]:
                        break
                    page = get_page(k, s, False, page["cursor"])
                assert ordered == ids and len(ids) == count
                for m in ORDERS:
                    tests = [(n, "fixed") for n in LIMITS]
                    if m != "page" and position == "last":
                        trial = run(k, s, t, m, 128)
                        assert trial["found"]
                        cost = trial["calls"]
                        tests.extend([(cost - 1, "before"), (cost, "first")])
                    for cap, stage in tests:
                        r = run(k, s, t, m, cap)
                        if r["found"]:
                            assert s in nodes and len(r["via"]) == 9
                            check(edges, s, t, r["via"])
                        if not seed and m == "page" and cap in (4, 7):
                            old = past[count, position, cap]
                            assert (r["found"], r["calls"], r["scans"]) == (
                                old["state"] == "found",
                                old["calls"],
                                old["scans"],
                            )
                        if stage != "fixed":
                            assert r["calls"] == cap and r["found"] == (
                                stage == "first"
                            )
                        key = m, cap, stage
                        assert original.setdefault(key, r) == r
                        yield {
                            "copies": count,
                            "seed": seed,
                            "position": position,
                            "noise": noise,
                            "mapped": mapped,
                            "method": m,
                            "limit": cap,
                            "stage": stage,
                            **r,
                        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    opts = parser.parse_args()
    file = ROOT / "evidence/copy-pages.jsonl"
    rows = list(sweep())
    assert len(rows) == 9164
    if opts.replay:
        assert read(file) == rows
        print("verified", len(rows))
    else:
        with file.open("x") as stream:
            for row in rows:
                stream.write(compact(row) + "\n")
        print("measured", len(rows))
