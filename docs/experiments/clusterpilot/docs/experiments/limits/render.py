"""Standalone report with embedded aggregate and per-task data. No external dependencies."""

import json

from common import ROOT, compact, read
from stats import AXES, LABELS, NAMES, ORDER, by

SITUATIONS = {
    "plain": "直接与副本",
    "cycle": "环路",
    "host": "设备托管",
    "dual": "跨网与同组",
    "hidden": "不可见中段",
    "expired": "已过期",
    "reverse": "反向边",
    "gap": "断路",
    "relay": "仅中继",
    "concept": "同一概念",
    "member": "同组成员",
    "capped": "十二跳",
    "crowd_in": "库端拥挤",
    "crowd_out": "项目端拥挤",
    "crowd_both": "两端拥挤",
    "gap_in": "库端拥挤且断路",
    "gap_out": "项目端拥挤且断路",
    "long": "三十二跳",
    "border": "六十四跳",
    "same": "同名库",
    "copy_gap": "双端拥挤且断路",
    "copy_denied": "双端拥挤且关系不可见",
    "copy_hidden": "双端拥挤且中段不可见",
    "copy_expired": "双端拥挤且关系已过期",
    "copy_relay": "双端拥挤且仅中继",
    "middle": "两侧中段拥挤",
    "device": "双端拥挤且经设备",
    "ordinary": "只有服务分支",
    "distractor": "另有无关副本",
    "two": "两个副本",
    "four": "四个副本",
    "nine": "九个副本",
    "cycle_busy": "双端拥挤且有环",
    "direct": "另有直达关系",
    "different": "九个副本换序",
    "straight": "直达",
    "chain5": "经副本和设备的五跳依赖",
    "opposite": "只有反向依赖",
    "transit": "只有中继",
    "namesake": "多个库同名",
    "substring": "仅有部分命中",
    "out_yes": "项目端拥挤，存在依赖",
    "in_yes": "库端拥挤，存在依赖",
    "both_yes": "两端拥挤，存在依赖",
    "out_no": "项目端拥挤，只有反向依赖",
    "in_no": "库端拥挤，只有反向依赖",
    "both_no": "两端拥挤，只有反向依赖",
}
VARIANTS = {
    "turning": {
        m: LABELS[m]
        for m in ("bare", "brief", "fixed", "bare-state", "brief-state", "fixed-state")
    },
    "redirect": {"args": "重填三项参数", "query": "点名查询引用"},
    "roles": {
        "ends-reverse": "from、to 和 reverse",
        "roles-reverse": "项目、库和 reverse",
        "ends-start": "from、to 和 start",
        "roles-start": "项目、库和 start",
    },
    "timeline": {
        "raw": "原始记录",
        "hint": "补顺序说明",
        "recent": "筛到最新有效日",
        "both": "筛选加说明",
        "anchor": "原题稳定性",
    },
    "pick": {"code": "代号", "name": "名称", "quote": "书名号", "exact": "逐字核对"},
    "edge": {
        "base": "只给词义",
        "rule": "副本说明",
        "negate": "反问",
        "reverse_enum": "枚举倒序",
        "classes": "可达标签",
        "chain": "逐步连线规则",
    },
    "tiny": {"base": "一条边", "chain": "另给连线规则"},
    "event": {
        "state": "只问状态",
        "proof": "只问依据",
        "proof-state": "先依据",
        "state-proof": "先状态",
        "state_only": "只给状态要求",
        "number": "改为编号",
        "proof_clean": "删空示例",
        "proof_enum": "限定引用",
        "proof_both": "删除并限定",
        "recent": "预选最新有效行",
    },
    "minimal": {"raw": "原始事件", "recent": "预选最新有效行"},
    "identity": {
        "base": "基础说明",
        "exact": "逐字相同",
        "unique": "唯一命中",
        "lookup": "只抄检索词",
    },
    "term": {"base": "原句", "tool": "工具说明", "copy": "逐字复制"},
    "worlds": {"local": "局部登记", "dependencies": "依赖子图", "chain": "只给路径"},
    "clutter": {
        "clean": "保留对象",
        "first": "前置旁支",
        "last": "后置旁支",
        "side": "单列旁支",
        "marked": "标记旁支",
    },
    "endpoints": {
        "original": "路径对象",
        "reverse": "对象倒序",
        "ends": "无路也列两端",
        "extra": "多一名对象",
        "none": "去掉节点",
        "ids": "只列关系号",
    },
    "verdict": {
        "raw": "核对原始字段",
        "only": "仅路径对象",
        "separate": "端点另列",
        "ids": "只列关系号",
    },
    "omission": {
        "original": "原始嵌套",
        "word": "增加说明",
        "flat": "并列字段",
        "both": "并列加说明",
        "translated": "直接翻译",
    },
    "holdout": {"nested": "嵌套", "flat": "并列字段"},
    "progression": {
        "remove": "删起手指令",
        "order": "先列已查结果",
        "done": "强调已有记录",
        "available": "隐藏已用方向",
    },
    "signatures": {
        f"{n}-{style}": f"{n} 组 · {caption}"
        for n in (1, 2, 3, 6)
        for style, caption in (("base", "基础"), ("hint", "加说明"))
    },
    "choices": {
        "base": "基础",
        "base-reverse": "枚举倒序",
        "rule": "停止条件",
        "rule-reverse": "停止条件与倒序",
    },
}


