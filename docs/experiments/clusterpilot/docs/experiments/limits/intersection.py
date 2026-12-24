"""Offline, same-budget intersection of a concept and a dependency closure."""

import argparse
import random

from common import ROOT, compact, digest, read
from graph import opened
from oracle import reachable
from pair_sweep import check, stable
from routes import ask

WIDTH = 32
METHODS = ("lists", "members", "consumers", "adaptive")


def samples():
    for n in (0, 1, 6, 7, 8, 9, 30, 31, 32, 33):
        for m in sorted({0, min(n, 2), n}):
            yield "few_members", n, 4096, m
            yield "few_consumers", 4096, n, m
    for x, y in ((1, 65536), (65536, 1), (65536, 65536)):
        yield "large", x, y, 1
    for n in (31, 32, 33, 127, 128, 129, 511, 512, 513):
        for m in (0, 2, n):
            yield "balanced", n, n, m
    for case in ("chain", "exceptions", "busy_project", "many_concepts"):
        for a, b in ((3, 96), (96, 3), (7, 225), (225, 7), (16, 16), (64, 64)):
            for m in (0, min(a, b)):
                yield case, a, b, m


def fixture(case, members, consumers, common, seed):
    nodes, edges = [], []
    hidden, omitted = set(), set()

    def new(kind, name="同名"):
        n = len(nodes) + 1
        nodes.append([n, kind, name])
        return n

    def link(s, t, kind="requires", until=None):
        n = len(edges) + 1
        edges.append([n, s, kind, t, until])
        return n

    c = new("@concept", "本月发布")
    d = new("database", "底稿库")
    projects = [new("project") for _ in range(members + consumers - common)]
    marked = projects[:members]
    users = projects[members - common :]
    assert len(users) == consumers
    for p in marked:
        link(p, c, "concept_of")
    for p in users:
        if case == "chain":
            replica = new("replica")
            device = new("device")
            link(p, replica, "has_copy")
            link(replica, device, "hosted_on")
            link(device, d)
        else:
            link(p, d)
    if case == "busy_project":
        for p in marked[:7]:
            for _ in range(96):
                link(p, new("service"))
    if case == "many_concepts":
        for p in users[:7]:
            for _ in range(96):
                link(p, new("@concept"), "concept_of")
    if case == "exceptions":
        other = new("@concept", "本月发布")
        link(other, c, {"related": "相近"})
        link(marked[0], c, "concept_of")
        link(users[0], d)
        for issue in ("absent", "expired", "denied", "hidden", "relay", "service"):
            p = new("service" if issue == "service" else "project")
            link(
                p,
                other if issue == "absent" else c,
                "concept_of",
                100 if issue == "expired" else None,
            )
            if issue == "hidden":
                hidden.add(p)
            edge = link(p, d, "relay" if issue == "relay" else "requires")
            if issue == "denied":
                omitted.add(edge)
        # Neither a group nor a related concept establishes direct membership.
        group = new("@group")
        link(group, users[-1], "member")
        link(group, marked[0], "member")

    def permute(rows):
        ids = list(range(1, len(rows) + 1))
        random.Random(seed + len(ids)).shuffle(ids)
        return dict(enumerate(ids, 1))

    keys, rel = permute(nodes), permute(edges)
    for item in nodes:
        item[0] = keys[item[0]]
    for e in edges:
        e[0], e[1], e[3] = rel[e[0]], keys[e[1]], keys[e[3]]
    return (
        {
            "nodes": nodes,
            "edges": edges,
            "visible": [v for k, v in keys.items() if k not in hidden]
            if hidden
            else None,
            "allowed": [v for k, v in rel.items() if k not in omitted]
            if omitted
            else None,
        },
        keys[c],
        keys[d],
    )


def concept_page(k, root, incoming):
    walk = {
        "root": {"id": root, "at": k.at},
        "steps": [
            {"direction": "incoming" if incoming else "outgoing", "kind": "concept_of"}
        ],
        "repeat": False,
    }
    r = k.line(
        compact(
            {"op": "explore", "walk": walk, "budget": {"scans": WIDTH, "output": WIDTH}}
        )
    )
    return r["value"], r["us"]


