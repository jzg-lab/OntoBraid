"""Control for response shape and explanation when only path evidence is elided."""

import argparse
from functools import cache

from common import (
    DESCRIPTIONS,
    LOCAL,
    REMOTE,
    compact,
    local,
    measured,
    remote,
    run_batch,
    schedule,
)
from graph import opened
from routes import ask
from verdict import LIMIT, project
from verdict import request as original
from worlds import CASES, fixture

SCENES = [(case, width) for case in ("plain", "host") for width in (1, 2, 3, 4)] + [
    (case, 2) for case in ("gap", "concept", "relay", "capped")
]
VIEWS = ("original", "word", "flat", "both", "translated")
NOTE = "核对 from 到 to 的登记依赖。reverse 只换起查端。connected 表示有依赖，omitted 只省略展示的中段，仍是依赖。unknown 表示未查完。"


def jobs(on_device):
    cells = [
        {
            "kind": "omission",
            "index": i,
            "target": s,
            "swapped": False,
            "variant": v,
            "fmt": "constrained",
        }
        for i in range(len(SCENES))
        for s in (0, 1)
        for v in VIEWS
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 9716
    )


@cache
def query(i, s):
    case, width = SCENES[i]
    g, src, dst = fixture(case, (17, 53)[s])
    with opened(g) as k:
        a, _ = ask(k, src, dst, False, 2 if case == "capped" else 256, width)
    return src, dst, project(a, src, dst, "ids")


def request(j):
    v = j["variant"]
    src, dst, answer = query(j["index"], j["target"])
    data = answer.copy()
    msg, settings = original(
        dict(j, index=CASES.index(SCENES[j["index"]][0]), variant="ids")
    )
    if v in ("word", "both"):
        msg[0]["content"] = msg[0]["content"].replace(
            DESCRIPTIONS["dependency_route"], NOTE
        )
    if v in ("flat", "both", "translated"):
        d = data["decision"]
        summary = d["connected"] if isinstance(d, dict) else {}
        data["decision"] = "connected" if summary else d
        data["hops"] = summary.get("hops")
        data["omitted"] = summary.get("omitted", 0)
    if v == "translated":
        data["decision"] = {
            "connected": "依赖",
            "no_path_in_scope": "未见",
            "unknown": "未查完",
        }[data["decision"]]
        msg[0]["content"] = (
            NOTE
            + "照录 decision 到 state，shown 到 via，省略跳数填 omitted。只输出 JSON。"
        )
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