def route_reply(reply):
    detail = reply["decision"]
    claim = "connected" if isinstance(detail, dict) else detail
    content = {
        "unknown": "未查完",
        "connected": "已证实",
        "no_path_in_scope": "可见范围内未见",
    }[claim]
    if reply.get("shown"):
        content += " · " + " → ".join(reply["shown"])
    omitted = (detail["connected"] if isinstance(detail, dict) else reply).get(
        "omitted"
    )
    if omitted:
        content += f" · 中间省略 {omitted} 跳"
    if reply.get("other_end"):
        content += " · 换端引用 " + reply["other_end"]
    return content


def trace(row):
    """Keep compact factual steps for identity and direction questions."""
    steps = []
    for turn in row["turns"]:
        if "error" in turn:
            steps.append(["请求结束", turn["error"]])
            continue
        action = turn.get("action", {})
        if "report" in action:
            out = action["report"]
            if "result" in out:
                fields = [
                    out["result"],
                    out.get("copy"),
                    out.get("branch"),
                    out.get("commit"),
                ]
            else:
                via = out.get("via") or []
                fields = [
                    out.get("state"),
                    out.get("target"),
                    via if isinstance(via, str) else " → ".join(via),
                ]
                if out.get("omitted"):
                    fields.append(f"中间省略 {out['omitted']} 跳")
                if "target" in out:
                    extra = set(out) - {"state", "target", "via", "omitted"}
                    if extra:
                        fields.append("额外字段 " + "、".join(sorted(extra)))
            steps.append(["提交", " · ".join(s for s in fields if s) or "缺少结论"])
            continue
        if not turn.get("reply"):
            steps.append(["没有执行", row["status"]])
            continue
        op, params = action["ask"][0]
        reply = turn["reply"][0]
        title = op
        if "error" in reply:
            title = op + " " + " ".join(map(str, params.values()))
            content = reply["error"]
        elif op in ("search", "resolve_name", "resume") and "objects" in reply:
            title = (
                ("查名 " + params["term"])
                if op in ("search", "resolve_name")
                else "续页 " + params["next"]
            )
            content = (
                "、".join(
                    f"{ref} {kind} {name}" for ref, kind, name in reply["objects"]
                )
                or "无候选"
            )
            if reply["truncated"]:
                content += " · 还有下一页"
        elif op in ("dependency_route", "other_end", "project_route"):
            if op in ("other_end", "project_route"):
                params = turn["reads"][0][0]
            label = {"other_end": "换端 · ", "project_route": "已选项目 · "}.get(op, "")
            title = label + ("从终点查" if params["reverse"] else "从起点查")
            if "from" in params:
                title += f"　{params['from']} → {params['to']}"
            content = route_reply(reply)
        elif op in ("dependencies", "resume"):
            title = "从项目查登记" if op == "dependencies" else "续页"
            content = f"取得 {len(reply['links'])} 条关系 · " + (
                "还有下一页" if reply["truncated"] else "已查完"
            )
        elif op == "inventory":
            title = "首次可见登记"
            content = "、".join(
                f"{kind} {ref}（{device}）" for ref, kind, device in reply["副本"]
            )
        elif op in ("by_ref", "by_role"):
            title = "按发布角色读" if op == "by_role" else "按对象读 " + params["copy"]
            content = f"回执确认 {reply['copy']} · {reply['verified']['branch']} · {reply['verified']['commit']}"
        elif op == "copies":
            title = "查项目副本"
            content = (
                "、".join(f"{edge} 到 {ref}" for edge, _, _, ref in reply["links"])
                or "未见可用副本"
            )
            if reply["truncated"]:
                content += " · 没有列完"
        else:
            content = compact(params)
        steps.append([title, content])
        if "host_followup" in turn:
            direction = (
                "从终点查" if turn["host_followup"][1]["reverse"] else "从起点查"
            )
            steps.append(["程序换端 · " + direction, route_reply(turn["reply"][1])])
    return steps


