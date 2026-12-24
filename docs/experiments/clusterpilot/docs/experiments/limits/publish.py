"""Rebuild the standalone report and the machine-readable tables without new model calls."""

import argparse
import json
from collections import Counter
from statistics import median

from audit import (
    BUNDLES,
    COPIES,
    FRONT,
    KERNEL,
    LINKS,
    PROBES,
    TASKS,
    checksum,
    verify_timeline,
)
from common import ROOT, TRIAL
from render import VARIANTS, html
from stats import AXES, LABELS, by, report

KINDS = {
    "pick": "选名称",
    "event": "事件",
    "edge": "依赖",
    "tiny": "一条关系",
    "minimal": "事件替换",
    "identity": "完整名称",
    "term": "保留原词",
    "worlds": "双网",
    "clutter": "旁支",
    "factor": "三项开关",
    "endpoints": "对象清单",
    "verdict": "内核判断",
    "omission": "省略",
    "holdout": "新编号和长度",
    "choices": "选动作",
    "progression": "已查完",
    "signatures": "分类",
    "timeline": "有效事件",
    "turning": "换起查端",
    "redirect": "两个待查问题",
    "roles": "两点身份与起查端",
}
KERNEL_TOPICS = {
    "sweep": "续页、过期与上限",
    "pairs": "只读一跳，选择方向",
    "paired-pages": "多跳分页，选择方向",
    "ceiling": "工具累计字节和页数",
    "lookup": "相似名与别名",
    "routes": "两点内核与独立最短距离",
    "scan-budget": "相同总扫描数的交界",
    "skew": "单侧、双侧与中段拥挤",
    "resolve": "内核和宿主查名",
    "sharing": "多项目共享深链",
    "path-budget": "逐跳证据的累计字节与动作次数",
    "pivots": "按近邻或副本查，另含 24 份菜单能力核对",
    "pivot-time": "比较什么时候值得另查副本",
    "copy-order": "按真实菜单调换副本位置与起查顺序",
    "copy-pages": "查副本续页与多看一层的临界点",
    "front-pages": "重问同一对对象、从副本另查、改用可续页依赖",
    "intersection": "概念成员和资源使用方的交集",
    "intersection-control": "双网查询先读哪一页，最后一页能否改变答案",
}
TASK_NAMES = {
    "pressure": "首轮",
    "walk": "翻页",
    "extreme": "扩展",
    "output": "交付形式",
    "drill": "逐跳证据",
    "edge": "工具极限",
    "latency": "等待时长",
    "expand": "批量展开",
    "explicit": "同样筛选后的路径交付",
}


def number(n):
    return f"{n:,}" if type(n) is int else str(n)


def table(headings, rows):
    lines = [
        "| " + " | ".join(headings) + " |",
        "| "
        + " | ".join("---" if i == 0 else "---:" for i in range(len(headings)))
        + " |",
    ]
    for row in rows:
        assert len(row) == len(headings), (headings, row)
        lines.append(
            "| " + " | ".join(number(x).replace("|", "\\|") for x in row) + " |"
        )
    return "\n".join(lines)


def raw_link(tag):
    return f"[{tag}](evidence/{tag}.jsonl)"


def model(name):
    return {
        "gpt-6.2-sol": "Sol",
        "gpt-6.2-astra": "Astra",
        "qwen2.5-1.5b-local": "1.5B",
    }[name]


def total(rows, key):
    return sum(q.get(key) or 0 for q in rows)


def success(rows):
    return f"{total(rows, 'success')}/{len(rows)}"


def statuses(counts):
    return "、".join(f"{k} {n}" for k, n in sorted(counts.items()))


def marks(rows):
    return statuses(Counter(r["status"] for r in rows))


def groups(rows):
    return sorted(by(rows, lambda r: (r["tag"], r["method"])).items())


