"""Generate the per-batch ledger from checked metrics without any model access."""

from collections import defaultdict
from statistics import median

LABELS = {
    "qwen2.5-1.5b-local": "本机",
    "gpt-6.2-sol": "Sol",
    "gpt-6.2-astra": "Astra",
    "gpt-6.1-terra": "Terra",
}


def total(group, key):
    return sum(r[key] for r in group)


def comparisons(pairs, rows):
    lines = [
        "## 同题收起线索前后",
        "",
        "读取同一站点的配对见[八组原始编号与回执](local/pairs.json)。各行都在原本允许八次工具的轨迹上计数。观察截止到第几次工具时，已经有多少份有效回执。改变实际预算可能改变模型行为，这里没有重问模型。",
        "",
        "| 条件 | 步数更少 / 相同 / 更多 | 2 次以内 | 3 次以内 | 4 次以内 | 5 次以内 | 6 次以内 | 7 次以内 | 8 次以内 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, title in [
        ("hidden", "收起分类"),
        ("current", "正确分类"),
        ("moved", "过时分类"),
        ("unrelated", "无关分类"),
        ("indexed", "按用途查登记"),
    ]:
        group = [p["cases"][key] for p in pairs]
        changes = [r["tools_saved"] for r in group]
        compared = (
            "基准"
            if key == "hidden"
            else f"{sum(d > 0 for d in changes)} / {changes.count(0)} / {sum(d < 0 for d in changes)}"
        )
        prefix = " | ".join(
            str(sum(r["receipt_after"] <= n for r in group)) for n in range(2, 9)
        )
        lines.append(f"| {title} | {compared} | {prefix} |")
    lines.extend(
        [
            "",
            "## 同题续查分组",
            "",
            "每格分别列该轮三次中通过的次数。Sol 和 Astra 为不同的接口标签，最后一列向 Astra 另传 JSON 参数。同一张图只换编号和顺序。接口不可用的 Terra 和另做的本机小模型单列在后面的批次里。",
            "",
            "| 图 | 方式 | Sol | Astra | Astra 加 JSON |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for shape, label in [("small", "两跳"), ("deep", "五跳")]:
        for case, title in [
            ("paged", "逐跳补查"),
            ("native", "游标两条"),
            ("wide", "游标八条"),
        ]:
            cells = []
            for batch in ["page-first", "page-second", "page-json"]:
                trials = [
                    r
                    for r in rows
                    if r["batch"] == batch
                    and r["shape"] == shape
                    and r["case"] == case
                    and r["model"] != "gpt-6.1-terra"
                ]
                assert len(trials) == 3
                cells.append(str(total(trials, "correct")) + "/3")
            lines.append(f"| {label} | {title} | " + " | ".join(cells) + " |")
    return lines + [""]


def markdown(rows, pairs):
    groups = defaultdict(list)
    for r in rows:
        groups[r["batch"]].append(r)
    lines = [
        "# 逐批次数据与原始记录",
        "",
        "供开发 Agent 从[判断依据](README.md)回查。由 [audit.py](audit.py) 从独立工作区重放后生成。[完整指标](local/metrics.json)可按模型、种子和条件再聚合。[判据](protocol.md)将有证据、收到回执和最终交付分开。",
        "",
        "Sol、Astra、Terra 对应接口名 gpt-6.2-sol、gpt-6.2-astra、gpt-6.1-terra。本机指 Qwen2.5 1.5B。调用和 Token 仅含有用量响应的请求，未响应的费用未知。耗时包含失败等待。并发任务耗时不能当整批墙钟时间。",
        "",
        "| 批次 | 正确 / 尝试 | 工具 | 有用量调用 | 输入 Token | 输出 Token | 总 Token | 中位秒 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in sorted(groups.items()):
        sec = median(r["ms"] for r in group) / 1000
        lines.append(
            f"| [{name}](#{name}) | {total(group, 'correct')}/{len(group)} | {total(group, 'tools')} | {total(group, 'calls')} | {total(group, 'input'):,} | {total(group, 'output'):,} | {total(group, 'tokens'):,} | {sec:.2f} |"
        )
    lines.extend(
        [
            "",
            "编号链接到每次合成会话。页查询的三项差错依次为漏报、误报和路径错误，空名单还要验证查完可见范围。无答案时不推算错漏。副本任务记录真正被拒的误选，超过工具次数的提议另见轨迹。版本提取组的 returned 表示本地程序已交付，skip 是否正确取决于任务。",
            "",
            "每次查图统计内核报告的扫描量，包括名称定位时检查的对象，后台筛选隐藏项的实际代价没有折算。按用途查询的程序调用计入工具次数。副本读取的扫描数不含目标进程访问临时文件。",
            "",
        ]
    )
    lines.extend(comparisons(pairs, rows))
    for name, group in sorted(groups.items()):
        lines.extend(
            [
                f"## {name}",
                "",
                "| 记录 | 模型 | 条件 · 种子 | 状态 | 核对 | 工具 | 扫描 | 调用 | Token | 秒 |",
                "|---|---|---|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for r in group:
            case = " · ".join(str(x) for x in [r["shape"], r["case"], r["seed"]] if x)
            result = "通过" if r["correct"] else "未通过"
            if r["group"] == "pages" and r["status"] == "answer":
                result += " " + "/".join(
                    str(len(r[k])) for k in ("missing", "extra", "wrong")
                )
            if r.get("rejected"):
                result += f" 拒绝误选 {r['rejected']}"
            link = r["file"]
            tokens = r["tokens"] if r["calls"] else "未知"
            lines.append(
                f"| [{link[-8:-5]}]({link}) | {LABELS[r['model']]} | {case} | {r['status']} | {result} | {r['tools']} | {r['scans']} | {r['calls']} | {tokens} | {r['ms'] / 1000:.2f} |"
            )
        lines.append("")
    return "\n".join(lines)
