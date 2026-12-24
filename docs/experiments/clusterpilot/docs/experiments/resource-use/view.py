"""Compact, inert data for the offline report. Raw model text never becomes markup."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TITLES = {
    "gpt-6.2-sol": "Sol",
    "gpt-6.2-astra": "Astra",
    "gpt-6.1-terra": "Terra · 接口失败",
    "qwen2.5-1.5b-local": "Qwen 1.5B",
}
NAMES = {
    "hidden": "收起分类",
    "current": "正确分类",
    "moved": "过时分类",
    "unrelated": "无关分类",
    "indexed": "按用途查",
    "offline": "登记离线",
    "revoked": "目标撤权",
    "conflict": "用途冲突",
    "paged": "逐跳补查",
    "native": "游标 · 2 条",
    "wide": "游标 · 8 条",
    "eight": "游标 · 8 条",
    "bulk": "给出所有关系",
    "focused": "保留项目路径",
}
CASES = {
    "standard": "明确措辞",
    "spoken": "口语措辞",
    "different": "追加问法",
    "missing": "没说用途",
    "ambiguous": "目标不明",
    "preview": "只查预览",
    "cancelled": "取消请求",
    "defer": "超出范围",
}
SITES = {
    17: "青柚 · 春展",
    83: "白榆 · 订货会",
    212: "帆影 · 公益日",
    317: "岚山 · 周年庆",
}


def trail(m, r):
    steps = []
    if m["group"] == "entry":
        a = r["turns"][0].get("action", {}) if r["turns"] else {}
        if m["case"] == "gate":
            steps.append(
                [
                    "先判意图",
                    {True: "继续选择", False: "不执行"}.get(a.get("run"), "格式不合规"),
                ]
            )
            a = r["turns"][1].get("action", {}) if len(r["turns"]) > 1 else {}
        if a:
            msg = "不执行" if a.get("skip") else str(a.get("name", a))
            steps.append(["助手选择", msg])
        if r.get("plan"):
            plan = r["plan"]
            steps.append(["定位", a["name"]])
            for i, size in enumerate(plan["page_sizes"]):
                steps.append(["程序续查" if i else "反查依赖", f"{size} 条关系"])
            names = [p["project"] for p in plan["result"]["answer"]]
            steps.append(["程序交付", "、".join(names) or "可见范围内未查到项目路径"])
    elif m["group"] == "pages":
        seen = {}
        for t in r["turns"]:
            a = t.get("action", {})
            v = t.get("reply", {})
            seen.update({ref: name for ref, kind, name in v.get("objects", [])})
            if "answer" in a:
                names = [p["project"] for p in a["answer"] if "project" in p]
                info = "、".join(names) or "未列出项目"
                for key, label in [
                    ("missing", "漏报"),
                    ("extra", "误报"),
                    ("wrong", "路径有误"),
                ]:
                    if m[key]:
                        info += "。" + label + " " + "、".join(m[key])
                if m["shape"] == "empty" and not m["correct"]:
                    info += "。该资源的可见范围尚未查完"
                steps.append(["助手提交", info])
            elif a:
                verb = {
                    "find": "定位",
                    "walk": "展开邻居",
                    "dependencies": "追溯依赖",
                    "more": "继续读取",
                    "relation": "检查关系",
                }.get(next(iter(a)), "查图")
                label = (
                    f"{a['find']} · {len(v.get('objects', []))} 个对象"
                    if "find" in a
                    else f"{len(v.get('links', []))} 条关系"
                )
                source = seen.get(a.get("walk", a.get("dependencies")))
                if source:
                    label = source + " · " + label
                if v.get("truncated"):
                    label += " · 可续查" if v.get("next") else " · 截断"
                if v.get("scope"):
                    label += f" · 略去 {v['scope']['省略非项目路径关系']} 条"
                steps.append([verb, v.get("error", label)])
    else:
        plan = r.get("plan", r)
        names = {ref: name for ref, name in r.get("entry", {}).get("站点", [])}
        roles = {}
        if m["group"] != "copies" and r["turns"]:
            answer = r["turns"][0].get("action", {})
            steps.append(
                [
                    "选择用途" if m["group"] == "menu" else "提取参数",
                    "不执行"
                    if answer.get("skip")
                    else " · ".join(str(x) for x in answer.values()),
                ]
            )
        for t in plan.get("trace", plan.get("turns", [])):
            a = t.get("action", {})
            v = t.get("reply", {})
            if not v and any(k in a for k in ("members", "by_use", "inspect", "read")):
                steps.append(["未执行", "工具次数已达上限"])
                continue
            if "members" in a:
                hint = r["entry"]["可选分类"][1]
                steps.append(
                    [
                        "展开分类",
                        hint
                        + " → "
                        + "、".join(names[n] for n in v.get("归类成员", [])),
                    ]
                )
            if "inspect" in a or "by_use" in a:
                label = names.get(v.get("项目"), a.get("by_use", ""))
                detail = (
                    label + " · " + v["当前用途"]
                    if "当前用途" in v
                    else v.get("error", "未执行")
                )
                steps.append(["核对登记" if "inspect" in a else "按用途查", detail])
                for ref, role, host in v.get("副本", []):
                    roles[ref] = role + "副本 · " + host
            if "read" in a:
                reason = {
                    "outside_request": "范围不符，已拒绝",
                    "denied": "目标端拒绝",
                }.get(v.get("error"))
                steps.append(["读取版本", reason or roles.get(a["read"], "")])
            if "verified" in v:
                steps.append(
                    [
                        "程序交付",
                        v["verified"]["branch"] + " · " + v["verified"]["commit"][:10],
                    ]
                )
            if "answer" in a:
                steps.append(
                    ["助手回答", "与回执一致" if m["correct"] else "未取得匹配回执"]
                )
            if "blocked" in a:
                steps.append(
                    [
                        "说明原因",
                        {
                            "denied": "目标端拒绝",
                            "offline": "登记离线",
                            "conflict": "用途冲突",
                        }.get(a["blocked"], a["blocked"]),
                    ]
                )
    if r["status"] not in ("answer", "skip", "returned", "complete"):
        steps.append(
            [
                "未完成",
                {
                    "limit": "工具额度已用完",
                    "timeout": "接口超时",
                    "format": "返回格式不合规",
                    "outside_scope": "参数不符合请求范围",
                }.get(r["status"], r["status"]),
            ]
        )
    return steps


def item(m):
    r = json.loads((ROOT / m["file"]).read_text())
    model = TITLES[m["model"]]
    case = m["case"]
    seed = m["seed"]
    group = m["group"]
    if group == "pages":
        busy = m["shape"] in ("empty", "busy")
        if busy:
            model += " · 多分支"
        if m["batch"] == "page-json":
            model += " · JSON 模式"
        label = {
            "small": "两跳",
            "deep": "五跳",
            "busy": "67 条关系",
            "empty": "仅有服务",
        }[m["shape"]]
        task = f"{label} · {seed}"
        mode = NAMES[case] + (" · 补跑" if m["batch"].endswith("retry") else "")
        title = "准备迁移归档库，哪些项目要一起核对？请给出依据和还没查清的地方。只查，不改。"
    elif group == "entry":
        task = f"问法 {seed:02} · {('应查' if m['clear'] else '应跳过')}"
        mode = {"extract": "只提取库名", "names": "给可见库名", "gate": "先判断再选"}[
            case
        ]
        title = r["question"]
    elif group == "copies":
        if m["batch"] == "copy-guided":
            model += " · 限制动作"
        task = SITES[seed] + (" · 异常" if m["blocked"] else "")
        mode = NAMES[case]
        title = (
            "只读核对"
            + SITES[seed].replace(" · ", "的「")
            + "」站点当前发布副本。只给分支名和完整提交号；核实不了就说原因。"
        )
    else:
        task = CASES[case] + " · " + str(seed)
        mode = "用途菜单" if group == "menu" else "提取三个参数"
        group = "intent"
        title = r["question"]
    final = r["turns"][-1].get("action", {}) if m["status"] == "answer" else {}
    comments = [final[k] for k in ("note", "unknown") if k in final]
    return [
        group,
        model,
        task,
        mode,
        title,
        m["correct"],
        m["tools"],
        m["tokens"] if m["calls"] else None,
        m["ms"],
        m["file"],
        trail(m, r),
        comments,
    ]


def javascript(rows, follow):
    items = [item(m) for m in rows]
    replay = {p["source"]: p for p in follow}
    for record in items:
        if record[0] == "pages":
            pair = replay.pop(record[9])
            record.append(
                [
                    [
                        s["status"],
                        s.get("tools"),
                        s.get("page_sizes"),
                        len(s.get("paths", [])),
                    ]
                    for s in (pair["fixed"], pair["grow"])
                ]
            )
    assert not replay
    assert (
        len({tuple(i[:4]) for i in items}) == len({i[9] for i in items}) == len(items)
    )
    assert all(i[10] and (ROOT / i[9]).is_file() for i in items)
    records = [
        json.dumps(i, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        for i in items
    ]
    client = json.loads((ROOT / "local/client.json").read_text())
    rendered = {
        r["source"]: [r["cut"], r["display"]["request"], r["display"]["state"]]
        for r in client["records"]
    }
    assert len(rendered) == 15 and rendered.keys() <= {i[9] for i in items}
    return (
        "const trials = [\n"
        + ",\n".join(records)
        + "\n];\nconst rendered = "
        + json.dumps(rendered, ensure_ascii=False, indent=2)
        + ";\n"
    )