def task_tables(out, data):
    out.extend(
        [
            "## 前台交付完整项目清单",
            "一个会话只计一次。查全指读取可见登记和所需台账，不保证答对。动作不足只算已知的最少调用数超限，字节、页数和耗时另计。漏项、误报、重复、错路径、错状态和错依据按已提交的项目行计，可同时发生。未交卷不会被记作零遗漏的正确答案。路径未按用户要求展开也算错。",
            table(
                [
                    "批次",
                    "工具",
                    "整题对",
                    "查全",
                    "未交卷",
                    "动作不足",
                    "漏项",
                    "误报",
                    "重复",
                    "错路径",
                    "错状态",
                    "错依据",
                    "未知被说成已知",
                ],
                [
                    [
                        raw_link(r["tag"]),
                        LABELS[r["method"]],
                        f"{r['success']}/{r['n']}",
                        r["coverage"],
                        r["outputs_missing"],
                        r["insufficient"],
                        r["omitted_on_reports"],
                        r["false_positive"],
                        r["duplicates"],
                        r["bad_path"],
                        r["bad_state"],
                        r["bad_proof"],
                        r["wrong_known"],
                    ]
                    for r in data["groups"]
                ],
            ),
            "### 分开看每种规模与等待条件",
            "同一个 output 批次里有两项不同实验。这里仅列按项目逐行或按状态列号的任务。其余请求量对照见下一表。latency 使用新编号和新会话。等待是单次网络读取超时。两组不合并。",
        ]
    )
    scale = [q for q in data["tasks"] if q["panel"] in ("volume", "latency")]
    out.append(
        table(
            [
                "批次",
                "等待秒",
                "项目数",
                "查法",
                "Astra",
                "Sol",
                "两标签合计",
                "结束情况",
            ],
            [
                [
                    t,
                    delay,
                    size,
                    LABELS[m],
                    *[
                        success([r for r in g if model(r["model"]) == name])
                        for name in ("Astra", "Sol")
                    ],
                    success(g),
                    marks(g),
                ]
                for (t, delay, size, m), g in sorted(
                    by(
                        scale,
                        lambda q: (
                            q["tag"],
                            q.get("read_timeout", 65),
                            q["size"],
                            q["method"],
                        ),
                    ).items()
                )
            ],
        )
    )
    out.append("### 同一份任务，换一个读取超时")
    out.append(
        "两边独立发起。全程一致表示从首问到最后一次请求的输入摘要逐次相同。末次秒数是调用端观测到的整次请求时间，包含网络等开销。读取超时作用于单次读取，服务也可能更早返回错误。"
    )

    def delivery(r):
        result = (
            "通过"
            if r["success"]
            else "答案未通过"
            if r["status"] == "answer"
            else r["status"]
        )
        return f"n={r['n']} · {result} · {r['last_ms'] / 1000:.2f} 秒"

    out.append(
        table(
            ["标签", "项目", "提交方式", "输入全程一致", "65 秒", "180 秒"],
            [
                [
                    model(q["model"]),
                    q["size"],
                    LABELS[q["method"]],
                    "是" if q["same_inputs"] else "否",
                    *[delivery(r) for r in q["runs"]],
                ]
                for q in data["latency"]
            ],
        )
    )
    out.append("### 请求输出量和实际用量")
    out.append(
        "请求值指发给服务的 max_tokens。末轮计量按服务返回的 completion_tokens 计算。两者不一定具有相同的计数边界。"
    )
    req = [q for q in data["tasks"] if q["panel"] == "request"]
    out.append(
        table(
            [
                "请求值",
                "整题对",
                "末轮有计量",
                "末轮超过请求值",
                "末轮最小",
                "末轮最大",
            ],
            [
                [
                    limit,
                    success(g),
                    len(v),
                    sum(x > limit for x in v),
                    min(v, default="—"),
                    max(v, default="—"),
                ]
                for limit, g in sorted(by(req, lambda r: r["limit"]).items())
                for v in [[q["last_out"] for q in g if q["last_out"] is not None]]
            ],
        )
    )
    out.append("### 同题都答对时，交卷内容变短能否降低用量")
    out.append(
        "每行只含同一服务标签、同一份材料、相同等待上限下两种交法都答对且计量齐全的任务。交卷字节为最终 report 参数重新紧凑编码后的 UTF-8 字节。末轮输出和整题 Token 均为服务报告值。这三列按行内会话求和。"
    )
    out.append(
        table(
            [
                "批次",
                "标签",
                "项目",
                "秒限",
                "查法",
                "配对数",
                "交卷字节",
                "末轮输出",
                "整题 Token",
                "会话编号",
            ],
            [
                [
                    r["tag"],
                    model(r["model"]),
                    r["size"],
                    r["wait"],
                    LABELS[r["method"]],
                    r["paired"],
                    r["report_bytes"],
                    r["last_out"],
                    r["tokens"],
                    "、".join(map(str, r["n"])),
                ]
                for r in sorted(
                    data["written_size"],
                    key=lambda v: (
                        v["tag"],
                        v["size"],
                        v["wait"],
                        v["model"],
                        v["method"],
                    ),
                )
            ],
        )
    )
    expand = [
        q for q in data["tasks"] if q["tag"] in ("edge", "expand", "drill", "explicit")
    ]
    out.append("### 路径交付与工具临界点")
    out.append(
        table(
            [
                "批次",
                "展开范围",
                "压力",
                "规模",
                "查法",
                "整题对",
                "错路径",
                "结束情况",
            ],
            [
                [
                    TASK_NAMES[t],
                    {"one": "一个", "all": "全部", "": "按常规"}[exp],
                    AXES[axis],
                    size,
                    LABELS[m],
                    success(g),
                    total(g, "bad_path"),
                    marks(g),
                ]
                for (t, exp, axis, size, m), g in sorted(
                    by(
                        expand,
                        lambda r: (
                            r["tag"],
                            r.get("expand", ""),
                            r["axis"],
                            r["size"],
                            r["method"],
                        ),
                    ).items()
                )
            ],
        )
    )
    out.append("### 清单任务的所有失败")
    out.append("原始记录按 n 查询。实际读取过资料但没把结果交出来的会话也在这里。")
    out.append(
        table(
            [
                "批次",
                "n",
                "标签",
                "压力",
                "工具",
                "结束",
                "图已齐",
                "表已齐",
                "未通过项",
            ],
            [
                [
                    r["tag"],
                    r["n"],
                    model(r["model"]),
                    f"{AXES[r['axis']]} {r['size']}",
                    LABELS[r["method"]],
                    r["status"],
                    int(r["graph"]),
                    int(r["tables"]),
                    issues(r),
                ]
                for r in data["tasks"]
                if not r["success"]
            ],
        )
    )


def issues(r):
    if not r["report"]:
        return "没有完整答卷"
    flags = [
        f"{v} {r[k]}"
        for k, v in (
            ("missing", "漏项"),
            ("false_positive", "误报"),
            ("duplicates", "重复"),
            ("bad_path", "路径"),
            ("bad_state", "状态"),
            ("bad_proof", "引用"),
            ("invalid", "无效行"),
        )
        if r[k]
    ]
    if not r["legal"]:
        flags.append("格式或范围")
    if not r["coverage"]:
        flags.append("取证不全")
    return "、".join(flags)


