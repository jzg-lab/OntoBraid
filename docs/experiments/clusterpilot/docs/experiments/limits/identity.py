"""Fresh names and aliases. Only lookup uses deterministic exact equality."""

import argparse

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
from isolate import LIMIT

CASES = [
    ("流光库", ["流光库", []], ["流光库二期", []]),
    ("镜头11", ["镜头1", []], ["镜头11", []]),
    ("东京21", ["东京21", ["旧主机"]], ["东京210", ["东京"]]),
    ("霜降-乙", ["霜降-甲", []], ["霜降-乙", []]),
    ("条码库", ["目录库", ["条码库"]], ["条码库备份", []]),
    ("东京旧站", ["东京站", ["东京"]], ["档案站", ["东京旧站", "东京北"]]),
    ("春刊", ["刊物甲", ["春刊", "旧刊"]], ["春刊样本", ["旧样"]]),
    ("s21", ["s210", ["s2"]], ["服务器21", ["s21"]]),
    ("夜班库", ["夜班库", []], ["夜班库", []]),
    ("共用库", ["共用库", []], ["原始库", ["共用库"]]),
    ("工作台", ["展台甲", ["工作台"]], ["展台乙", ["工作台"]]),
    ("青叶", ["青叶", ["新主"]], ["青叶", ["旧主"]]),
    ("成都2", ["成都12", []], ["成都21", []]),
    ("白露", ["白露库", ["白"]], ["白露原稿", []]),
    ("旧仓库", ["新仓库", ["旧仓"]], ["旧仓库备份", []]),
    ("s10", ["s1", []], ["s100", ["原s10"]]),
]


def jobs(on_device):
    cells = [
        {
            "index": i,
            "swapped": s,
            "variant": v,
            "kind": "identity",
            "target": 0,
            "fmt": "constrained",
        }
        for i in range(len(CASES))
        for s in (False, True)
        for v in ("base", "exact", "unique", "lookup")
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 741
    )


def candidates(job):
    target, *pair = CASES[job["index"]]
    return target, dict(zip(("A", "B"), pair[::-1] if job["swapped"] else pair))


def lookup(job, term):
    _, options = candidates(job)
    hits = [
        key
        for key, (name, aliases) in options.items()
        if term == name or term in aliases
    ]
    return "需澄清" if len(hits) > 1 else hits[0] if hits else "无匹配"


def request(job):
    target, options = candidates(job)
    variant = job["variant"]
    system = "用户指定的是登记名或别名。多个命中时需澄清，没有命中时无匹配。"
    if variant == "lookup":
        system += "只输出 JSON，字段 term 抄出用户指定的完整名字，程序负责定位。"
        props = {"term": {"type": "string"}}
    else:
        system += (
            "只输出 JSON，字段 pick 填对象号 A、B、需澄清或无匹配。候选为 [登记名,别名列表]。"
            + compact(options)
        )
        if variant == "exact":
            system += "只选和用户指定的库名逐字完全一致的候选。"
        if variant == "unique":
            system += "按完整登记名或完整别名逐字核对，只有唯一命中才能选对象号。"
        props = {"pick": {"type": "string", "enum": ["A", "B", "需澄清", "无匹配"]}}
    user = f"准备检查{target}。请先只读确认对象。"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ], schema(fields(props))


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
