"""Compare the original host's cumulative budgets when paths are mandatory."""

import argparse

from common import ROOT, compact, digest, read
from fixtures import Shape, generate
from graph import opened
from host import BYTE_CAP, Host
from menu import MAX_TOOLS
from oracle import claims, reachable


def sizes():
    for n in (24, 64, 256, 480, 481, 1024):
        for depth in (3, 8, 32, 64, 128, 256, 512, 1024):
            yield n, depth
        if n <= 64:
            for depth in (2048, 4096, 8192, 16384):
                yield n, depth


def execute(k, root, ledgers, method):
    """Select only from the actual first response. No access to the answer key."""
    direct = method == "recent"
    cap = MAX_TOOLS + (method == "extra")
    config = {"method": "recent" if direct else "many", "shared_paths": True}
    host = Host(k, config, root, ledgers)
    log = []

    def ask(tool, params):
        assert host.calls < cap and not host.fail
        answer = host.batch([[tool, params]])[0]
        log.append([tool, params, digest(answer)])
        if host.fail:
            assert (
                host.fail == "byte_cap" and host.bytes + answer["required"] > BYTE_CAP
            )
        return answer

    first = ask("recent" if direct else "short", {"database": host.root})
    details = {}
    pending = []
    last = first
    if not host.fail and not direct:
        single = method in ("detail", "one")
        pending = [
            item[2] for item in first["rows"] if not single or item[1] == "分发1"
        ]
        if single:
            assert len(pending) == 1
        while pending and host.calls < cap:
            refs = pending[:32]
            if method == "detail":
                last = ask("inspect", {"path": refs[0]})
                if not host.fail:
                    path = last["links"]
                    assert [x[0] for x in last["nodes"]] == [path[0][1]] + [
                        e[3] for e in path
                    ]
                    details[refs[0]] = (path[0][1], [e[0] for e in path])
            else:
                last = ask("inspect_many", {"paths": refs})
                if not host.fail:
                    assert [item[1] for item in last["paths"]] == refs
                    for key, ref, edges in last["paths"]:
                        assert ref not in details
                        details[ref] = (key, edges)
            if host.fail:
                break
            pending = pending[len(refs) :]
    status = host.fail or ("call_cap" if pending else "ok")
    return (
        host,
        first.get("rows", []),
        details,
        {
            "method": method,
            "status": status,
            "calls": host.calls,
            "bytes": host.bytes,
            "refused_bytes": last.get("required"),
            "shown": len(details) if not direct else len(first.get("rows", [])),
            "reads": digest(log),
            "pages": len(host.pages),
            "graph": digest(host.pages),
        },
    )


def trial(spec, mapped):
    graph, root, ledgers = generate(spec, mapped)
    nodes, links, depth = reachable(graph, root)
    expected = claims(nodes, ledgers)
    source = {r[0]: r for group in ledgers.values() for r in group}
    assert len(expected) == spec.projects
    methods = ["recent", "all", "one", "detail"]
    if (spec.projects, spec.depth) == (481, 3):
        methods.append("extra")
    records = []
    with opened(graph) as k:
        for method in methods:
            host, rows, details, info = execute(k, root, ledgers, method)
            assert host.full and host.tables == {"log", "change"}
            assert sum(page[3] for page in host.pages) == len(links)
            if rows:
                assert len(rows) == len(expected) and {r[0] for r in rows} == set(
                    expected
                )
            else:
                assert info["status"] == "byte_cap" and host.bytes == 0
            for item in rows:
                key, title, via = item[:3]
                src = int(key[1:])
                assert nodes[src][2] == title
                assert sorted(item[-1]) == sorted(source[x] for x in expected[key][1])
                if method != "recent":
                    assert item[3] == depth[src] and via in host.refs
                    if via not in details:
                        assert info["status"] != "ok" or (
                            method in ("one", "detail") and title != "分发1"
                        )
                        continue
                    if method in ("one", "detail"):
                        assert title == "分发1" and depth[src] == spec.depth
                    project, via = details[via]
                    assert project == key
                assert len(via) == depth[src]
                for edge in via:
                    _, start, _, end = links[int(edge[1:])]
                    assert start == src and depth[src] == depth[end] + 1
                    src = end
                assert src == root
            records.append(
                {
                    "projects": spec.projects,
                    "depth": spec.depth,
                    "seed": spec.seed,
                    **info,
                }
            )
    assert len({r["graph"] for r in records}) == 1
    if "extra" in methods:
        assert records[1]["status"] == "call_cap" and records[1]["shown"] == 480
        assert records[-1]["status"] == "ok" and records[-1]["shown"] == 481
        assert records[-1]["calls"] == 17
    return records


def sweep():
    for n, depth in sizes():
        for seed in (401, 547):
            spec = Shape(depth=depth, projects=n, seed=seed)
            expected = trial(spec, False)
            assert trial(spec, True) == expected
            for mapped in (False, True):
                for record in expected:
                    yield {**record, "mapped": mapped}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true")
    options = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    path = ROOT / "evidence/path-budget.jsonl"
    rows = list(sweep())
    assert len(rows) == 900
    if options.replay:
        assert read(path) == rows
        print("verified", len(rows))
    else:
        with path.open("x") as stream:
            for row in rows:
                stream.write(compact(row) + "\n")
        print("measured", len(rows))
