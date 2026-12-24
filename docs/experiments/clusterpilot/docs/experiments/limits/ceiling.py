"""Measure which inputs fit through the real host before involving an assistant."""

import argparse
from functools import cache

from common import ROOT, compact, digest, read
from design import cell
from fixtures import generate, shape
from graph import opened
from host import INTERNAL_WIDTH, PAGE_CAP, Host
from oracle import claims, reachable


@cache
def probe(axis, size, method):
    g, r, ledgers = generate(shape(axis, size))
    nodes, links, depth = reachable(g, r)
    need = claims(nodes, ledgers)
    with opened(g) as k:
        h = Host(k, cell(axis, size, method), r, ledgers)
        reply = h.batch([[method, {"database": h.root}]])[0]
        nbytes = reply.get("required", h.bytes)
        if h.fail != "page_cap":
            assert h.full and len(h.tables) == 2
            assert sum(t[3] for t in h.pages) == len(links)
            if not h.fail:
                if method == "bulk":
                    assert len(reply["nodes"]) == len(nodes) and len(
                        reply["links"]
                    ) == len(links)
                    assert (
                        reply["log"] == ledgers["log"]
                        and reply["change"] == ledgers["change"]
                    )
                else:
                    assert set(need) == {row[0] for row in reply["rows"]}
                    for row in reply["rows"]:
                        path = (
                            row[2]
                            if type(row[2]) is list
                            else [v[0] for v in h.refs[row[2]]["links"]]
                        )
                        assert len(path) == depth[int(row[0][1:])]
                        if method in ("short", "recent"):
                            assert sorted(v[0] for v in row[-1]) == need[row[0]][1]
        else:
            nbytes = None
            assert len(h.pages) == PAGE_CAP and len(links) > INTERNAL_WIDTH * PAGE_CAP
        return {
            "axis": axis,
            "size": size,
            "method": method,
            "status": h.fail or "ok",
            "bytes": nbytes,
            "nodes": len(nodes),
            "edges": len(links),
            "projects": len(need),
            "pages": len(h.pages),
            "reply": digest(reply),
        }


def designs():
    limits = INTERNAL_WIDTH * PAGE_CAP
    for axis in ("depth", "width", "projects", "noise", "mesh"):
        for method in ("bulk", "group", "recent", "index", "short"):
            if axis == "mesh":
                high = 181
            elif axis == "width":
                high = limits - 4
            elif axis == "depth":
                high = limits
            elif axis == "projects":
                high = 2048
            else:
                high = 4096
            yield axis, method, high


def bracket(axis, method, high):
    tested = {}

    def case(n):
        if n not in tested:
            tested[n] = probe(axis, n, method)
        return tested[n]["status"] == "ok"

    low = 3
    assert case(low)
    if not case(high):
        # The graph ceiling follows from the exact link count for these shapes.
        if (axis == "depth" and method in ("short", "index")) or (
            axis in ("width", "mesh") and method != "bulk"
        ):
            low = high - 1
            assert case(low)
        else:
            while low + 1 < high:
                mid = (low + high) // 2
                if case(mid):
                    low = mid
                else:
                    high = mid
        for delta in (-2, -1, 1, 2):
            case(low + delta)
        assert all((d["status"] == "ok") == (n <= low) for n, d in tested.items())
    else:
        low = high
    return [tested[k] for k in sorted(tested)]


def main(replay):
    output = ROOT / "evidence/ceiling.jsonl"
    if replay:
        for recorded in read(output):
            assert (
                probe(recorded["axis"], recorded["size"], recorded["method"])
                == recorded
            )
        print("verified", probe.cache_info().currsize)
        return
    with output.open("x") as f:
        for axis, method, high in designs():
            data = bracket(axis, method, high)
            for d in data:
                f.write(compact(d) + "\n")
            f.flush()
            print(
                axis,
                method,
                max(d["size"] for d in data if d["status"] == "ok"),
                data[-1]["status"],
                flush=True,
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    main(cli.parse_args().replay)
