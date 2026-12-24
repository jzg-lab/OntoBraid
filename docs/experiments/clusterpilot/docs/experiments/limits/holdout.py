"""Unseen route lengths and ID permutations. Two presentations, identical facts."""

import argparse
from functools import cache

from common import LOCAL, REMOTE, compact, local, measured, remote, run_batch, schedule
from graph import opened
from pair import pair_graph
from routes import ask
from verdict import LIMIT, project
from verdict import request as original

SEEDS = (37, 91, 143)
SCENES = [(n, w, "plain") for n in (3, 5, 7, 12, 32) for w in (1, 2, 5, 8)] + [
    (5, 2, case) for case in ("reverse", "relay", "capped")
]


def jobs(on_device):
    cells = [
        {
            "kind": "holdout",
            "index": i,
            "target": s,
            "swapped": False,
            "variant": v,
            "fmt": "constrained",
        }
        for i in range(len(SCENES))
        for s in range(len(SEEDS))
        for v in ("nested", "flat")
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 8273
    )


def fixture(i, s):
    n, _, case = SCENES[i]
    return pair_graph(n, 1, 1, case, SEEDS[s])


@cache
def query(i, s):
    _, width, case = SCENES[i]
    g, src, dst = fixture(i, s)
    with opened(g) as k:
        a, _ = ask(k, src, dst, False, 1 if case == "capped" else 128, width)
    return src, dst, project(a, src, dst, "ids")


def request(j):
    src, dst, answer = query(j["index"], j["target"])
    data = answer.copy()
    msg, settings = original(dict(j, index=0, target=0, variant="ids"))
    if j["variant"] == "flat":
        d = data["decision"]
        summary = d["connected"] if isinstance(d, dict) else {}
        data["decision"] = "connected" if summary else d
        data["hops"] = summary.get("hops")
        data["omitted"] = summary.get("omitted", 0)
    msg[1]["content"] = f"项目 n{src} 依赖库 n{dst} 吗？" + compact(data)
    return msg, settings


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