def expansion_steps(row):
    """Summarize the actual size and scope of each explicit evidence response."""
    job = row["job"]
    steps = [
        [
            "用户要求",
            "全部项目逐跳" if job["expand"] == "all" else "全部项目的状态，仅分发1逐跳",
        ]
    ]
    for turn in row["turns"]:
        for (op, params), reply in zip(
            turn.get("action", {}).get("ask", []), turn.get("reply", [])
        ):
            size = len(compact(reply).encode())
            if op in ("short", "recent"):
                title = "短引用与有效行" if op == "short" else "全部路径与有效行"
                caption = f"{len(reply['rows'])} 项"
            elif op == "inspect_many":
                title = "批量展开关系号"
                caption = f"{len(reply['paths'])} 项 · {sum(len(r[-1]) for r in reply['paths'])} 跳"
            else:
                assert op == "inspect"
                title = "单查 " + params["path"]
                caption = f"{len(reply['links'])} 跳 · {len(reply['nodes'])} 个沿途对象"
            steps.append([title, f"{caption} · {size:,} 字节"])
    return steps


def followup(details):
    """Keep local checks separate from all paired remote and kernel scores."""
    import control_check
    import next_check

    for folder, manifest in (
        ("next-read", next_check.checksums()),
        ("controls", control_check.checksums()),
    ):
        assert (ROOT / folder / "evidence.sha256").read_text() == manifest
    local = json.loads((ROOT / "next-read/metrics.json").read_text())
    controls = json.loads((ROOT / "controls/metrics.json").read_text())
    examples = []
    for key, ids in (("multi", (17, 65, 110)), ("statuses", (120, 50, 215, 125))):
        rows = {r["n"]: r for r in read(ROOT / "next-read" / (key + ".jsonl"))}
        for n in ids:
            tag = "next-" + key
            raw = rows[n]
            q = local[key][n]
            ts = raw["turns"]
            assert q["n"] == n and ts[0]["input"] == q["first"]
            assert sum(t["usage"]["total_tokens"] for t in ts) == q["tokens"]
            steps = []
            if key == "multi":
                for i, (name, _, reply, _) in enumerate(raw["log"]):
                    prefix = "宿主" if i < 3 else ts[i - 3]["action"]["选择"]
                    if i == 0:
                        info = "唯一命中 " + reply["objects"][0][2]
                    elif "decision" in reply:
                        info = route_reply(reply)
                    else:
                        info = f"取得 {len(reply['links'])} 条关系 · " + (
                            "有后续页" if reply["truncated"] else "本次已查完"
                        )
                    steps.append([prefix + " · " + name, info])
                last = ts[-1]
                assert last["decoded"] == q["actions"][-1]
                steps.append(["已见材料可证", q["proof"]])
                steps.append(
                    [
                        last["action"]["选择"] + " · " + last["decoded"],
                        "已无读取次数，没有交卷"
                        if raw["status"] == "limit"
                        else "提交" + q["answer"],
                    ]
                )
                title = "字母菜单" + (
                    " · 不可重复" if q["method"] == "new" else " · 允许重查"
                )
            else:
                label = {
                    "brief": "依赖 / 未见 / 未查完",
                    "distinct": "确认依赖 / 范围内已排除 / 证据不足",
                    "copy": "原样提交 decision",
                }[q["format"]]
                title = label + (" · 附字段和说明" if q["truncated"] else "")
                assert q["selected"] == ts[0]["action"]["结论"]
                steps = [
                    [
                        "供模型使用的判断",
                        raw["result"]["decision"]
                        + " · "
                        + str(raw["result"]["reads"])
                        + " 次读取",
                    ],
                    ["答卷用词", title],
                    ["实际提交", q["selected"]],
                ]
            steps.append(["离线核对图内事实", q["truth"] + " · 未向模型提供验收答案"])
            details[f"{tag}.{n}"] = steps
            examples.append(
                {
                    "tag": tag,
                    "n": n,
                    "method": "followup",
                    "model": q["model"],
                    "tokens": q["tokens"],
                    "usage_count": len(ts),
                    "model_calls": len(ts),
                    "success": q["success"],
                    "status": raw["status"],
                    "expected": q["expected"],
                    "scenario": title,
                    "observed": q["selected"]
                    if key == "statuses"
                    else (q["answer"] or "未交卷"),
                }
            )
    return {
        "multi": [r for r in local["multistage"] if r["initial"] == "未查完"],
        "proof": {
            "n": sum(r["new_proof"] for r in local["multi"]),
            "delivered": sum(r["new_proof"] and r["success"] for r in local["multi"]),
        },
        "statuses": local["status_groups"],
        "fields": controls["status_groups"],
        "order": controls["menu_groups"],
        "paired": controls["paired_actions"],
        "examples": examples,
    }