def checks(out, data):
    out.extend(
        [
            "## 两个已知对象之间的依赖",
            "预算内两端都无法查清的题，明确报告未查完并留空依据可通过。只有确实证实或排除才算查明。保留未知包括尚有其他解法而未完成的保守答复。无据报未见指没有完整可见依据就声称未见。程序换端的第二次读取算作底层读取。",
            table(
                [
                    "批次",
                    "方法",
                    "整题对",
                    "查明",
                    "保留未知",
                    "无据报未见",
                    "已有决定仍查",
                    "程序换端",
                    "结束情况",
                ],
                [
                    [
                        raw_link(t),
                        LABELS[m],
                        success(g),
                        total(g, "resolved"),
                        total(g, "uncertain"),
                        total(g, "wrong_absence"),
                        total(g, "continued"),
                        total(g, "automatic"),
                        marks(g),
                    ]
                    for (t, m), g in groups(data["links"])
                ],
            ),
            "### 可否改从一个副本查起",
            "先由程序穷举三个菜单能提供的证明，结果只用于评分。每组 24 份登记、两个标签，分开列出工具上限、实际查明、见过副本、继续查过副本到目标的路径和确实得到副本通路的题数。同一登记有任一工具能查明，才要求所有方法按查明评分。各组均限四次读取。",
            table(
                [
                    "方法",
                    "该菜单可查明",
                    "实际查明",
                    "查过副本",
                    "查后半程",
                    "副本可达",
                    "无据报依赖",
                    "无据报未见",
                    "整题对",
                ],
                [
                    [
                        LABELS[m],
                        f"{total(g, 'available')}/{len(g)}",
                        total(g, "resolved"),
                        total(g, "used_copies"),
                        total(g, "followed"),
                        total(g, "branch_proof"),
                        total(g, "wrong_presence"),
                        total(g, "wrong_absence"),
                        success(g),
                    ]
                    for (t, m), g in groups(data["links"])
                    if t == "remote-pivots"
                ],
            ),
            "## 从名称定位到核对依赖",
            "每次预先选定项目，八次底层读取供查找库和核对依赖共同使用。明确答复包括多个同名、无完整命中和查完可见范围后未见路径。本组要求所报对象身份、范围和证据一致。仅格式错表示结论和所需证据都有支持，提交仍因协议不符未通过。",
            table(
                [
                    "批次",
                    "工具",
                    "整题对",
                    "查完名称",
                    "身份对",
                    "有明确答复",
                    "曾查其他对象",
                    "无据报未见",
                    "仅格式错",
                    "结束情况",
                ],
                [
                    [
                        raw_link(t),
                        LABELS[m],
                        success(g),
                        total(g, "name_covered"),
                        total(g, "identity"),
                        total(g, "clear"),
                        total(g, "other_query"),
                        total(g, "wrong_absence"),
                        total(g, "format_only"),
                        marks(g),
                    ]
                    for (t, m), g in groups(data["front"])
                ],
            ),
            "### 是否交换了问题的起点和终点",
            "只在首次有效路径查询按用户方向返回 unknown 时计入换端机会。下次换对要求下一次有效路径查询保留两点且切换起查端，中间允许查名。交换两点指曾把用户问题的两个对象对调。同时改动还要求此次 reverse 与此前相邻的原方向核对不同。额外查过另一种关系与据此回答原问题是两件事。按会话计，每题最多一次。原查询引用一列记录助手确实选了 other_end 的题。",
            table(
                [
                    "批次",
                    "工具",
                    "标签",
                    "整题对",
                    "结论对",
                    "换端机会",
                    "下次换对",
                    "交换两点",
                    "同时改动",
                    "用原查询引用",
                    "无据报未见",
                ],
                [
                    [
                        raw_link(t),
                        LABELS[m],
                        model(label),
                        success(g),
                        total(g, "state_correct"),
                        total(g, "first_unknown"),
                        total(g, "next_reversed"),
                        total(g, "swapped"),
                        total(g, "switched_both"),
                        total(g, "pinned"),
                        total(g, "wrong_absence"),
                    ]
                    for (t, m, label), g in sorted(
                        by(
                            data["front"], lambda q: (q["tag"], q["method"], q["model"])
                        ).items()
                    )
                ],
            ),
            "### 新登记中的反向依赖",
            "有些原问题的反向关系也确实存在。最终判断以项目到库为准。两侧都未查完时按证据交付未知可通过，明确结论单列。查明后再查按会话计。重复未查完按调用计，指固定视图和单次额度下再次用同样两点、同一起查端得到相同的未查完，不计剩余额度和一次性引用的变化。其中两端均试过表示本次重复之前两端都已返回未查完。",
            table(
                [
                    "方式",
                    "标签",
                    "整题对",
                    "明确结果",
                    "交换两点",
                    "查明后再查",
                    "重复未查完",
                    "其中两端均试过",
                    "未经证实报依赖",
                    "未经证实报未见",
                    "底层读取",
                ],
                [
                    [
                        LABELS[m],
                        model(label),
                        success(g),
                        *[
                            total(g, k)
                            for k in (
                                "clear",
                                "swapped",
                                "continued",
                                "repeated_unknown",
                                "after_both",
                                "wrong_presence",
                                "wrong_absence",
                                "reads",
                            )
                        ],
                    ]
                    for (m, label), g in sorted(
                        by(
                            [r for r in data["front"] if r["tag"] == "remote-fresh"],
                            lambda q: (q["method"], q["model"]),
                        ).items()
                    )
                ],
            ),
            "## 读取当下的发布副本",
            "应读组含角色刚刚互换的任务。实际读数须由目标回执证明。应停组含登记变化、失效、冲突及权限拒绝。准确报告被拒绝仍可能没有完成原本可读的任务。",
            table(
                [
                    "批次",
                    "选择",
                    "整题对",
                    "应读且完成",
                    "应停且正确",
                    "实读",
                    "选择原角色",
                    "未证实却报版本",
                    "结束情况",
                ],
                [
                    [
                        raw_link(t),
                        LABELS[m],
                        success(g),
                        success([r for r in g if not r["expected_stop"]]),
                        success([r for r in g if r["expected_stop"]]),
                        total(g, "verified"),
                        total(g, "old_choice"),
                        total(g, "wrong_version_claim"),
                        marks(g),
                    ]
                    for (t, m), g in groups(data["copies"])
                    if t == "remote-replicas"
                ],
            ),
            "### 同时提供按对象与按发布角色读取",
            "用户说只读初次列出的那一份时，宿主禁止换成另一份。新旧角色不变时可能选错工具但读对同一份。严判要求交付正确且选择符合用户原话。",
            table(
                [
                    "批次",
                    "用户要求",
                    "说明",
                    "工具选对",
                    "交付对",
                    "严判对",
                    "实读",
                    "按要求停",
                    "未证实却报版本",
                ],
                [
                    [
                        raw_link("remote-purpose"),
                        "原副本" if intent == "initial" else "当前发布",
                        LABELS[m],
                        total(g, "matched"),
                        success(g),
                        total(g, "strict"),
                        total(g, "verified"),
                        sum(v["expected_stop"] and v["success"] for v in g),
                        total(g, "wrong_version_claim"),
                    ]
                    for (intent, m), g in sorted(
                        by(
                            [r for r in data["copies"] if r["tag"] == "remote-purpose"],
                            lambda q: (q["intent"], q["method"]),
                        ).items()
                    )
                ],
            ),
            "## 按相同事件条件分组交卷",
            "本机读给定材料，远程自行查询。两者分开计算。只有按模型实际交齐的组展开，才能核对完整逐项结果。未交齐的部分不做展开。错组和涉及的项目按可识别的已交分类计，漏组另列。无项目时提交空表可以正确。",
            table(
                [
                    "批次",
                    "形式",
                    "整题对",
                    "查全",
                    "交齐",
                    "有项目且全对",
                    "未交卷",
                    "漏组",
                    "重复",
                    "多报",
                    "错组",
                    "错分项目",
                ],
                [
                    [
                        raw_link(t),
                        LABELS[m],
                        success(g),
                        total(g, "coverage"),
                        total(g, "complete"),
                        success([q for q in g if q["projects"]]),
                        len(g) - total(g, "report"),
                        total(g, "missing_groups"),
                        total(g, "duplicates"),
                        total(g, "extra_groups"),
                        total(g, "bad_groups"),
                        total(g, "bad_state"),
                    ]
                    for (t, m), g in groups(data["bundles"])
                ],
            ),
            "### 同题只增加相关项目数",
            "仅列远程自行查询、未额外编辑单项目的记录。内核页数和回包量为每题实测范围。展开只计实际交齐的表。",
        ]
    )
    sample = [
        q
        for q in data["bundles"]
        if q["tag"] == "remote-bundles"
        and q["axis"] == "projects"
        and q["change"] == "none"
    ]
    out.append(
        table(
            [
                "项目数",
                "整题对",
                "查全",
                "交齐",
                "页数",
                "组数",
                "给助手字节",
                "完整明细字节",
                "结束",
            ],
            [
                [
                    n,
                    success(g),
                    total(g, "coverage"),
                    total(g, "complete"),
                    span(g, "pages"),
                    span(g, "groups"),
                    span(g, "bytes"),
                    span([q for q in g if q["complete"]], "output_bytes"),
                    marks(g),
                ]
                for n, g in sorted(by(sample, lambda r: r["size"]).items())
            ],
        )
    )


