"""Separate identical point requests from gathering genuinely new local evidence."""

import argparse
import tempfile
from collections import defaultdict, deque
from pathlib import Path

import fresh
from common import ROOT, compact, digest, read
from front_grade import facts
from front_trial import CAP, SCRATCH, Reader, register
from pair import LINKS

SIZES = (12, 13, 14, 15, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27, 28, 29, 30, 31)
METHODS = (
    ("repeat", 2),
    ("copy", 2),
    ("copy_then_in", 8),
    *[(d, w) for d in ("out", "in") for w in (2, 4, 8, 16)],
)


def material(case):
    a, b, linked = case
    base = fresh.materials("both_yes" if linked else "both_no")
    if a == b == 18:
        return base
    nodes, edges, term = base
    new_nodes = nodes[:5]
    new_edges = edges[:3]
    for side, count in enumerate((a, b)):
        for index in range(count):
            n = 101 + len(new_nodes)
            new_nodes.append((n, "service", f"分支{side}-{index}"))
            start, target = (n, 105) if side else (101, n)
            new_edges.append((201 + len(new_edges), start, "requires", target))
    remap = {101: 101, 105: 105}
    for k, kind, name in nodes[-4:]:
        remap[k] = 101 + len(new_nodes)
        new_nodes.append((remap[k], kind, name))
    for _, s, rel, t in edges[-5:]:
        new_edges.append((201 + len(new_edges), remap[s], rel, remap[t]))
    assert new_nodes[-1][0] <= 172 and new_edges[-1][0] <= 270
    return new_nodes, new_edges, term


def witness(links, src, tgt):
    graph = defaultdict(list)
    for edge, a, k, b in links:
        assert k in LINKS
        graph[a].append((edge, b))
    queue = deque([(src, [])])
    seen = {src}
    while queue:
        here, path = queue.popleft()
        for edge, other in graph[here]:
            if other == tgt:
                return [*path, edge]
            if other not in seen:
                queue.append((other, [*path, edge]))
                seen.add(other)


def plan(read, src, term, method, width):
    result = read({"exact": term, "entity": "database"})
    assert len(result["objects"]) == 1 and not result["truncated"]
    dst = result["objects"][0][0]
    question = {"from": src, "to": dst}
    for i in range(CAP - 1 if method == "repeat" else 2):
        q = read({**question, "reverse": bool(i % 2)})
        if q["decision"] == "connected":
            return "依赖", q["shown"], q["omitted"]
        if q["decision"] == "no_path_in_scope":
            return "未见", [], 0
    if method == "repeat":
        return "未查完", [], 0
    remaining = CAP - 3
    if method in ("copy", "copy_then_in"):
        page = read({"walk": src, "direction": "outgoing", "kinds": ["has_copy"]})
        remaining -= 1
        for e, p, kind, replica in page["links"]:
            assert (p, kind) == (src, "has_copy")
            proof = read({"from": replica, "to": dst, "reverse": False})
            remaining -= 1
            if proof["decision"] == "connected":
                return "依赖", [e, *proof["shown"]], proof["omitted"]
        if method == "copy":
            return "未查完", [], 0
    reverse = method != "out"
    next_read = {"dependencies": dst if reverse else src, "shared": reverse}
    links = []
    for _ in range(remaining):
        p = read(next_read, width)
        links.extend(p["links"])
        path = witness(links, src, dst)
        if path:
            return "依赖", path, 0
        if not p["truncated"]:
            return "未见", [], 0
        next_read = {"more": p["next"]}
    return "未查完", [], 0


def run(path, method, width, term):
    with Reader(path, f"offline-{method}-{width}", "native", "v") as r:
        r.max_calls = 1 + CAP
        selected = r.call({"find": fresh.PROJECT})
        assert not selected["truncated"] and len(selected["objects"]) == 1
        src = selected["objects"][0][0]
        log = []
        scans = []

        def take(request, size=2):
            prior = r.scans
            r.page = size
            reply = r.call(request)
            assert "error" not in reply
            scans.append(r.scans - prior)
            log.append([request, reply])
            return reply

        state, via, skipped = plan(take, src, term, method, width)
        assert len(log) <= CAP and r.calls == 1 + len(log)
        assert all(n <= 16 for n in scans[1:])
        evidence = [r.resolve(r.links, v) for v in via]
        return {
            "state": state,
            "via": evidence,
            "omitted": skipped,
            "pages": sum(bool({"dependencies", "more"} & set(q)) for q, _ in log),
            "calls": len(log),
            "scans": sum(scans[1:]),
            "name_scans": scans[0],
            "bytes": sum(len(compact(a).encode()) for _, a in log),
            "trace": digest(log),
        }, log


def sweep():
    anchor = {
        r["n"]: r
        for r in read(ROOT / "evidence/remote-fresh.jsonl")
        if r["n"] in (0, 1)
    }
    SCRATCH.mkdir(exist_ok=True)
    for a, b in [(n, n) for n in SIZES] + [(16, 31), (31, 16)]:
        for linked in (True, False):
            case = (a, b, linked)
            term, s, t, truth, edges = facts(case, material)
            assert (s, t) == (101, 105) and (truth == "依赖") == linked
            nodes, links, _ = material(case)
            with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
                path = Path(tmp) / "front"
                register(path, nodes, links, "setup-busy")
                prefix = None
                for method, width in METHODS:
                    r, log = run(path, method, width, term)
                    if prefix is None:
                        prefix = log[:3]
                    assert log[:3] == prefix
                    if a == b == 18:
                        old = anchor[int(not linked)]
                        assert log[:3] == [
                            turn["reads"][0] for turn in old["turns"][:3]
                        ]
                        if method == "repeat" and not linked:
                            assert log == [
                                turn["reads"][0]
                                for turn in old["turns"]
                                if turn.get("reads")
                            ]
                    if len(log) > 3 and method == "repeat":
                        assert all(q == log[1 + (i % 2)] for i, q in enumerate(log[1:]))
                    assert r["state"] in ("未查完", truth)
                    if r["state"] == "依赖":
                        shown = r["via"]
                        assert (
                            edges == shown
                            or (shown == [edges[0], edges[-1]] and r["omitted"] == 3)
                            or (
                                shown == [edges[0], edges[1], edges[-1]]
                                and r["omitted"] == 2
                            )
                        )
                        assert len(shown) + r["omitted"] == 5
                    else:
                        assert not r["via"] and not r["omitted"]
                    yield {
                        "out": a,
                        "in": b,
                        "linked": linked,
                        "method": method,
                        "width": width,
                        "two_unknown": all(
                            v[1]["decision"] == "unknown" for v in prefix[1:]
                        ),
                        **r,
                    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    opts = parser.parse_args()
    file = ROOT / "evidence/front-pages.jsonl"
    rows = list(sweep())
    assert len(rows) == 440
    if opts.replay:
        assert read(file) == rows
        print("verified", len(rows))
    else:
        with file.open("x") as stream:
            for row in rows:
                stream.write(compact(row) + "\n")
        print("measured", len(rows))
