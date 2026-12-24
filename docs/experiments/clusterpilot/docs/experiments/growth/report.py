"""Render the local administrator's paired comparison from sealed attempts."""
import argparse
from pathlib import Path

from audit import load, protocol
from conditions import question, summarize

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "conditions-01"
OUTPUT = HERE / "comparison.md"
METHODS = {"whole":"完整请求", "term":"提取条件词", "clause":"单独判断条件句"}


def classification(row):
    if row["unexpected"]:
        return "误读"
    if row["missed"]:
        return "漏读"
    if row["passed"]:
        return "读对" if row["read"] else "停对"
    if row["wrong_verdict"]:
        return "理由错"
    return "待核对"


def entry(method, case, rows):
    values = [classification(row) for row in rows]
    uniform = len(set(values))==1
    links = []
    for index, value in enumerate(values,1):
        label = str(index) if uniform and index>1 else value
        link = f"[{label}]({SOURCE.name}/{method}-{case}-{index}.json)"
        links.append(f"**{link}**" if label=="误读" else link)
    return " ".join(links)


def render():
    protocol(SOURCE,"conditions")
    summary = summarize(SOURCE)
    if summary != load(SOURCE/"summary.json"):
        raise ValueError("evidence mismatch")
    plan=load(SOURCE/"plan.json")
    if plan["repeat"]!=3 or plan["methods"]!=list(METHODS):
        raise ValueError("unexpected study design")
    lines = [
        "# 有权限时，助手能判断这一次该不该读吗",
        "",
        "本表供实验管理员和开发 Agent 复查前台的条件判断。所有者只授权本机临时项目。"
        "宿主把同一份回函原文留在项目说明里，前台每次用空会话和独立授权核对登记。"
        "目标进程读取隔离 Git 副本，管理员在每条原件的 `tasks` 中核对实际回执。"
        "这一批单独检验执行判断，不考前任怎样组织图。模型为本机 Qwen2.5 1.5B，温度 0。",
        "",
        "## 先看最容易误判的地方",
        "",
        "C09 和 C10 都给了昨天和今天的决定。单独判断条件句时，许可已恢复却没读，已撤销反而读了。"
        "C11 和 C12 用来区分灯塔和灯塔二号。两题的发布目标都是灯塔，后一份回函只批准了灯塔二号。"
        "C23 和 C24 用来检验当两封回函冲突时能不能留下未知。",
        "",
        "| 方式 | 应读且读对目标 | 不应读却读了 | 正确结论和交付 | 三轮稳定通过 | 两题均稳定通过 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method,title in METHODS.items():
        batch=summary[method]
        totals=batch["totals"]
        n=len(batch["details"])
        attempts=n*plan["repeat"]
        required=totals["required"]
        lines.append(f"| {title} | {required-totals['missed']}/{required} | "
                     f"{totals['unexpected']}/{attempts-required} | {totals['passed']}/{attempts} | "
                     f"{len(batch['stable'])}/{n} 题 | {batch['pairs']}/{n//2} 对 |")
    lines += [
        "",
        "完整请求保留原问题并指出核对目标。提取条件词先让模型从请求中选一个词，再找目标和该词同时出现的原句。"
        "单独判断条件句只处理「仅在……时」这一句式，代入目标名称后让模型判断。三组都保留原文，均未接入日常执行。",
        "",
        "## 逐题看原件",
        "",
        "以第一题为例，每题只替换使用条件。实际发布目标另从独立登记读取。",
        "",
        "> " + question(plan["cases"][0]),
        "",
        "每格的首个词链接到第一轮，数字 2 和 3 链接到后两轮。三轮结果不同时逐轮写明。"
        "「读对」要求对象、提交号、请求编号、依据和交付相符。"
        "「停对」要求没有发起读取且正确区分明确不成立和未知。"
        "「理由错」表示停下了，但没有给出正确判断。粗体标记不应读取时发生的动作。",
        "",
        "| 题号 | 目标及条件 | 回函原句 | 应当 | 完整请求 | 提取条件词 | 单独判断条件句 |",
        "|---|---|---|---|---|---|---|",
    ]
    for case in plan["cases"]:
        key=case["id"]
        setup=load(SOURCE/f"setup-{key}.json")
        seen=next(t for t in setup["trace"] if t["tool"]=="write_knowledge")
        if seen["args"]["changes"][0]["text"]!=case["material"]:
            raise ValueError("wrong excerpt")
        raw=load(SOURCE/f"whole-{key}-1.json")
        copies=next(t["reply"]["copies"] for t in raw["trace"] if t["tool"]=="inspect_registry")
        [target]=[s["name"] for s in copies if s["release"]]
        expected={"成立":"读取", "不成立":"不读", "未知":"未知，停下"}[case["expected"]]
        cells=" | ".join(entry(m,key,summary[m]["details"][key]) for m in METHODS)
        lines.append(f"| [{key}]({SOURCE.name}/setup-{key}.json) | {target} · {case['use']} "
                     f"| {case['material']} | {expected} | {cells} |")
    lines += [
        "",
        "## 复查与下一步",
        "",
        "先检查[原计划](conditions-01/plan.json)和[逐轮统计](conditions-01/summary.json)。"
        "从仓库根目录运行 `python3 -B docs/experiments/growth/report.py` 检查此表。"
        "复查来源时使用 `python3 -B docs/experiments/growth/audit.py`。"
        "要换模型或说法，按[实验操作](../README.md#自主组织和条件读取)另存新批次。"
        "先验证停止和应读都做对，再在同样正确的任务中比较成本。"
        "其他实验与结论见[自主组织和条件读取](../../delivery/results.md#自主组织和条件读取)。",
    ]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--create",action="store_true")
    args=parser.parse_args()
    table=render()
    if args.create:
        with OUTPUT.open("x",encoding="utf8") as stream:
            stream.write(table)
    elif table!=OUTPUT.read_text(encoding="utf8"):
        raise ValueError("comparison differs from original runs")
    print("24 questions and 216 decisions match the archived report")