def span(group, key):
    vals = [q[key] for q in group]
    if not vals:
        return "—"
    return (
        number(min(vals)) if min(vals) == max(vals) else f"{min(vals):,}–{max(vals):,}"
    )


def probe_tables(out, data):
    unique = data["distinct_inputs"]["counts"]
    out.extend(
        [
            "## 给定材料的单步判断",
            "单步判断每次只有一次模型请求，无模型工具调用。固定材料不计作自主查证。严格正确要求所有必填值正确且没有额外字段。所需字段正确允许多交字段。按抄词匹配的题，错抄后恰好得到正确类别也不能算严格正确。重复次数按实际尝试报告。",
            "### 同一输入在全部批次中只计一次",
            "按问题、工具设置与输出限额的摘要去重，仅含本机与远程配对过的批次。抄词题比较助手实际要交的词，避免把宿主在不同目录里的对象编号当作模型回答。稳定错要求该输入下本机至少三次均得到相同答复，且必填值有错。远程错表示任一标签至少一次必填值有错。同错要求错误字段和错值都相同。逐个摘要和编号见 metrics.json 的 distinct_inputs.cases。",
            table(
                [
                    "不同输入",
                    "本机稳定错",
                    "远程错过",
                    "两边均错过",
                    "至少一次同错",
                    "每次同错",
                    "至少一次整份同错",
                ],
                [
                    [
                        unique[k]
                        for k in (
                            "inputs",
                            "stable",
                            "remote_error",
                            "both",
                            "same_any",
                            "same_every",
                            "identical",
                        )
                    ]
                ],
            ),
            "### 同一输入重复三次",
            "一格是同一模型、材料、问法、顺序和格式的三次独立请求。完全相同的单行材料交换顺序后仍可能出现两次，因此格数不代表互异事实数。相同错误要求三次给出同样的错误答复。",
        ]
    )
    records = []
    for tag, q in data["probes"].items():
        for kind, g in sorted(by(q.get("repeats", []), lambda r: r["kind"]).items()):
            counts = {r["verdict"]: r["n"] for r in g}
            records.append(
                [
                    raw_link(tag),
                    KINDS[kind],
                    sum(counts.values()),
                    *[
                        counts.get(k, 0)
                        for k in ("right", "same_wrong", "other_wrong", "mixed")
                    ],
                ]
            )
    out.append(
        table(
            ["批次", "判断", "格数", "全对", "同一错误", "全错且其他情况", "有对有错"],
            records,
        )
    )
    out.extend(
        [
            "### 对照同一输入在远程标签上的表现",
            "每个远程行与本机三次一组的条件逐一核对了输入摘要。稳定错要求本机三次同一错误且所需字段有错。两边都错只说明同一材料存在必填值偏差。同值要求至少一个错误字段的值也相同。仅格式偏差不计作同一事实判断错误。具体编号在 metrics.json 的 transfer.exceptions 中。",
            table(
                [
                    "批次",
                    "判断",
                    "标签",
                    "配对条件",
                    "本机稳定错",
                    "远程字段错",
                    "两边都错",
                    "同字段同错值",
                    "远程仅格式偏差",
                    "远程中断",
                ],
                [
                    [
                        raw_link(r["series"]),
                        KINDS[r["kind"]],
                        model(r["model"]),
                        *[
                            r[k]
                            for k in (
                                "n",
                                "local_field_error",
                                "remote_field_error",
                                "both_field_error",
                                "same_value",
                                "format_only",
                                "interrupted",
                            )
                        ],
                    ]
                    for r in data["transfer"]["counts"]
                ],
            ),
            "### 相同错误字段的原始编号",
        ]
    )
    shared = [r for r in data["transfer"]["exceptions"] if r["same_value"]]
    out.append(
        table(
            [
                "判断",
                "本机批次",
                "本机 n",
                "远程批次",
                "标签",
                "远程 n",
                "相同错误字段",
            ],
            [
                [
                    KINDS[q["kind"]],
                    q["series"].replace("remote", "local", 1),
                    ", ".join(map(str, q["local_n"])),
                    q["series"],
                    model(q["model"]),
                    q["remote_n"],
                    "、".join(q["same_value"]),
                ]
                for q in shared
            ],
        )
        if shared
        else "没有相同错值。"
    )
    rows = [(tag, v) for tag, d in data["probes"].items() for v in d["groups"]]
    out.extend(
        [
            "### 有效事件的状态和引用",
            f"本组将两项分开核对。对明示规则的独立程序检查通过 {verify_timeline()}/24，程序算出的状态不放入模型输入。额外四份相同材料只观察稳定性，单列统计。",
            table(
                [
                    "批次",
                    "标签",
                    "条件",
                    "整题对",
                    "依据对",
                    "状态对",
                    "依据对但状态错",
                ],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        VARIANTS["timeline"][q["variant"]],
                        f"{q['correct']}/{q['n']}",
                        q["fields"]["proof"],
                        q["fields"]["state"],
                        q["state_wrong_with_exact_proof"],
                    ]
                    for t, q in rows
                    if q["kind"] == "timeline"
                ],
            ),
            "### 已决定要换端，能否填对参数",
            "上一轮填写的参数和未查完的结果已经给出。只改变 reverse 且保持 from 与 to 才能从另一端核对同一个问题。这种题不测模型是否自主决定换端。同时改动指交换两点且改变 reverse。",
            table(
                [
                    "批次",
                    "标签",
                    "工具说明",
                    "整题对",
                    "交换两点",
                    "改变 reverse",
                    "同时改动",
                ],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        LABELS[q["variant"]],
                        f"{q['correct']}/{q['n']}",
                        q["swapped"],
                        q["fields"]["reverse"],
                        q["double"],
                    ]
                    for t, q in rows
                    if q["kind"] == "turning"
                ],
            ),
            "### 有两条未查完的记录时",
            "对照重新填写三项参数和点名已有的查询引用。核对的任务和两条查询记录完全一致。按目标出现位置和它的临时引用分别列出，避免总分掩盖位置偏好。",
            table(
                ["批次", "标签", "参数", "目标记录", "目标引用", "整题对"],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        VARIANTS["redirect"][q["variant"]],
                        q["position"] + 1,
                        ("q17", "q71")[q["reference"]],
                        f"{q['correct']}/{q['n']}",
                    ]
                    for t, block in data["probes"].items()
                    for q in block.get("position", [])
                ],
            ),
            "### 两个对象和起查端，哪里容易填错",
            "按原端和换端配成一对，原有两点不变。相对说法要求理解原端或另一端，直接点名要求从项目或库查。对象和端分别按单题计，最后两列数的是同一份材料的两问。输出相同意味着至少一问填错。",
            table(
                [
                    "批次",
                    "标签",
                    "参数",
                    "要求",
                    "两点正确",
                    "起查端正确",
                    "换端全对",
                    "原端全对",
                    "两问输出相同",
                    "两问都对",
                ],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        VARIANTS["roles"][q["variant"]],
                        "点名" if q["named"] else "相对",
                        *[f"{q[k]}/{q['n']}" for k in ("objects", "side")],
                        *[
                            f"{q[k]}/{q['pairs']}"
                            for k in ("change", "same", "identical", "both")
                        ],
                    ]
                    for t, block in data["probes"].items()
                    for q in block.get("sides", [])
                ],
            ),
            "### 已有资料之后，下一步选什么",
            "题目固定要求从项目端开始，每端只查一次。两种选项次序合计。声明可见范围内未见后选择反查，属于多查一次，不能由此推断最终会答错。",
            table(
                [
                    "批次",
                    "标签",
                    "停止条件",
                    "已取得结果",
                    "应选",
                    "整题对",
                    "选正查",
                    "选反查",
                    "选交卷",
                    "未交",
                ],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        "有" if q["rule"] else "无",
                        {
                            "initial": "还未查",
                            "connected": "已有证明",
                            "unknown": "一端未查完",
                            "both": "两端均未查完",
                            "no_path_in_scope": "查完未见",
                        }[q["previous"]],
                        q["needed"],
                        f"{q['correct']}/{q['n']}",
                        *[
                            q["selected"].get(k, 0)
                            for k in ("正查", "反查", "交卷", "未交")
                        ],
                    ]
                    for t, block in data["probes"].items()
                    for q in block.get("decisions", [])
                ],
            ),
            "### 各批次、标签与问法",
            "三位开关依次表示附加对象清单、追加字段说明、换为中性提问。1 表示启用。JSON 指要求 JSON 对象，约束指给出 JSON Schema。模型可能不按格式作答。",
            table(
                [
                    "批次",
                    "模型",
                    "判断",
                    "材料或问法",
                    "格式",
                    "严格正确",
                    "所需字段正确",
                    "含额外字段",
                ],
                [
                    [
                        raw_link(t),
                        model(q["model"]),
                        KINDS[q["kind"]],
                        VARIANTS.get(q["kind"], {}).get(q["variant"], q["variant"]),
                        "JSON" if q["format"] == "object" else "约束",
                        f"{q['correct']}/{q['n']}",
                        q["meaning"],
                        q["extra"],
                    ]
                    for t, q in rows
                ],
            ),
        ]
    )


