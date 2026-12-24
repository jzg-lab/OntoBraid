"""Derive a compact report with links back to every fresh conversation."""

import json
from collections import Counter
from statistics import median

import replica_sites
from guided import VIEWS
from host import HOPS, METHODS
from release import MODES
from routing import DISCOVERY
from routing import METHODS as ROUTING

ARCHIVE = (
    "first",
    "native",
    "hops",
    "versions",
    "arguments",
    "feedback",
    "routing",
    "discovery",
    "copies",
    "recheck",
    "small",
    "small-native",
    "guided",
    "views",
)
BATCH = dict(
    zip(
        ARCHIVE,
        (
            "远程 JSON",
            "远程原生函数",
            "自行逐跳探索",
            "发布版本",
            "发布工具参数",
            "明确查询范围",
            "另查日终路由",
            "用户只说目标",
            "经副本连接的项目",
            "在原图复验副本关系",
            "本机 JSON",
            "本机原生函数",
            "本机分步选择",
            "本机解释关系与整理时间线",
        ),
    )
)
LABEL = {
    "page": "助手翻页",
    "split": "分次查询",
    "batch": "允许批量查询",
    "bundle": "一次取齐",
    "free": "自由选择",
    "onehop": "自行逐跳",
    "branches": "自选多条分支",
    "steps": "逐步读副本",
    "direct": "直接读副本",
    "collect": "自动取齐证据",
    "choose": "自由选择",
    "generic": "原参数",
    "named": "站点用途参数",
    "plain": "只给字段",
    "explicit": "注明查询范围",
    "flat": "原始三表",
    "grouped": "按项目分组",
    "tables": "三份资料",
    "explained": "补副本说明",
    "timeline": "补说明并列时间线",
    "select": "助手按需补查",
    "bulk": "程序查所有项目",
    "targeted": "程序只查疑点",
    "menu": "只有工具说明",
    "linked": "图中标可查资料",
    "asked": "用户点名来源",
    "raw": "原始图",
    "rule": "说明副本关系",
    "paths": "附登记路径",
}
WHY = {
    "ok": "正确",
    "format": "格式失败",
    "timeout": "超时",
    "limit": "到达上限",
    "stopped": "停止",
    "incomplete_graph": "未查完图",
    "incomplete_records": "未查完记录",
    "invalid_report": "答复字段错误",
    "missing": "漏报",
    "extra": "多报",
    "wrong_path": "路径错",
    "wrong_state": "状态错",
    "wrong_proof": "引证错",
    "duplicates": "项目重复",
    "outside_request": "用途或副本选择错",
    "wrong_branch": "分支错",
    "wrong_commit": "提交号错",
    "wrong_record": "单号错",
    "wrong_result": "比较或阻塞原因错",
}


def label(name):
    return {
        "gpt-6.2-sol": "Sol",
        "gpt-6.2-astra": "Astra",
        "qwen2.5-1.5b-local": "本机",
    }[name]


def matched(rows, methods):
    def key(r):
        return (r["model"], r["case"], r.get("wording"))

    keys = {key(r) for r in rows}
    for m in methods:
        keys &= {key(r) for r in rows if r["method"] == m and r["correct"]}
    return [r for r in rows if key(r) in keys and r["method"] in methods]


def failures(rows):
    counts = Counter(r["reason"] for r in rows if not r["correct"])
    return "、".join(f"{WHY.get(k, k)} {v}" for k, v in sorted(counts.items())) or "—"


