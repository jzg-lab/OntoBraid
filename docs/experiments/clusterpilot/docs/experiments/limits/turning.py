"""Hold a real, inconclusive first reading fixed and vary two independent descriptions."""

import argparse
from functools import cache

import link_trial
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

LIMIT = 192
FIRST = (
    ("crowd_out", False),
    ("gap_out", False),
    ("crowd_in", True),
    ("gap_in", True),
    ("crowd_both", False),
    ("crowd_both", True),
)
ALIASES = {
    "crowd_out": ("n13", "n31"),
    "crowd_in": ("n13", "n31"),
    "gap_out": ("n9", "n58"),
    "gap_in": ("n9", "n58"),
    "crowd_both": ("nf1", "nf3"),
}
DIRECTION = {
    "bare": "",
    "brief": "reverse 只换起查端。",
    "fixed": "改从另一端核对时，只切换 reverse，from 和 to 保持原值。",
}
STATUS = "no_path_in_scope 仅指可见范围未见，unknown 表示未查完。"
VARIANTS = tuple(a + b for a in DIRECTION for b in ("", "-state"))
BASIC = "核对两个对象的登记依赖。decision 为查询判断，shown 为已展示关系号。"


def extra(variant):
    return DIRECTION[variant.split("-")[0]] + (
        STATUS if variant.endswith("-state") else ""
    )


def jobs(on_device):
    cells = [
        {
            "kind": "turning",
            "index": i,
            "swapped": v,
            "variant": tag,
            "fmt": "constrained",
            "target": 0,
        }
        for i in range(len(FIRST))
        for v in (False, True)
        for tag in VARIANTS
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 6136
    )


@cache
def observed(i):
    case, reverse = FIRST[i]
    graph, s, t = link_trial.workspace(case)
    with opened(graph) as k:
        h = link_trial.Tools(k, s, t, "route")
        reply = h.call(
            ["dependency_route", {"from": f"n{s}", "to": f"n{t}", "reverse": reverse}]
        )
        assert (
            reply["decision"] == "unknown" and reply["truncated"] and not reply["shown"]
        )
        return reply


def request(j):
    i = j["index"]
    names = ALIASES[FIRST[i][0]]
    a, b = names[::-1] if j["swapped"] else names
    args = {"from": a, "to": b, "reverse": FIRST[i][1]}
    reply = observed(i)
    instructions = (
        "只读工具 dependency_route。"
        + BASIC
        + extra(j["variant"])
        + "请只输出这一次要用的参数 JSON。from 和 to 填本次对象引用，reverse 为布尔值。"
    )
    user = (
        f"项目 {a} 在登记里依赖库 {b} 吗？上次调用参数 "
        + compact(args)
        + "，返回 "
        + compact(reply)
        + "。现在换到另一端核对同一件事，怎么填这次参数？"
    )
    endpoint = {"type": "string", "enum": list(names)}
    return [
        {"role": "system", "content": instructions},
        {"role": "user", "content": user},
    ], schema(
        fields({"from": endpoint, "to": endpoint, "reverse": {"type": "boolean"}})
    )


def run(j, send):
    messages, settings = request(j)
    t = measured(send, j["model"], messages, settings, LIMIT)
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