def kernel_tables(out, data):
    out.extend(
        [
            "## 内核与程序实验",
            "记录数含不同预算、读取方式、重排编号和同一登记的多种查法。一次记录不等于一张独立的图。映射与内存对照不重复计作模型会话。",
            table(
                ["原始批次", "用途", "记录", "复演入口"],
                [
                    [raw_link(t), KERNEL_TOPICS[t], n, f"[{KERNEL[t]}]({KERNEL[t]})"]
                    for t, n in data["kernel_counts"].items()
                ],
            ),
            "### 工具能交齐的范围",
            "每页 128 条、最多 256 页，完整工具回包最多 96 KiB。上界是固定命名及事件生成方式下的实际测量。再加一单位失败只表示这一邻接点，不能外推到其他命名或所有模型。未到失败的行只报下界。",
            table(
                ["压力", "工具", "已测成功", "相邻失败", "限制"],
                [
                    [
                        AXES[q["axis"]],
                        LABELS[q["method"]],
                        q["ok"],
                        q["fails"] or "—",
                        {"page_cap": "页数", "byte_cap": "字节", None: "未测到失败"}[
                            q["why"]
                        ],
                    ]
                    for q in data["ceilings"]
                ],
            ),
            "### 全部逐跳和只点名一条",
            "同样的有效台账和项目清单，最多 16 次操作，累计回包最多 96 KiB。每格为两套编号中的成功数。内存与映射结果一致只计一次。单项工具会附带对象，批量工具只返回关系号。481 项、3 跳另测 17 次操作，见原始记录。这里仅测能否将要求的资料交给模型。",
            table(
                ["项目", "最长跳数", "直接全部", "分批全部", "点名单查", "点名批查"],
                [
                    [
                        r["projects"],
                        r["depth"],
                        *[
                            str(r[m]["ok"]) + "/2"
                            for m in ("recent", "all", "detail", "one")
                        ],
                    ]
                    for r in data["path_budget"]
                ],
            ),
            "### 全名、别名和真重名",
            "以下列出内存图中带 65,536 个干扰对象的测量。可见扫描含分页的边界对象重复扫描。宽页是宿主取回子串候选后再筛，内核只返回完整命中。两者都要扫描可见目录。映射快照对照在原始记录中。",
        ]
    )
    name = {
        "unique": "唯一完整别名",
        "multiple": "最后有第二项",
        "hidden": "另一个不可见",
        "sparse": "少有相似名",
        "types": "别的类型同名",
        "many": "同类真重名",
        "none": "无完整命中",
    }
    out.append(
        table(
            ["情形", "筛选位置", "页宽", "完整命中", "返回对象", "页数", "可见扫描"],
            [
                [
                    name[r["case"]],
                    "宿主" if r["method"] == "wide" else "内核",
                    *[r[k] for k in ("width", "matched", "hits", "pages", "scans")],
                ]
                for r in data["lookup"]
                if not r["mapped"]
            ],
        )
    )
    out.append("### 很多项目共用一条长链")
    out.append(
        "内存图中，单独测量取回授权登记和台账之后，建短引用表时 Python 新分配的峰值字节。排除 Rust、原始台账、序列化、展开和模型。累计跳数由独立距离相加。原法在累计超过 150 万跳时未运行。未取全或未交付不计算可再展开数。可再展开按路径从长到短，计入初次回包，单次至多 32 条。"
    )
    out.append(
        table(
            [
                "项目",
                "深度",
                "页数",
                "累计跳数",
                "保留关系",
                "原法峰值",
                "共享峰值",
                "初次所需字节",
                "可再展开",
                "工具结果",
            ],
            [
                [
                    *[
                        r[k] if r[k] is not None else "—"
                        for k in (
                            "projects",
                            "depth",
                            "pages",
                            "hops",
                            "kept",
                            "explicit",
                            "tree",
                            "size",
                            "fit",
                            "status",
                        )
                    ]
                ]
                for r in data["shared"]
            ],
        )
    )
    out.append(
        "复验时用共享路径重放下列已调用短引用的会话。逐一检查工具返回、证据路径、操作数量和原始评分，不增加新模型请求。"
    )
    out.append(
        table(
            ["批次", "重放会话"],
            [[t, n] for t, n in data["shared_replay"].items() if n],
        )
    )
    out.append("### 同样的总扫描额度")
    out.append(
        "数字为查明次数 / 该组输入数。预算为 32、128、512，合并列出。任何一端查全后仍然无路，可以排除本次可见范围中的路径。两边都没有查完时必须保留未知。分额度、页数和扫描见交互报告。"
    )
    names = {
        "fork": "分支交界",
        "chain": "长链与缺口",
        "motif": "关系例外",
        "out": "项目端",
        "in": "库端",
        "both": "两端",
        "middle-in": "库侧中段",
        "middle-out": "项目侧中段",
        "middle-both": "两侧中段",
    }
    records = []
    methods = ("forward", "reverse", "switch", "interleave", "frontier")
    for (t, c), g in sorted(
        by(data["scanned"], lambda q: (q["tag"], q["case"])).items()
    ):
        record = [t, names[c]]
        for m in methods:
            selected = [q for q in g if q["method"] == m]
            record.append(
                f"{total(selected, 'solved')}/{total(selected, 'n')}"
                if selected
                else "—"
            )
        records.append(record)
    out.append(table(["批次", "情形", *[LABELS[k] for k in methods]], records))
    out.append("### 两端都查不完，再选一个对象")
    out.append(
        "每种输入分别与按已见分支选择的基线配对。多查明和丢失表示同一题从未知变成查明，或反过来。查明包括证实与排除。初测和按分叉决定使用同一批 567 份材料，只是方法不同。另有 504 份新样本。页和扫描分别为各组累计实际内核读取和有效扫描。"
    )
    pools = {"fixed": "固定预留", "original": "按分叉决定", "new": "新样本"}
    out.append(
        table(
            [
                "对照",
                "总额度",
                "策略",
                "查明",
                "多查明",
                "丢失",
                "找到",
                "排除",
                "页",
                "扫描",
            ],
            [
                [
                    pools[s],
                    cap,
                    LABELS[m],
                    f"{total(g, 'solved')}/{total(g, 'n')}",
                    *[
                        total(g, k)
                        for k in ("gain", "lost", "found", "absent", "pages", "scans")
                    ],
                ]
                for (s, cap, m), g in sorted(
                    by(
                        data["pivots"], lambda q: (q["series"], q["cap"], q["method"])
                    ).items()
                )
            ],
        )
    )

    out.extend(
        [
            "### 列出多个副本后还剩几次读取",
            "程序重现远程第 17 题在两份副本时看到的前四个答复，再改变唯一可通的副本、拥挤侧和顺序。各组同样 18 份登记，2、4、9 份副本各有一题无通路，其余 15 题各有一份副本连通。按实际列表次序查，菜单只展示前四份。按查明数计，不能证实或排除的题不计为查明。映射和内存匹配，只计一次。",
            table(
                [
                    "拥挤侧",
                    "每题可读",
                    "先两端后副本",
                    "先项目后副本再查库",
                    "先副本后两端",
                ],
                [
                    [
                        r["label"],
                        r["limit"],
                        *[
                            f"{r[m]['solved']}/{r['n']}"
                            for m in ("ends", "after_one", "first")
                        ],
                    ]
                    for r in data["copy_order"]
                ],
            ),
            "### 副本名单可以续页，或先看副本还有哪些出边",
            "两次查两端后再从副本补查。总次数包含两端。只计实际证实的通路。无通路对照应保留未知，不能从分支排除全局。原有材料含 15 份有通路和 3 份无通路登记。其余各组来自新编号。只计内存图，映射复核一致。",
            table(
                ["可通位置", "其余资料", "可读", "仅首页", "逐页逐个查", "多看一层"],
                [
                    [
                        r["scene"],
                        r["label"],
                        r["limit"],
                        *[f"{r[m]}/{r['n']}" for m in ("page", "resume", "two_hops")],
                    ]
                    for r in data["copy_pages"]["summaries"]
                    if r["noise"] == "all" or r["position"] == "last"
                ],
            ),
            "下表固定末份可通。两套编号的临界值相同。每种方法均从头实测该次数和少一次。页数只含副本枚举。扫描计总有效扫描，首两次已用 128 条。只在两法均完成后比较。",
            table(
                [
                    "副本数",
                    "干扰",
                    "逐个查所需读取",
                    "其中枚举页",
                    "累计扫描",
                    "多看一层所需读取",
                    "其中枚举页",
                    "累计扫描",
                ],
                [
                    [
                        r["copies"],
                        r["label"],
                        *[
                            r[m][k]
                            for m in ("resume", "two_hops")
                            for k in ("calls", "pages", "scans")
                        ],
                    ]
                    for r in data["copy_pages"]["limits"]
                ],
            ),
            "### 第一次两端都未查完，怎样拿到新证据",
            "在前台适配器独立运行。查名、查询与翻页共八次，首三次查名并分别核对两端，某一端已查清则提前结束。页宽只改变依赖查询的展示条数。另列首三次后尚未查明的登记，按证实与排除分开统计。最后一列指原来两端各有 18 条干扰的两份登记。这里没有新的模型成绩。",
            table(
                [
                    "查法",
                    "页宽",
                    "全部查明",
                    "两端未查完后查明",
                    "证实",
                    "排除",
                    "原两份图的判断（有路、断路）",
                ],
                [
                    [
                        r["label"],
                        r["width"] or "—",
                        f"{r['all']['solved']}/{r['all']['n']}",
                        *[
                            f"{r['blocked'][k]}/{r['blocked'][n]}"
                            for k, n in (
                                ("solved", "n"),
                                ("found", "positive"),
                                ("absent", "negative"),
                            )
                        ],
                        "、".join(q["state"] for q in r["paired_graphs"]),
                    ]
                    for r in data["front_pages"]
                ],
            ),
            "### 既属于概念，又对库有依赖",
            "每次最多扫描 32 条关系。每份登记只计内存图一次，映射快照另核对相同操作和结果。碰巧相等是名单已等于真值但证据还不能排除漏项，计入未完成。最后三列只含四种方法全部证明完整的同题，次数和扫描为这些同题的合计。",
            table(
                [
                    "登记",
                    "最多读取",
                    "查法",
                    "完整查明",
                    "碰巧相等",
                    "四法都对",
                    "读取",
                    "扫描",
                ],
                [
                    [
                        q["scenario"],
                        q["limit"],
                        q["label"],
                        f"{q['complete']}/{q['n']}",
                        q["lucky"],
                        q["paired"],
                        q["calls"] if q["paired"] else "—",
                        q["scans"] if q["paired"] else "—",
                    ]
                    for q in data["intersection"]
                ],
            ),
        ]
    )

    controls = data["intersection_controls"]
    out.extend(
        [
            "### 只改第一步或最后一条登记",
            "新编号按同图配对。先查较小的一侧与先查 4,096 项的一侧由离线程序事后标记，查图程序只知道从概念或库出发。单元格为完整查明次数。",
            table(
                ["少量项目数", "读取次数上限", "先查较少一侧", "先查较多一侧"],
                [
                    [
                        q["n"],
                        q["limit"],
                        f"{q['smaller']}/{q['pairs']}",
                        f"{q['larger']}/{q['pairs']}",
                    ]
                    for q in controls["first"]
                ],
            ),
            "两份登记只在最后一条依赖的项目身份上有区别。第一份有两项，另一份有三项。比较时只忽略随机游标的内容，保留有没有后页。下表列内存图，映射快照另验。",
            table(
                [
                    "每侧项目数",
                    "第一步",
                    "读取次数上限",
                    "已见资料相同",
                    "两项时已见",
                    "三项时已见",
                    "两题完整查明数",
                ],
                [
                    [
                        q["n"],
                        "概念" if q["start"] == "members" else "库",
                        q["limit"],
                        "是" if q["same"] else "否",
                        *q["hits"],
                        sum(q["complete"]),
                    ]
                    for q in controls["last"]
                ],
            ),
        ]
    )


