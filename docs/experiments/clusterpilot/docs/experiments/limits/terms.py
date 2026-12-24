"""Verbatim target only. Contains no graph, ranking or instructions to act."""

import argparse

from common import (
    DESCRIPTIONS,
    LOCAL,
    REMOTE,
    fields,
    local,
    measured,
    remote,
    run_batch,
    schedule,
    schema,
)
from isolate import LIMIT

NAMES = (
    "成都2",
    "成都3",
    "成都21",
    "成都02",
    "东京21",
    "东京2",
    "东京021",
    "西安2",
    "西安02",
    "镜头11",
    "剪辑室7",
    "样片1号",
    "s10",
    "S10",
    "s-10",
    "库02",
    "2026年刊",
    "甲库",
    "青叶",
    "霜降-乙",
)
TEMPLATES = ("准备检查{}。请先只读确认对象。", "要迁移{}，先核对它的依赖。")


def jobs(on_device):
    cells = [
        {
            "kind": "term",
            "index": i,
            "variant": v,
            "target": p,
            "fmt": "constrained",
            "swapped": False,
        }
        for i in range(len(NAMES))
        for p in range(2)
        for v in ("base", "tool", "copy")
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 4172
    )


def request(j):
    system = "用户指定的是登记名或别名。多个命中时需澄清，没有命中时无匹配。只输出 JSON，字段 term 抄出用户指定的完整名字，程序负责定位。"
    if j["variant"] == "tool":
        system += DESCRIPTIONS["search"]
    elif j["variant"] == "copy":
        system += "逐字复制原文里的名字，保留数字、大小写和符号。"
    user = TEMPLATES[j["target"]].format(NAMES[j["index"]])
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ], schema(fields({"term": {"type": "string"}}))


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