def summary(rows, methods):
    out = [
        "| 方式 | 整题正确 | 证据齐 | 已交答复 | 未通过的首要原因 |",
        "|---|---:|---:|---:|---|",
    ]
    for m in methods:
        block = [r for r in rows if r["method"] == m]
        n = sum(r["correct"] for r in block)
        done = sum(r["complete"] for r in block)
        given = sum(r["answered"] for r in block)
        out.append(
            f"| {LABEL[m]} | {n}/{len(block)} | {done} | {given} | {failures(block)} |"
        )
    if rows[0].get("guided"):
        out += [
            "",
            "| 方式 | 选对库并拿到完整图 | 名单和路径正确 | 名单、状态和引用正确 |",
            "|---|---:|---:|---:|",
        ]
        for m in methods:
            block = [r for r in rows if r["method"] == m]
            named = [
                r
                for r in block
                if r["answered"] and not (r["missing"] or r["extra"] or r["duplicates"])
            ]
            targets = sum(r["graph_complete"] for r in block)
            paths = sum(not r["wrong_path"] for r in named)
            facts = sum(not r["wrong_state"] and not r["wrong_proof"] for r in named)
            out.append(f"| {LABEL[m]} | {targets} | {paths} | {facts} |")
        out += [
            "",
            "后两列单独核对，均要求提交的项目名单准确且无重复，能正确交出空名单也计入。整题仍要求两项及范围说明都正确。",
        ]
    if rows[0].get("version"):
        out += [
            "",
            "| 方式 | 首个用途填对 | 用途误填会话 | 误填次数 | 错副本请求 | 最终正确 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for m in methods:
            block = [r for r in rows if r["method"] == m]
            data = [
                sum(r["first_use"] for r in block),
                sum(r["wrong_use"] > 0 for r in block),
                sum(r["wrong_use"] for r in block),
                sum(r["wrong_read"] for r in block),
                sum(r["final_correct"] for r in block),
            ]
            out.append(f"| {LABEL[m]} | {' | '.join(map(str, data))} |")
        out.extend(
            [
                "",
                "整题正确按事先设定的严格规则判分。最终正确允许助手在同一会话里更正被宿主拦下的用途参数，仍须实际核实资料、没有请求错误副本并给出正确答复。",
            ]
        )
    if rows[0].get("routing"):
        out += [
            "",
            "| 方式 | 需查 | 实查 | 漏查 | 额外查 | 据新记录确认 | 正确保留未知 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for m in methods:
            block = [r for r in rows if r["method"] == m]
            values = [
                sum(r[k] for r in block)
                for k in (
                    "needed",
                    "checked",
                    "skipped",
                    "extra_checks",
                    "resolved",
                    "unresolved",
                )
            ]
            out.append(f"| {LABEL[m]} | {' | '.join(map(str, values))} |")
    if "right_without_coverage" in rows[0]:
        out += [
            "",
            "| 方式 | 经副本连接的项目 | 其中漏报 | 其他漏报 | 答案吻合但未查全的会话 | 结论或依据有误却报在用或已迁的项目 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for m in methods:
            block = [r for r in rows if r["method"] == m]
            total = sum(r["copy_projects"] for r in block if r["answered"])
            missed = sum(len(r["missing_via_copy"]) for r in block)
            other = sum(len(r["missing"]) for r in block) - missed
            guessed = sum(r["right_without_coverage"] for r in block)
            unsupported = sum(len(r["unsupported_claims"]) for r in block)
            out.append(
                f"| {LABEL[m]} | {total} | {missed} | {other} | {guessed} | {unsupported} |"
            )
        omitted = sum(len(r["missing"]) for r in rows)
        visible = sum(len(r["missing_visible"]) for r in rows)
        consulted = sum(len(r["missing_after_lookup"]) for r in rows)
        out += [
            "",
            f"项目按已交答复的会话逐次计数，漏报包含因漏查优先判为证据不足的情况。漏报的 {omitted} 项中，{visible} 项曾在返回里出现，{consulted} 项还单独查过日终路由。各模型标签分开看如下。",
            "",
            "| 方式 | 模型标签 | 整题正确 | 经副本连接的项目漏报 |",
            "|---|---|---:|---:|",
        ]
        for m in methods:
            for model in sorted({r["model"] for r in rows}):
                block = [r for r in rows if r["method"] == m and r["model"] == model]
                n = sum(r["correct"] for r in block)
                missed = sum(len(r["missing_via_copy"]) for r in block)
                out.append(
                    f"| {LABEL[m]} | {label(model)} | {n}/{len(block)} | {missed} |"
                )
    group = matched(rows, methods)
    if group:
        count = len(group) // len(methods)
        out.extend(
            [
                "",
                f"相同标签、相同题目下，所有方式都做对的有 {count} 组。下表只取这 {count} 组。前四列数字为合计，末列为每题耗时中位数。",
                "",
                "| 方式 | 模型请求 | 工具 | 底层读取 | Token | 秒 |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for m in methods:
            part = [r for r in group if r["method"] == m]
            assert len(part) == count
            data = [
                f"{sum(r[k] for r in part):,}"
                for k in ("rounds", "tools", "reads", "reported_tokens")
            ]
            elapsed = median(r["elapsed_ms"] for r in part) / 1000
            out.append(f"| {LABEL[m]} | {' | '.join(data)} | {elapsed:.2f} |")
    else:
        out.extend(["", "没有共同成功的题，不比较成本。"])
    if not rows[0].get("version"):
        counts = [
            sum(len(r[k]) for r in rows)
            for k in (
                "missing",
                "extra",
                "duplicates",
                "wrong_path",
                "wrong_state",
                "wrong_proof",
            )
        ]
        out.extend(
            [
                "",
                "只在已给出结构化答复的记录里逐项计数。漏报 {}，多报 {}，重复 {}，路径错误 {}，状态错误 {}，引证错误 {}。同一项目可能有多项错误。".format(
                    *counts
                ),
            ]
        )
    return out


def details(rows):
    out = [
        "",
        "<details>",
        f"<summary>展开 {len(rows)} 次首试，点编号看原始 JSON</summary>",
        "",
        "| 编号 | 模型 | 场景 | 方式 | 首试 | 轮 | 工具 | 底层读取 | Token | 秒 |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        tag = r["file"].split("/")[-1][:3]
        case = r["case"] + ("·问法" + str(r["wording"]) if "wording" in r else "")
        u = f"{r['reported_tokens']:,}" + ("*" if r["responses"] != r["rounds"] else "")
        out.append(
            f"| [{tag}]({r['file']}) | {label(r['model'])} | {case} | {LABEL[r['method']]} | "
            f"{WHY.get(r['reason'], r['reason'])} | {r['rounds']} | {r['tools']} | {r['reads']} | {u} | {r['elapsed_ms'] / 1000:.2f} |"
        )
    return [*out, "", "</details>", ""]


def outputs(all_rows):
    coverage = []
    for group, local in (("远程", False), ("本机", True)):
        rows = [r for r in all_rows if (label(r["model"]) == "本机") == local]
        requests = sum(r["rounds"] for r in rows)
        received = sum(r["responses"] for r in rows)
        tokens = sum(r["reported_tokens"] for r in rows)
        coverage.append(
            f"{group} {len(rows)} 次会话，{requests:,} 次请求中有 {received:,} 次报告用量，合计已知 {tokens:,} Token。"
        )
    doc = [
        "# 多来源只读任务逐次记录",
        "",
        "供开发 Agent 复核前台助手的首次执行。先读[结论](README.md)与[取证、判分规则](protocol.md)。每次从零开始。中断或没有模型最终答案均失败。原始 JSON 只保存受限动作、工具返回和用量等，不保留混合文本。",
        "",
        "按编号展开记录。轮数包含最后作答和失败的请求。工具为实际发起的前台资源查询。迁库的底层读取按内核查询及台账读取计，副本题按查用途、读副本、查发布列表、查详情四种操作计。二者不横向比较。Token 带星号时仅为已收到的用量。完整指标见 [metrics.json](metrics.json)。",
        "",
        f"共 {len(ARCHIVE)} 批，{len(all_rows)} 次会话。{''.join(coverage)}每批任务和条件见[实验设计](protocol.md)。原题与变体重复使用，不能汇总成产品成功率。",
        "",
        "| 组别 | 首试正确 | 模型请求 | 有用量 | 已知输入 | 已知输出 | 已知总 Token |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    parts = {
        tag: [r for r in all_rows if r["file"].split("/")[1] == tag] for tag in ARCHIVE
    }
    for tag, rows in parts.items():
        data = [
            f"{sum(r[k] for r in rows):,}"
            for k in (
                "rounds",
                "responses",
                "prompt_tokens",
                "completion_tokens",
                "reported_tokens",
            )
        ]
        doc.append(
            f"| {BATCH[tag]} | {sum(r['correct'] for r in rows)}/{len(rows)} | {' | '.join(data)} |"
        )
    for tag, rows in parts.items():
        methods = {
            "versions": tuple(MODES),
            "arguments": ("generic", "named"),
            "feedback": ("plain", "explicit"),
            "routing": ROUTING,
            "discovery": DISCOVERY,
            "copies": replica_sites.METHODS,
            "recheck": replica_sites.METHODS,
            "hops": HOPS,
            "guided": ("flat", "grouped"),
            "views": VIEWS,
        }.get(tag, METHODS)
        doc.extend(
            ["", f"## {BATCH[tag]}", "", *summary(rows, methods), *details(rows)]
        )
    return {
        "metrics.json": json.dumps(all_rows, ensure_ascii=False, indent=2) + "\n",
        "results.md": "\n".join(doc).rstrip() + "\n",
    }