def payload(stats):
    paging = []
    sample = [
        q
        for q in read(ROOT / "evidence/sweep.jsonl")
        if q.get("axis") == "only" and not q["mapped"]
    ]
    for w in (8, 32, 128, "grow", 512):
        rows = [q for q in sample if q["width"] == w]
        first = max(q["links"] for q in rows if q["fits"])
        after = next(q["pages"] for q in rows if q["links"] == first + 1)
        assert after == 15
        paging.append([w if w != "grow" else "从 8 逐页翻倍", first, after])
    scans = [
        r
        for r in read(ROOT / "evidence/routes.jsonl")
        if r["series"] == "scan"
        and not r["mapped"]
        and r["limit"] == 100000
        and r["width"] == 512
    ]
    routes = []
    for n, group in sorted(by(scans, lambda r: r["scans_needed"]).items()):
        pair = sorted(group, key=lambda r: r["reverse"])
        routes.append(
            [
                n,
                *[q["scans"] for q in pair],
                *["未查完" if q["decision"] == "unknown" else "找到" for q in pair],
            ]
        )
    probes = []
    for tag, values in stats["probes"].items():
        kind = tag.split("-", 1)[1] if "-" in tag else "local"
        for item in values["groups"]:
            probes.append({**item, "tag": tag, "series": kind})
    details = {}
    shared = [r for r in stats["transfer"]["exceptions"] if r["both_field_error"]]
    matches = []
    shared_series = {r["series"] for r in shared}
    billed = {
        (tag, r["n"]): r["turns"][0]["usage"]["total_tokens"]
        for tag in shared_series
        for r in read(ROOT / "evidence" / (tag + ".jsonl"))
        if "usage" in r["turns"][0]
    }
    for q in shared:
        t, n = q["series"], q["remote_n"]
        prior = t.replace("remote", "local", 1)
        numbers = "、".join(str(i) for i in q["local_n"])
        details[f"{t}.{n}"] = [
            [f"本机三次 · {prior} · {numbers}", compact(q["local_output"])],
            ["本次远程答复", compact(q["remote_output"])],
            ["离线核对的正确结果", compact(q["expected"])],
            ["两边同字段且同错值", "、".join(q["same_value"]) or "无，错误值不同"],
        ]
        matches.append(
            {
                "tag": t,
                "n": n,
                "model": q["model"],
                "method": "probe",
                "success": False,
                "model_calls": 1,
                "usage_count": 1,
                "tokens": billed[t, n],
            }
        )
    for tag in (
        "remote-front",
        "remote-direction",
        "remote-fresh",
        "remote-replicas",
        "remote-purpose",
        "remote-pivots",
        "remote-link",
        "remote-switching",
        "local-switching",
        "local-branching",
        "local-staged",
        "local-formats",
        "local-link",
    ):
        if tag in stats["billing"]:
            for row in read(ROOT / "evidence" / (tag + ".jsonl")):
                details[f"{tag}.{row['n']}"] = trace(row)
    if "explicit" in stats["billing"]:
        for row in read(ROOT / "evidence/explicit.jsonl"):
            details[f"explicit.{row['n']}"] = expansion_steps(row)
    unique = stats["distinct_inputs"]
    examples = []
    for kind, group in by(unique["cases"], lambda r: r["kind"]).items():
        sample = next(q for q in shared if q["kind"] == kind)
        examples.append(
            {
                "kind": kind,
                "n": len(group),
                "once": sum(bool(q["same_any"]) for q in group),
                "every": sum(bool(q["same_every"]) for q in group),
                "tag": sample["series"],
                "sample": sample["remote_n"],
            }
        )
    return {
        "details": details,
        "followup": followup(details),
        "distinct": unique["counts"],
        "distinct_examples": examples,
        **{
            key: [{k: r[k] for k in columns.split() if k in r} for r in stats[key]]
            for key, columns in {
                "tasks": "n tag panel axis size seed method model repeat expand batch limit cap read_timeout success eligible tokens tools pages model_calls ms status coverage report possible graph tables legal missing false_positive duplicates bad_path bad_state bad_proof actions expected bytes scans usage_count",
                "links": "n tag case seed repeat model method status answer expected success resolved uncertain wrong_absence reads tools ms continued used_copies followed branch_proof available actions scans tokens model_calls usage_count",
                "bundles": "n tag model axis size seed change method projects groups bytes output_bytes coverage complete success status bad_groups bad_state pages ms actions tokens model_calls usage_count",
                "front": "n tag model method case seed repeat success clear identity status actual expected other_query first_unknown next_reversed swapped switched_both wrong_absence wrong_presence repeated_unknown after_both continued pinned format_only reads tools ms tokens model_calls usage_count",
                "copies": "n tag model method case seed repeat success status verified expected_stop stop supported old_choice reads tools ms intent selected matched strict tokens model_calls usage_count",
            }.items()
        },
        "scanned": stats["scanned"],
        "latency": stats["latency"],
        "written": stats["written_size"],
        "pivots": stats["pivots"],
        "copy_order": stats["copy_order"],
        "copy_limits": stats["copy_pages"]["limits"],
        "front_pages": stats["front_pages"],
        "intersection": stats["intersection"],
        "shared": stats["shared"],
        "path_budget": stats["path_budget"],
        "lookup": [q for q in stats["lookup"] if not q["mapped"]],
        "transfer": stats["transfer"]["counts"],
        "shared_errors": shared,
        "matches": matches,
        "labels": LABELS,
        "axes": AXES,
        "names": NAMES,
        "order": ORDER,
        "situations": SITUATIONS,
        "variants": VARIANTS,
        "probes": probes,
        "sides": [
            q for group in stats["probes"].values() for q in group.get("sides", [])
        ],
        "decisions": [
            q for group in stats["probes"].values() for q in group.get("decisions", [])
        ],
        "ceilings": stats["ceilings"],
        "routes": routes,
        "paging": paging,
    }


def html(stats):
    template = (ROOT / "view.template").read_text()
    assert template.count("@@DATA@@") == 1
    return template.replace("@@DATA@@", compact(payload(stats)).replace("<", "\\u003c"))
