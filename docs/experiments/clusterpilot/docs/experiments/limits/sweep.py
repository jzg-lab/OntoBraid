"""Kernel boundary check. No model calls. Do not turn timings into a service SLA."""

import argparse
import json
from collections import Counter

from common import ROOT, compact, digest, read
from fixtures import generate, shape
from graph import opened
from oracle import reachable

MOTIFS = ("diamond", "parallel", "cycle", "wrong", "scope", "twins", "nested", "mix")
BUDGET = 14


def designs():
    for mapped in (False, True):
        for axis in ("depth", "width", "projects", "hidden"):
            for n in (1, 8, 32, 128, 512, 513, 1024, 4096, 16384, 65536):
                yield (axis, n, mapped)
        for n in (1, 4, 8, 16, 32, 64, 128, 256):
            yield ("mesh", n, mapped)
        for motif in MOTIFS:
            yield ("motif", motif, mapped)
        for width in (8, 32, 128, 512, "grow"):
            limit = (
                sum(min(8 * 2**i, 512) for i in range(BUDGET))
                if width == "grow"
                else BUDGET * width
            )
            for delta in (-1, 0, 1):
                # "only" has one service from the usual depth 3 scaffold.
                yield ("only", limit + delta - 1, mapped)


def pages_for(edges):
    if edges > 17000:
        return (512, "grow")
    if edges > 4096:
        return (32, 128, 512, "grow")
    return (8, 32, 128, 512, "grow")


def pages(k, root, expected, width):
    nodes, edges, _ = expected
    seen_n = set()
    seen_e = set()
    token = None
    ix = 0
    scanned = elapsed = empty = 0
    bytes_out = 0
    until = 500
    first = None
    while True:
        per = min(8 * 2**ix, 512) if width == "grow" else width
        v, us = k.query(root, width=per, cursor=token)
        assert not v.get("error") and not v["unknown"], v.get("error")
        assert v["until"] <= until
        until = v["until"]
        ix += 1
        if first is None:
            first = us
        scanned += v["scans"]
        empty += int(not v["links"])
        elapsed += us
        bytes_out += len(compact([v["nodes"], v["links"]]).encode())
        for item in v["nodes"]:
            n = item[0]
            assert n not in seen_n and item == nodes[n], (n, item)
            seen_n.add(n)
        for item in v["links"]:
            n = item[0]
            assert n not in seen_e and item == edges[n], (n, item)
            seen_e.add(n)
        token = v["cursor"]
        if token is None:
            break
        assert ix < 10000 and v["scans"] > 0
    assert seen_n == nodes.keys() and seen_e == edges.keys()
    assert scanned == len(edges)
    return {
        "width": width,
        "pages": ix,
        "empty": empty,
        "fits": ix <= BUDGET,
        "scans": scanned,
        "until": until,
        "bytes": bytes_out,
        "us": elapsed,
        "first_us": first,
    }


def one(axis, n, mapped):
    g, r, _ = generate(shape(axis, n), mapped)
    expect = reachable(g, r)
    nodes, links, depth = expect
    with opened(g) as k:
        for w in pages_for(len(links)):
            record = pages(k, r, expect, w)
            if axis == "motif" and n in ("scope", "mix"):
                assert record["until"] == 150
            else:
                assert record["until"] == 500
            yield dict(
                axis=axis,
                size=n,
                mapped=mapped,
                nodes=len(nodes),
                links=len(links),
                depth=max(depth.values()),
                build_us=k.build_us,
                projects=sum(q[1]["entity"] == "project" for q in nodes.values()),
                **record,
            )


def controls(mapped):
    g, r, _ = generate(shape("width", 513), mapped)
    with opened(g) as k:
        for w, s in (
            (512, 100000),
            (513, 100000),
            (512, 100001),
            (512, 1),
            (1, 1),
            (0, 1),
            (1, 0),
        ):
            v, _ = k.query(r, width=w, scans=s)
            outcome = v.get("error", len(v.get("links", [])))
            assert outcome == (
                min(w, s) if 1 <= w <= 512 and 1 <= s <= 100000 else "invalid"
            )
            yield {
                "control": "budget",
                "mapped": mapped,
                "width": w,
                "scans": s,
                "result": outcome,
            }
    for n in (63, 64, 65):
        g, r, _ = generate(shape("depth", 2), mapped)
        with opened(g) as k:
            cursors = [k.query(r, width=1)[0]["cursor"] for i in range(n)]
            assert len(set(cursors)) == n
            vals = [k.query(cursor=c)[0] for c in cursors]
            count = Counter(v.get("error", "ok") for v in vals)
            assert count["ok"] == min(n, 64) and count["stale"] == max(0, n - 64)
            assert all(not v.get("cursor") for v in vals)
            assert k.query(cursor=cursors[-1])[0] == {"error": "stale"}
            yield {
                "control": "pool",
                "mapped": mapped,
                "pending": n,
                "accepted": count["ok"],
                "stale": count["stale"],
            }
    g, r, _ = generate(shape("motif", "scope"), mapped)
    with opened(g) as k:
        page, _ = k.query(r, width=1)
        while page["until"] > 150:
            assert page["cursor"]
            page, _ = k.query(cursor=page["cursor"], width=1)
        assert page["cursor"] and page["until"] == 150
        assert k.line("advance")
        after, _ = k.query(cursor=page["cursor"])
        assert after == {"error": "stale"}
        clean = pages(k, r, reachable(g, r, 200), 8)
        yield {
            "control": "expiry",
            "mapped": mapped,
            "until": page["until"],
            "result": after["error"],
            "new_scans": clean["scans"],
        }


def experiment():
    for mapped in (False, True):
        yield from controls(mapped)
    for a, n, mapped in designs():
        yield from one(a, n, mapped)


def stable(d):
    return {k: v for k, v in d.items() if not k.endswith("us")}


def replay(path):
    recorded = read(path)
    for i, q in enumerate(experiment()):
        assert stable(recorded[i]) == stable(q), (recorded[i], q)
    assert len(recorded) == i + 1
    print("kernel replay", len(recorded), digest(list(map(stable, recorded))))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    output = ROOT / "evidence/sweep.jsonl"
    assert __debug__
    if args.replay:
        replay(output)
    else:
        with output.open("x") as f:
            for i, item in enumerate(experiment(), 1):
                f.write(json.dumps(item) + "\n")
                f.flush()
                if i % 25 == 0:
                    print(i, item.get("axis"), item.get("size"), flush=True)
            print("complete", i)
