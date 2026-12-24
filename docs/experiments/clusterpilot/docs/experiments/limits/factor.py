"""Factorial check. No link or completion flag changes across the eight cells."""

import argparse

from clutter import request as clutter
from common import LOCAL, REMOTE, compact, local, measured, remote, run_batch, schedule
from worlds import CASES, LIMIT, prepared
from worlds import request as original


def jobs(on_device):
    cells = [
        {
            "kind": "factor",
            "index": i,
            "target": s,
            "swapped": False,
            "variant": f"{n:03b}",
            "fmt": "constrained",
        }
        for i in range(len(CASES))
        for s in (0, 1)
        for n in range(8)
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 4791
    )


def request(job):
    nodes, extra, label = job["variant"]
    msg, opts = original(dict(job, variant="chain"))
    other, _ = clutter(dict(job, variant="clean"))
    if extra == "1":
        msg[0] = other[0]
    if label == "1":
        msg[1]["content"] = msg[1]["content"].replace(
            "程序从项目正查到目标的路径如下", "程序查证记录如下"
        )
    if nodes == "1":
        _, _, base, _ = prepared(job["index"], job["target"], "chain")
        msg[1]["content"] = msg[1]["content"].replace(
            compact(base), other[1]["content"].split("如下。", 1)[1]
        )
    return msg, opts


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
