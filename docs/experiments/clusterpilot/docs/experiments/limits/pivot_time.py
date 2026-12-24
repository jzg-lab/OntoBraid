"""Spend scans on a replica only after both visible frontiers have branched."""

import argparse

from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair import LINKS, paged, pair_graph, trace
from pair_sweep import check, stable
from pivots import nearby
from routes import ask
from skew import fixture, samples

PLANS = ("frontier", "early", "late")


def search(k, s, t, cap, minimum):
    paths = [{s: None}, {t: None}]
    cursors = [None, None]
    advanced = [set(), set()]
    tried = False
    pages = []
    scans = us = 0
    reads = 0
    extra = 0

    def result(status, via=None):
        return {
            "status": status,
            "via": via,
            "scans": scans,
            "pages": len(pages),
            "us": us,
            "triggered": tried,
            "branch_reads": extra,
            "trace": digest(pages),
        }

    while len(pages) < 8 and scans < cap:
        remaining = [len(paths[i]) - len(advanced[i]) for i in range(2)]
        if (
            not tried
            and min(remaining) >= 2
            and reads >= minimum
            and len(pages) <= 6
            and cap - scans > 1
        ):
            tried = True
            r, micros = nearby(k, s, cap=cap - scans)
            scans += r["scans"]
            us += micros
            pages.append(["copies", r["scans"], r["links"]])
            refs = r["links"][: 8 - len(pages)]
            for i, (edge, _, _, replica) in enumerate(refs):
                budget = (
                    (cap - scans) // min(len(refs) - i, cap - scans)
                    if cap > scans
                    else 0
                )
                if not budget:
                    break
                reply, cost = ask(k, replica, t, scans=budget)
                scans += reply["scans"]
                us += cost
                extra += 1
                q = reply["decision"]
                pages.append(["branch", replica, reply["scans"], q, reply["links"]])
                if isinstance(q, dict):
                    assert not q["connected"]["omitted"]
                    suffix = reply["links"]
                    # If this suffix itself crosses s, the remaining part suffices.
                    back = next((p for p, v in enumerate(suffix) if v[1] == s), None)
                    if back is not None:
                        return result("found", [e[0] for e in suffix[back:]])
                    return result("found", [edge, *[e[0] for e in suffix]])
                assert q in ("unknown", "no_path_in_scope")
            continue
        d = min((0, 1), key=lambda j: (remaining[j], j != reads % 2))
        width = min(cap // 8, cap - scans)
        reply, cost = k.query(
            (s, t)[d], width=width, scans=width, cursor=cursors[d], outgoing=d == 0
        )
        assert not reply.get("error") and not reply["unknown"]
        scans += reply["scans"]
        us += cost
        reads += 1
        pages.append([d, reply["scans"], reply["truncated"], reply["links"]])
        cursors[d] = reply["cursor"]
        for edge, a, kind, b in reply["links"]:
            assert kind in LINKS
            here, other = (a, b) if not d else (b, a)
            assert here in paths[d]
            advanced[d].add(here)
            if other in paths[d]:
                continue
            paths[d][other] = (here, edge)
            if other in paths[1 - d]:
                return result("found", trace(*paths, other))
        if not reply["truncated"]:
            return result("absent")
    return result("incomplete")


def fresh(cap):
    for depth in (5, 17):
        for name, a, b in (
            ("small", cap // 8, cap // 8),
            ("half", cap // 2, cap // 2),
            ("busy", 2 * cap, 2 * cap),
            ("uneven", cap // 8, 2 * cap),
        ):
            for shape in (
                "plain",
                "host",
                "gap",
                "relay",
                "ordinary",
                "distractor",
                "many",
            ):
                yield name, depth, a, b, shape


def changed(depth, a, b, shape, seed):
    g, s, t = pair_graph(depth, a, b, shape, seed)
    edges = g["edges"]
    nodes = {v[0]: v for v in g["nodes"]}
    if shape == "host":
        edges[1][2] = "hosted_on"
        nodes[edges[1][3]][1] = "device"
    if shape in ("ordinary", "distractor"):
        edges[0][2] = "requires"
        nodes[edges[0][3]][1] = "service"
    count = {"many": min(8, a), "distractor": 1}.get(shape, 0)
    for edge in edges[-(a + b) :][:count]:
        assert edge[1] == s
        edge[2] = "has_copy"
        nodes[edge[3]][1] = "replica"
    return g, s, t


def sweep():
    baseline = iter(
        q for q in read(ROOT / "evidence/skew.jsonl") if q["method"] == "frontier"
    )
    for series, seeds, grid in (
        ("original", (107, 149, 197), samples),
        ("new", (311, 641, 877), fresh),
    ):
        for cap in (32, 128, 512):
            for seed in seeds:
                for i, (case, d, a, b, pattern) in enumerate(grid(cap)):
                    if series == "original":
                        g, s, t = fixture(case, d, a, b, pattern, seed)
                    else:
                        g, s, t = changed(d, a, b, pattern, seed)
                        g["mapped"] = bool((i + seeds.index(seed)) % 2)
                    nodes, edges, _ = reachable(g, t)
                    spec = {
                        "case": case,
                        "cap": cap,
                        "depth": d,
                        "out": a,
                        "in": b,
                        "shape": pattern,
                        "seed": seed,
                        "expected": "found" if s in nodes else "absent",
                    }
                    with opened(g) as k:
                        base = paged(k, s, t, "frontier", limit=8, width=cap // 8)
                        if series == "original":
                            assert stable(next(baseline)) == {
                                **spec,
                                "method": "frontier",
                                **stable(base),
                            }
                        for method in PLANS:
                            if method == "frontier":
                                r = {**base, "triggered": False, "branch_reads": 0}
                            else:
                                r = search(k, s, t, cap, 2 if method == "early" else 5)
                                if not r["triggered"]:
                                    assert all(
                                        r[f] == v
                                        for f, v in stable(base).items()
                                        if f != "out_pages"
                                    )
                            assert r["status"] in ("incomplete", spec["expected"])
                            if r["status"] == "found":
                                check(edges, s, t, r["via"])
                            assert r["scans"] <= cap and r["pages"] <= 8
                            yield {
                                **spec,
                                "series": series,
                                "mapped": g["mapped"],
                                "method": method,
                                **r,
                            }
    assert next(baseline, None) is None


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    target = ROOT / "evidence/pivot-time.jsonl"
    rows = list(sweep())
    assert len(rows) == (567 + 504) * len(PLANS)
    if args.replay:
        assert list(map(stable, rows)) == list(map(stable, read(target)))
        print("verified", len(rows))
    else:
        with target.open("x") as f:
            for r in rows:
                f.write(compact(r) + "\n")
        print("measured", len(rows))
