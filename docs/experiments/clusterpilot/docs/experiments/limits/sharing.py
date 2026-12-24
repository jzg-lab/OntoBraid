"""Joint scaling of project count and shared path depth. No model calls."""

import argparse
import gc
import time
import tracemalloc

from common import ROOT, compact, digest, read
from fixtures import Shape, generate, shape
from graph import opened
from host import BYTE_CAP, Host
from oracle import claims, reachable

MAX_EXPLICIT = 1_500_000
SIZES = [
    (3, 24),
    (3, 1465),
    (3, 1466),
    (32, 24),
    (128, 256),
    (256, 512),
    (1024, 768),
    (2048, 1024),
    (8192, 512),
    (12288, 512),
    (16384, 1024),
    (31170, 1200),
    (31171, 1200),
    (24578, 6144),
]


def cases():
    for depth, projects in SIZES:
        yield Shape(depth=depth, projects=projects)
    yield from [
        shape("width", 8192),
        shape("mesh", 96),
        shape("only", 512),
        shape("mix", 64),
        shape("motif", "parallel"),
        shape("motif", "cycle"),
        shape("motif", "scope"),
        shape("motif", "nested"),
        shape("motif", "twins"),
    ]


def index_only(graph, r, ledgers, share):
    # Both read the same object returned by the live host, not a reconstruction.
    host = Host(None, {"method": "many", "shared_paths": share}, r, ledgers)
    host.all_graph = lambda: graph
    gc.collect()
    tracemalloc.start()
    started = time.monotonic()
    try:
        result = host.collect("short")
        us = round(1_000_000 * (time.monotonic() - started))
        current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert host.lookups == 2
    return result, host.refs, {"live": current, "peak": peak, "us": us}


def wire_bytes(value):
    return len(compact(value).encode())


def sample_expansion(r, ledgers, refs, size, selected):
    # Measure the first 32 requested paths in descending length. The original
    # host enforces the cumulative byte budget and checks all references.
    widths = []
    prefix = wire_bytes({"paths": []})
    for ref in selected:
        record = refs[ref]
        row = [record["nodes"][0][0], ref, [v[0] for v in record["links"]]]
        prefix += wire_bytes(row) + bool(widths)
        widths.append(prefix)
        if prefix + size > BYTE_CAP:
            break
    fit = sum(n + size <= BYTE_CAP for n in widths)
    tests = []
    for length in sorted({fit, len(widths)} - {0}):
        test = Host(None, {"method": "many"}, r, ledgers)
        test.refs = refs
        test.bytes = size
        result = test.batch([["inspect_many", {"paths": selected[:length]}]])[0]
        if length > fit:
            assert result == {"error": "byte_cap", "required": widths[length - 1]}
        else:
            assert len(result["paths"]) == length
            assert test.bytes - size == widths[length - 1]
            for ref, line in zip(selected, result["paths"]):
                assert line == [
                    refs[ref]["nodes"][0][0],
                    ref,
                    [e[0] for e in refs[ref]["links"]],
                ]
        tests.append([length, digest(result)])
    return {
        "max_requested": len(selected),
        "fit": fit,
        "first": widths[0] if widths else None,
        "tests": tests,
    }


def confirm(r, ledgers, graph, nodes, links, dist, refs, answer):
    assert refs.root == f"n{r}" and len(links) == len(graph["links"])
    expected = claims(nodes, ledgers)
    assert {row[0] for row in answer["rows"]} == set(expected)
    assert len(answer["rows"]) == len(refs) == len(expected)
    assert set(refs.nodes) == set(refs.next_edge) | {refs.root}
    for key, (k, kind, title) in refs.nodes.items():
        id = int(key[1:])
        assert key == k and nodes[id] == [id, {"entity": kind}, title]
    for key, (e, s, relation, t) in refs.next_edge.items():
        i = int(e[1:])
        src, dst = int(s[1:]), int(t[1:])
        assert s == key and t in refs.nodes and links[i] == [i, src, relation, dst]
        assert dist[src] == dist[dst] + 1
    source = {row[0]: row for value in ledgers.values() for row in value}
    used = set()
    for key, title, ref, length, records in answer["rows"]:
        assert refs.projects[ref] == (key, title, length)
        assert refs.nodes[key][2] == title and length == dist[int(key[1:])]
        assert sorted(records) == sorted(source[k] for k in expected[key][1])
        while key != refs.root and key not in used:
            used.add(key)
            key = refs.next_edge[key][3]
    assert used == set(refs.next_edge)
    first = max(refs, key=lambda ref: refs.projects[ref][2], default=None)
    if first:
        path = refs[first]
        assert len(path["links"]) == refs.projects[first][2]
        assert path["nodes"][-1][0] == refs.root
    assert not (set(refs.nodes) - {f"n{n}" for n in nodes})


