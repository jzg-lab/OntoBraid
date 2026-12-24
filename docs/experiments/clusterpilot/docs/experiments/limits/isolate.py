"""Single-decision experiments. This module holds materials, never the grading key."""

import argparse

from common import (
    COPY_RULE,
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

PAIRS = [
    ("邮件库", "异地存档"),
    ("分镜库", "异地存档"),
    ("归档库", "归档库备份"),
    ("仓单甲", "仓单乙"),
]

EVENTS = [
    [["r61", 29, "访问成功"]],
    [["c54", 29, "完成切走"]],
    [["r75", 23, "访问成功"], ["c83", 20, "完成切走"]],
    [["c22", 30, "计划切走"], ["r51", 29, "访问失败"]],
    [["r25", 29, "访问成功"], ["c39", 30, "完成切走"]],
    [["c45", 28, "完成切走"], ["r91", 29, "访问成功"]],
    [["r38", 29, "访问成功"], ["c21", 29, "完成切走"]],
    [["c52", 30, "切走失败"], ["r14", 25, "访问成功"]],
]
ROUTES = [
    [["星禾", "has_copy", "西区副本"], ["西区副本", "requires", "档案库"]],
    [["星禾", "requires", "汇总服务"], ["汇总服务", "requires", "档案库"]],
    [["星禾", "has_copy", "西区副本"], ["档案库", "requires", "西区副本"]],
    [["星禾", "relay", "汇总服务"], ["汇总服务", "requires", "档案库"]],
    [
        ["星禾", "has_copy", "西区副本"],
        ["西区副本", "requires", "合同库"],
        ["东区副本", "requires", "档案库"],
    ],
    [["星禾", "has_copy", "西区副本"], ["独立服务", "requires", "档案库"]],
]
STATE_RULE = "只认第24到30天（含）的访问成功、完成回切（在用）、完成切走（已迁）。按最新有效日判断，同日相反为未知，没有效事件也是未知。依据填最新有效日所有有效记录号，无依据用空数组。"
STATES = ["在用", "已迁", "未知"]
LIMIT = 192


def jobs(on_device):
    cells = []
    for kind, items, variants in [
        ("pick", PAIRS, ("name", "code")),
        ("event", EVENTS, ("state", "proof", "state-proof", "proof-state")),
        ("edge", ROUTES, ("base", "rule")),
    ]:
        for i in range(len(items)):
            for variant in variants:
                for swapped in (False, True):
                    for target in [0, 1] if kind == "pick" else [0]:
                        for fmt in ("constrained", "object"):
                            cells.append(
                                {
                                    "kind": kind,
                                    "index": i,
                                    "variant": variant,
                                    "swapped": swapped,
                                    "target": target,
                                    "fmt": fmt,
                                }
                            )
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 31719
    )


def request(job):
    order = -1 if job["swapped"] else 1
    i = job["index"]
    variant = job["variant"]
    if job["kind"] == "pick":
        pair = PAIRS[i]
        target = pair[job["target"]]
        options = dict(zip(("A", "B"), pair[::order]))
        values = list(options) if variant == "code" else list(options.values())
        key = "字母代号" if variant == "code" else "完整名称"
        system = f"从这两个已登记的库中选择用户准确说出的目标，只输出 JSON，一个字段 pick 填目标的{key}。候选 {compact(options)}"
        user = f"准备迁移{target}。请只读核对可见的项目。"
        form = fields({"pick": {"type": "string", "enum": values}})
    elif job["kind"] == "event":
        definitions = {
            "state": {"type": "string", "enum": STATES},
            "proof": {"type": "array", "items": {"type": "string"}},
        }
        descriptions = {
            "state": "state 填在用、已迁或未知",
            "proof": "proof 填依据的记录号数组",
        }
        keys = variant.split("-")
        system = (
            STATE_RULE
            + "只输出 JSON，按下面的顺序输出字段，"
            + "，".join(descriptions[k] for k in keys)
            + "。"
        )
        user = "核对星禾项目现在还用不用档案库。记录为 [记录号,日,事件]。" + compact(
            EVENTS[i][::order]
        )
        form = fields({k: definitions[k] for k in keys})
    else:
        system = "完整登记每行 [起点,关系,终点]。requires 表示依赖，has_copy 表示有副本，relay 只表示中继。"
        if variant == "rule":
            system += COPY_RULE
        system += "只问登记，直接或间接依赖都算。输出 JSON，字段 follows 填是或否。"
        user = "星禾项目依赖档案库吗？" + compact(ROUTES[i][::order])
        form = fields({"follows": {"type": "string", "enum": ["是", "否"]}})
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    return messages, schema(form) if job["fmt"] == "constrained" else {
        "response_format": {"type": "json_object"}
    }


def run(job, send):
    messages, settings = request(job)
    t = measured(send, job["model"], messages, settings, LIMIT)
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
