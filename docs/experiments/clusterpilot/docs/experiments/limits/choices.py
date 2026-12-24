"""Ask for just the next operation at one frozen point, without requiring its arguments."""

import argparse
from functools import cache

from common import (
    LOCAL,
    REMOTE,
    compact,
    fields,
    local,
    measured,
    remote,
    run_batch,
    schedule,
    schema,
)
from graph import opened
from link_trial import LABELS, Tools, goal, workspace

LIMIT = 128


@cache
def points(index):
    g, s, t = workspace(LABELS[index])
    with opened(g) as k:
        host = Tools(k, s, t, "flat")
        replies = []
        for reverse in (False, True):
            r = host.call(["dependency_route", {"reverse": reverse}])
            replies.append({**r, "reverse": reverse})
            if r["decision"] != "unknown":
                break
    return goal(s, t)[1]["content"], replies


def jobs(on_device):
    cells = [
        {
            "kind": "choices",
            "index": i,
            "target": stage,
            "swapped": rev,
            "fmt": "constrained",
            "variant": ("rule" if rule else "base") + ("-reverse" if rev else ""),
        }
        for i in range(len(LABELS))
        for stage in range(len(points(i)[1]) + 1)
        for rev in (False, True)
        for rule in (False, True)
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 8294
    )


def request(j):
    question, replies = points(j["index"])
    choices = ["正查", "反查", "交卷"]
    if j["swapped"]:
        choices.reverse()
    system = "从项目端开始查，按实际结果决定下一步。reverse 为 false 是正查，为 true 是反查，每端最多查一次。只输出 JSON，action 选正查、反查或交卷。"
    if j["variant"].startswith("rule"):
        system += "connected 已证实依赖，no_path_in_scope 已排除，都可以交卷。只有 unknown 才需要从未查的一端再查。两端都未查完也要交卷，保留未知。"
    msg = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": question + "已经执行的查证：" + compact(replies[: j["target"]]),
        },
    ]
    return msg, schema(fields({"action": {"type": "string", "enum": choices}}))


def run(j, send):
    msg, settings = request(j)
    t = measured(send, j["model"], msg, settings, LIMIT)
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