def trial(spec, mapped):
    g, r, ledgers = generate(spec, mapped)
    nodes, edges, dist = reachable(g, r)
    projects = [i for i, o in nodes.items() if o[1]["entity"] == "project"]
    hops = sum(dist[p] for p in projects)
    result = {
        "spec": spec._asdict(),
        "mapped": mapped,
        "projects": len(projects),
        "edges": len(edges),
        "hops": hops,
    }
    with opened(g) as k:
        h = Host(k, {"method": "many"}, r, ledgers)
        graph = h.all_graph()
        result.update(pages=len(h.pages), transcript=digest(h.pages))
        if h.fail:
            assert h.fail == "page_cap" and len(edges) > 32768
            return {**result, "status": "page_cap"}
    assert h.full and set(nodes) == {int(q[0][1:]) for q in graph["nodes"]}
    snapshots = {}
    for share in (True, False) if mapped else (False, True):
        if not share and hops > MAX_EXPLICIT:
            continue
        snapshots[share] = index_only(graph, r, ledgers, share)
    answer, refs, memory = snapshots[True]
    confirm(r, ledgers, graph, nodes, edges, dist, refs, answer)
    size = wire_bytes(answer)
    keys = sorted(refs, key=lambda ref: -refs.projects[ref][2])[:32]
    expansion = (
        sample_expansion(r, ledgers, refs, size, keys) if size <= BYTE_CAP else None
    )
    result.update(
        status="ok" if size <= BYTE_CAP else "byte_cap",
        size=size,
        reply=digest(answer),
        kept=len(refs.next_edge),
        tree=memory,
        expansion=expansion,
    )
    if False in snapshots:
        old, prior, allocations = snapshots[False]
        assert compact(old) == compact(answer) and list(prior) == list(refs)
        assert sum(len(v["links"]) for v in prior.values()) == hops
        for key in refs:
            assert compact(prior[key]) == compact(refs[key])
        if expansion is not None:
            assert sample_expansion(r, ledgers, prior, size, keys) == expansion
        result["explicit"] = allocations
    return result


def stable(row):
    return {k: v for k, v in row.items() if k not in ("tree", "explicit", "mapped")}


def sweep():
    for spec in cases():
        first = trial(spec, False)
        second = trial(spec, True)
        assert stable(first) == stable(second)
        yield first
        yield second


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    path = ROOT / "evidence/sharing.jsonl"
    if args.replay:
        data = read(path)
        for i, r in enumerate(sweep()):
            assert data[i]["mapped"] == r["mapped"] and ("explicit" in data[i]) == (
                "explicit" in r
            )
            for method in ("tree", "explicit"):
                if method in data[i]:
                    s = data[i][method]
                    assert 0 <= s["live"] <= s["peak"] and s["us"] > 0
            assert stable(data[i]) == stable(r)
        assert i + 1 == len(data)
        print("verified", len(data))
        return
    with path.open("x") as f:
        for i, r in enumerate(sweep(), 1):
            f.write(compact(r) + "\n")
            f.flush()
            if not r["mapped"]:
                print(
                    i,
                    r["spec"]["depth"],
                    r["projects"],
                    r["status"],
                    r.get("size"),
                    r.get("kept"),
                    r.get("tree", {}).get("peak"),
                    r.get("explicit", {}).get("peak"),
                    flush=True,
                )


if __name__ == "__main__":
    main()
