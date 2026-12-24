"""Follow-up single factor probes. Each request starts a new session."""

import argparse

from common import (
    LOCAL,
    REMOTE,
    compact,
    local,
    measured,
    remote,
    run_batch,
    schedule,
)
from isolate import (
    EVENTS,
    LIMIT,
    PAIRS,
    ROUTES,
    STATE_RULE,
)
from isolate import (
    request as original,
)
from projection import latest

TINY = [
    [["星禾", "requires", "档案库"]],
    [["档案库", "requires", "星禾"]],
    [["星禾", "relay", "档案库"]],
    [["星禾", "requires", "合同库"]],
]
MINIMAL = [
    [["r17", 23, "访问成功"]],
    [["r17", 24, "访问成功"]],
    [["c17", 30, "完成切走"]],
    [["c17", 30, "完成回切"]],
    [["r17", 25, "访问成功"], ["c18", 30, "完成切走"]],
    [["r17", 25, "访问成功"], ["c18", 30, "切走失败"]],
    [["r17", 25, "访问成功"], ["c18", 30, "计划切走"]],
    [["r17", 25, "访问成功"], ["c18", 25, "完成切走"]],
]
POLICY = "从星禾开始，沿 requires 或 has_copy 按起点到终点接下去，能到档案库才算依赖。不得逆行、跳过断点或沿 relay。"


def jobs(on_device):
    cells = []
    for kind, items, variants in [
        ("pick", PAIRS, ("quote", "exact")),
        ("edge", ROUTES, ("reverse_enum", "negate", "chain", "classes")),
        ("tiny", TINY, ("base", "chain")),
        (
            "event",
            EVENTS,
            (
                "state_only",
                "number",
                "proof_clean",
                "proof_enum",
                "proof_both",
                "recent",
            ),
        ),
        ("minimal", MINIMAL, ("raw", "recent")),
    ]:
        for i in range(len(items)):
            for variant in variants:
                for swapped in [False] if kind == "tiny" else [False, True]:
                    for target in [0, 1] if kind == "pick" else [0]:
                        cells.append(
                            {
                                "kind": kind,
                                "index": i,
                                "variant": variant,
                                "swapped": swapped,
                                "target": target,
                                "fmt": "constrained",
                            }
                        )
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 4024
    )


def request(j):
    i, v, kind = j["index"], j["variant"], j["kind"]
    order = -1 if j["swapped"] else 1
    if kind == "pick":
        msg, settings = original(dict(j, variant="name"))
        term = PAIRS[i][j["target"]]
        if v == "quote":
            msg[1]["content"] = msg[1]["content"].replace(term, "《" + term + "》")
        else:
            msg[0]["content"] += "只选和用户指定的库名逐字完全一致的候选。"
        return msg, settings
    if kind in ("edge", "tiny"):
        msg, settings = original(dict(j, kind="edge", variant="rule"))
        if kind == "tiny":
            msg[1]["content"] = "星禾项目依赖档案库吗？" + compact(TINY[i])
        enum = settings["response_format"]["json_schema"]["schema"]["properties"][
            "follows"
        ]["enum"]
        if v == "reverse_enum":
            enum.reverse()
        elif v == "negate":
            msg[1]["content"] = msg[1]["content"].replace(
                "依赖档案库吗", "是否不存在对档案库的依赖"
            )
        elif v == "chain":
            msg[0]["content"] += POLICY
        elif v == "classes":
            enum[:] = ["可达", "不可达"]
            msg[0]["content"] = msg[0]["content"].replace("是或否", "可达或不可达")
        return msg, settings
    rows = (EVENTS if kind == "event" else MINIMAL)[i][::order]
    single = (
        "state"
        if v in ("state_only", "number")
        else "proof"
        if v.startswith("proof")
        else "state-proof"
    )
    msg, settings = original(dict(j, kind="event", variant=single))
    props = settings["response_format"]["json_schema"]["schema"]["properties"]
    if v in ("state_only", "number"):
        msg[0]["content"] = msg[0]["content"].replace(
            STATE_RULE, STATE_RULE.split("依据")[0]
        )
    if v == "number":
        msg[0]["content"] = msg[0]["content"].replace(
            "在用、已迁或未知", "编号，1 表示在用，2 表示已迁，3 表示未知"
        )
        props["state"]["enum"] = ["1", "2", "3"]
    if v in ("proof_clean", "proof_both"):
        msg[0]["content"] = msg[0]["content"].replace("，无依据用空数组", "")
    if v in ("proof_enum", "proof_both"):
        props["proof"]["items"]["enum"] = [row[0] for row in rows]
    if v == "recent":
        rows = latest(rows)
        msg[1]["content"] = (
            "核对星禾项目现在还用不用档案库。已按规则筛到最新有效日，记录为 [记录号,日,事件]。"
            + compact(rows)
        )
    elif v == "raw":
        msg[1]["content"] = (
            "核对星禾项目现在还用不用档案库。记录为 [记录号,日,事件]。" + compact(rows)
        )
    return msg, settings


def run(job, send):
    msg, options = request(job)
    t = measured(send, job["model"], msg, options, LIMIT)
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