def usage_tables(out, data):
    out.extend(
        [
            "## 同题都完成后再比较成本",
            "每项只保留同模型、同任务与预算下所列方法都正确且每轮都有计量的会话。不同对照的配对集合不同。项目清单和分组的底层读取列只计两份台账，图另按内核页计。其他任务底层读取为图查询，副本实际读数另列。工具调用不含交卷。时长为会话中位数，含服务等待。次数和 Token 为合计。",
            "全名对照排除了查名时耗尽八次预算的情形，因为五种查法在该题下能证明的范围不同。按组交卷与按项目逐行交卷也不合并。",
            table(
                [
                    "同题组",
                    "查法",
                    "每法题数",
                    "模型请求",
                    "工具调用",
                    "内核页",
                    "底层读取",
                    "Token",
                    "中位秒",
                ],
                [
                    [
                        q["name"],
                        LABELS[m],
                        v["paired"],
                        v["model_calls"],
                        v["tools"],
                        v["pages"] if q["tag"] in TASKS else "—",
                        v["reads"],
                        v["tokens"],
                        f"{v['median_s']:.3f}",
                    ]
                    for q in data["paired"]
                    for m, v in q["methods"].items()
                    if v
                ],
            ),
            "## 全部尝试的实际调用记录",
            "含中断和答错，仅用于核账。服务未返回计量的请求不计入已知 Token。离线逐请求核对报告的输入与输出之和是否等于总量，无法由此核实实际扣款。answer 表示产生结构化提交，还要单独看评分。总秒为各会话时长相加，并发时不同于实际等待时间。两标签同属一个远程服务，不能视作独立厂商。",
        ]
    )
    rows = []
    for key in ("tasks", "links", "front", "copies", "bundles"):
        for (t, m), g in groups(data[key]):
            rows.append(
                [
                    t,
                    LABELS[m],
                    len(g),
                    total(g, "model_calls"),
                    total(g, "tools"),
                    total(g, "usage_count"),
                    total(g, "tokens"),
                    f"{median(r['ms'] for r in g) / 1000:.3f}",
                    marks(g),
                ]
            )
    out.append(
        table(
            [
                "批次",
                "方法",
                "会话",
                "模型请求",
                "工具调用",
                "有计量请求",
                "已知 Token",
                "中位秒",
                "结束情况",
            ],
            rows,
        )
    )
    out.append("### 分批总量")
    out.append(
        table(
            [
                "批次",
                "会话",
                "模型请求",
                "有计量请求",
                "输入",
                "输出",
                "已知 Token",
                "累计秒",
                "结束情况",
            ],
            [
                [
                    raw_link(t),
                    *[
                        r[k]
                        for k in ("sessions", "calls", "known", "in", "out", "tokens")
                    ],
                    f"{r['ms'] / 1000:.2f}",
                    statuses(r["status"]),
                ]
                for t, r in data["billing"].items()
            ],
        )
    )


