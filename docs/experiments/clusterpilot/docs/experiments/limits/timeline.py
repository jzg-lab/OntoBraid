"""Time and event controls over the one shared wrong state in the original probes."""

import argparse

from common import LOCAL, REMOTE, compact, local, measured, remote, run_batch, schedule
from isolate import EVENTS, LIMIT, STATE_RULE
from isolate import request as original
from projection import latest

CHANGES = (
    (30, "切走失败", 25, "访问成功"),
    (30, "完成切走", 25, "访问成功"),
    (30, "计划切走", 25, "访问成功"),
    (25, "切走失败", 25, "访问成功"),
    (25, "完成切走", 25, "访问成功"),
    (30, "切走失败", 23, "访问成功"),
    (30, "切走失败", 24, "访问成功"),
    (31, "完成切走", 25, "访问成功"),
    (24, "完成切走", 25, "访问成功"),
    (25, "完成切走", 30, "访问失败"),
    (25, "完成回切", 25, "访问成功"),
    (30, "完成回切", 29, "访问失败"),
)
HINT = "计划、失败不会抵消有效事件，先筛有效事件，再比较日期。"


def jobs(on_device):
    def cell(i, variant, swapped, copy=0):
        return {
            "kind": "timeline",
            "index": i,
            "variant": variant,
            "swapped": swapped,
            "target": copy,
            "fmt": "constrained",
        }

    cells = [
        cell(i, v, s)
        for i in range(len(CHANGES))
        for s in (False, True)
        for v in ("raw", "hint", "recent", "both")
    ]
    cells.extend(cell(0, "anchor", False, c) for c in range(1, 5))
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 45701
    )


def events(i, swapped):
    day, kind, access, result = CHANGES[i]
    rows = [["c52", day, kind], ["r14", access, result]]
    return rows[::-1] if swapped else rows


def request(j):
    variant = j["variant"]
    base = dict(j, kind="event", index=7, variant="proof-state")
    messages, settings = original(base)
    rows = events(j["index"], j["swapped"])
    prefix = messages[1]["content"].split(
        compact(EVENTS[7][:: -1 if j["swapped"] else 1])
    )[0]
    assert prefix.endswith("事件]。")
    if variant in ("hint", "both"):
        messages[0]["content"] = messages[0]["content"].replace(
            STATE_RULE, STATE_RULE + HINT
        )
    if variant in ("recent", "both"):
        rows = latest(rows)
        prefix = prefix.replace("记录为", "已按规则筛到最新有效日，记录为")
    messages[1]["content"] = prefix + compact(rows)
    if variant == "anchor" or (variant == "raw" and j["index"] == 0):
        assert (messages, settings) == original(base)
    return messages, settings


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
