"""Keep the chain fixed while changing which node list accompanies it."""

import argparse

from common import LOCAL, REMOTE, compact, local, measured, remote, run_batch, schedule
from worlds import CASES, LIMIT, prepared
from worlds import request as original

VIEWS = ("original", "reverse", "ends", "extra", "none", "ids")


def jobs(on_device):
    cells = [
        {
            "kind": "endpoints",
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
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 1049
    )


def request(job):
    i, s, v = job["index"], job["target"], job["variant"]
    src, dst, chain, _ = prepared(i, s, "chain")
    base = chain["nodes"]
    _, _, whole, _ = prepared(i, s, "dependencies")
    result = chain.copy()
    msg, opts = original(dict(job, variant="chain"))
    if v == "reverse":
        result["nodes"] = base[::-1]
    if v == "ends" and not base:
        result["nodes"] = [
            [f"n{src}", "project", "星禾"],
            [f"n{dst}", "database", "档案库"],
        ]
    if v == "extra":
        other = next(
            obj
            for obj in whole["nodes"]
            if obj not in base and obj[0] not in {f"n{src}", f"n{dst}"}
        )
        result["nodes"] = base + [other]
    if v == "none":
        result.pop("nodes")
    if v == "ids":
        msg[0]["content"] = (
            msg[0]["content"].split("nodes 为")[0]
            + "path 是已查出的有向路径，按顺序列关系号。"
        )
        result = {
            "path": [r[0] for r in chain["links"]],
            "truncated": chain["truncated"],
        }
    msg[1]["content"] = msg[1]["content"].replace(compact(chain), compact(result))
    return msg, opts


def run(job, send):
    msg, settings = request(job)
    t = measured(send, job["model"], msg, settings, LIMIT)
    return {"turns": [t], "status": t.get("error", "answer")}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument("--local", action="store_true")
    args = cli.parse_args()
    run_batch(
        args.tag,
        jobs(args.local),
        run,
        local if args.local else remote(),
        1 if args.local else 3,
    )
