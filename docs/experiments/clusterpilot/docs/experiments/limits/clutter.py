"""One additional visible branch, held constant across placements."""

import argparse

from common import LOCAL, REMOTE, compact, local, measured, remote, run_batch, schedule
from worlds import CASES, LIMIT, prepared
from worlds import request as original

VIEWS = ("clean", "first", "last", "side", "marked")


def jobs(on_device):
    cells = [
        {
            "kind": "clutter",
            "index": i,
            "target": s,
            "swapped": False,
            "variant": v,
            "fmt": "constrained",
        }
        for i in range(len(CASES))
        for s in (0, 1)
        for v in VIEWS
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 8743
    )


def request(job):
    i, s, v = job["index"], job["target"], job["variant"]
    src, dst, projected, _ = prepared(i, s, "chain")
    _, _, whole, _ = prepared(i, s, "dependencies")
    chain = projected["links"]
    extra = next(e for e in whole["links"] if e not in chain)
    nodes = {f"n{src}", f"n{dst}"} | {n for e in [extra] + chain for n in (e[1], e[3])}
    result = {
        "nodes": [o for o in whole["nodes"] if o[0] in nodes],
        "links": chain,
        "truncated": projected["truncated"],
    }
    if v == "first":
        result["links"] = [extra] + chain
    if v == "last":
        result["links"] = chain + [extra]
    if v == "side":
        result["other"] = [extra]
    if v == "marked":
        result["links"] = [extra + ["旁支"]] + [e + ["路径"] for e in chain]
    msg, options = original(dict(job, variant="chain"))
    msg[0]["content"] += (
        "程序已保留找到的路径。可能另有一条旁支，不属于路径。"
        "若有 other，仅存旁支。每条关系可选的第五项标明路径或旁支。"
    )
    msg[1]["content"] = f"项目 n{src} 依赖库 n{dst} 吗？程序查证记录如下。" + compact(
        result
    )
    return msg, options


def run(job, send):
    msg, settings = request(job)
    t = measured(send, job["model"], msg, settings, LIMIT)
    return {"turns": [t], "status": t.get("error", "answer")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    run_batch(
        args.tag,
        jobs(args.local),
        run,
        local if args.local else remote(),
        1 if args.local else 3,
    )