def markdown(data):
    out = [
        "# 前台认知工具压力实验记录",
        "本页只统计封存的主实验。后续本机对照见[两端查过之后](README.md#两端查过之后小模型自己会选哪一步)、[补充指标](next-read/metrics.json)与[字段和顺序](controls/metrics.json)。",
        "开发 Agent 在这里核对合成工作区的首次尝试和程序实测。用户授权本机发起只读实验，前台选择工具，宿主执行本地内核查询或读取临时副本，离线评分器核实结果。后台 Pi、真实设备和部署均未参与。中断即失败，没有补答。新的实验条件和旧批次分开。",
        "先看[结论和复验步骤](README.md)、[实验条件](protocol.md)与[可筛选报告](report.html)。本页由 [publish.py](publish.py) 从原始记录生成。多轮任务的逐次评分和单步问题的分组结果在 [metrics.json](metrics.json)。用 `python3 -B show.py 批次 n` 核对单次评分，附加 `--input 1` 离线核对首轮输入。批次链接是 JSONL，按 n 查找，文件行号随完成顺序变化。",
        "## 实际样本",
        "分母按用途分开。单步重复请求不等于完整委托。程序记录不含模型调用。分组题的本机数据为给定材料，远程为自行取证。各类成绩不汇总为一项平均正确率。",
    ]
    rows = []
    for title, tags in (
        ("逐项任务", TASKS),
        ("两点查证与动作协议", LINKS),
        ("按名查证", FRONT),
        ("实际读副本", COPIES),
        ("按组回答", BUNDLES),
        ("给定材料的单步判断", PROBES),
    ):
        for local in (False, True):
            g = [
                r
                for t, r in data["billing"].items()
                if t in tags and t.startswith("local") == local
            ]
            if not g:
                continue
            rows.append(
                [
                    title,
                    "本机" if local else "远程",
                    len(g),
                    *[total(g, k) for k in ("sessions", "calls", "known", "tokens")],
                ]
            )
    out.append(
        table(
            ["任务", "模型", "批次", "会话", "模型请求", "有计量请求", "已知 Token"],
            rows,
        )
    )
    for f in (task_tables, checks, probe_tables, kernel_tables, usage_tables):
        f(out, data)
    return "\n\n".join(out) + "\n"


def files(data):
    return {
        "results.md": markdown(data),
        "metrics.json": json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
        + "\n",
        "report.html": html(data),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write", action="store_true", help="update the three derived files only"
    )
    args = parser.parse_args()
    if TRIAL:
        raise SystemExit(
            "Unset CLUSTERPILOT_TRIAL to rebuild the original standalone report."
        )
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    tags = (*TASKS, *LINKS, *PROBES, *BUNDLES, *FRONT, *COPIES, *KERNEL)
    if checksum(tags) != (ROOT / "evidence.sha256").read_text():
        raise SystemExit("Evidence changed, check the archive before publishing.")
    data = report()
    for name, body in files(data).items():
        path = ROOT / name
        if args.write:
            path.write_text(body, encoding="utf8")
        elif not path.exists() or path.read_text(encoding="utf8") != body:
            raise SystemExit(f"Derived file differs: {name}")
        print("wrote" if args.write else "verified", name, len(body.encode("utf8")))
    print(
        "program records",
        sum(data["kernel_counts"].values()),
        "model sessions",
        total(data["billing"].values(), "sessions"),
    )


if __name__ == "__main__":
    main()