def run(k, concept, database, limit, method, *, first=0, observe=None):
    pages = []
    done = [False, False]
    cursors = [None, None]
    candidates = [set(), set()]
    checked = set()
    classes, membership, onward = {}, {}, {}
    cost = 0

    def collect(index, mode, root, reply):
        nonlocal cost
        r, us = reply
        cost += us
        if observe is not None:
            observe.append([index, mode, root, dict(r, cursor=r["cursor"] is not None)])
        assert len(pages) < limit and r["scans"] <= WIDTH and len(r["links"]) <= WIDTH
        assert not r.get("error") and not r["unknown"]
        pages.append(
            [
                index,
                mode,
                root,
                r["scans"],
                r["truncated"],
                r["links"],
                r.get("decision"),
            ]
        )
        for n, kind, _ in r["nodes"]:
            classes[n] = kind
        for edge, a, kind, b in r["links"]:
            if index == 0:
                assert kind == "concept_of"
                if b != concept:
                    continue
                membership[a] = edge
            else:
                assert kind in ("requires", "has_copy", "hosted_on")
                onward.setdefault(a, (edge, b))
            if classes[a] == {"entity": "project"}:
                candidates[index].add(a)
        return r

    def page(index):
        root = (concept, database)[index]
        assert not done[index]
        if not index and not cursors[index]:
            reply = concept_page(k, root, True)
        else:
            reply = k.query(root, width=WIDTH, scans=WIDTH, cursor=cursors[index])
        r = collect(index, "page", root, reply)
        cursors[index] = r["cursor"]
        done[index] = not r["truncated"]
        assert done[index] == (cursors[index] is None)

    def probe(index, p):
        if index == 0:
            reply = ask(k, p, database, scans=WIDTH, output=WIDTH)
            r = collect(1, "check", p, reply)
            if r["truncated"]:
                assert r["decision"] == "unknown"
                return False
            assert (p in candidates[1]) == isinstance(r["decision"], dict)
            return True
        reply = concept_page(k, p, False)
        while True:
            r = collect(0, "check", p, reply)
            if p in candidates[0] or not r["truncated"]:
                return True
            if method == "adaptive" or len(pages) >= limit:
                return False
            reply = k.query(width=WIDTH, scans=WIDTH, cursor=r["cursor"])

    while len(pages) < limit:
        if all(done) or any(done[i] and not candidates[i] for i in (0, 1)):
            break
        if method == "lists":
            page(int(done[0]))
            continue
        if not any(done):
            page(
                (len(pages) + first) % 2
                if method == "adaptive"
                else int(method == "consumers")
            )
            continue
        i = done.index(True)
        remaining = candidates[i] - candidates[1 - i] - checked
        if not remaining:
            break
        if method == "adaptive" and len(remaining) > limit - len(pages):
            page(1 - i)
            continue
        p = min(remaining)
        if probe(i, p):
            checked.add(p)
        elif method == "adaptive" and len(pages) < limit:
            # A bounded miss cannot exclude the project. Continue the open list.
            while not done[1 - i] and len(pages) < limit:
                page(1 - i)
            break
        else:
            break

    complete = all(done) or any(
        done[i] and not (candidates[i] - candidates[1 - i] - checked) for i in (0, 1)
    )
    results = {}
    for project in sorted(candidates[0] & candidates[1]):
        via = []
        node = project
        while node != database:
            edge, node = onward[node]
            assert len(via) < len(onward)
            via.append(edge)
        results[project] = [membership[project], via]
    return {
        "complete": complete,
        "hits": len(results),
        "proof": digest(results),
        "trace": digest(pages),
        "calls": len(pages),
        "scans": sum(v[3] for v in pages),
        "checks": sum(v[1] == "check" for v in pages),
        "us": cost,
    }, results


def expected(g, c, db):
    allowed = set(g["allowed"]) if g["allowed"] is not None else None
    visible = set(g["visible"]) if g["visible"] is not None else None
    objects, links, _ = reachable(g, db)
    project_ids = {p for p, kind, _ in g["nodes"] if kind == "project"}
    memberships = {
        n: p
        for n, p, kind, b, until in g["edges"]
        if kind == "concept_of"
        and b == c
        and p in project_ids
        and (allowed is None or n in allowed)
        and (visible is None or (p in visible and b in visible))
        and (until is None or until > 100)
    }
    return memberships, links, set(memberships.values()) & objects.keys()


def sweep():
    for case, x, y, m in samples():
        for seed in (281, 503):
            g, c, db = fixture(case, x, y, m, seed)
            memberships, links, truth = expected(g, c, db)
            assert len(truth) == m
            baseline = {}
            for mapped in (False, True):
                g["mapped"] = mapped
                with opened(g) as k:
                    for limit in (8, 32):
                        for method in METHODS:
                            row, items = run(k, c, db, limit, method)
                            assert items.keys() <= truth
                            for project, (member, via) in items.items():
                                assert memberships[member] == project
                                check(links, project, db, via)
                            assert not row["complete"] or items.keys() == truth
                            if mapped:
                                assert baseline[method, limit] == stable(row)
                            else:
                                baseline[method, limit] = stable(row)
                            yield {
                                "case": case,
                                "members": x,
                                "consumers": y,
                                "expected": m,
                                "seed": seed,
                                "mapped": mapped,
                                "limit": limit,
                                "width": WIDTH,
                                "method": method,
                                **row,
                            }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/intersection.jsonl"
    rows = []
    for n, r in enumerate(sweep(), 1):
        rows.append(r)
        if n % 512 == 0:
            print("intersection", n, flush=True)
    assert len(rows) == len(list(samples())) * 2 * 2 * 2 * len(METHODS)
    if args.replay:
        assert list(map(stable, rows)) == list(map(stable, read(path)))
        print("verified", len(rows))
    else:
        with path.open("x") as f:
            for row in rows:
                f.write(compact(row) + "\n")
        print("measured", len(rows))
