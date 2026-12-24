"""Build a self-contained offline report from the two independent score sources."""

from __future__ import annotations
from pathlib import Path
import argparse
import json
from scoreboard import (
    HERE,
    OLD,
    TARGET,
    verify,
    check,
    metrics,
    totals,
    p,
    seal,
    archive,
    counts,
)

TITLES = {
    "catalog": "只记结构与样本",
    "lexical": "结构与关键词范例",
    "semantic": "结构与语义范例",
    "brief": "补回数据集说明",
    "scope": "明确数据范围",
    "scoped": "范围与语义范例",
    "scopecheck": "范围与语义范例 · 复验",
    "guide": "按样本推断字段",
    "measured": "核实字段用法",
    "reference": "核实字段与语义范例",
    "checked": "提交前检查 · Flash",
    "fast": "先聚合再关联 · Flash",
    "pro": "先聚合再关联 · Pro",
    "cold": "每题重新核查",
    "facts": "只带核实过的事实",
    "history": "带本阶段全部成功范例",
    "notes": "字段用法 · Flash 1214",
    "flash1017": "字段用法 · Flash 1017",
    "flash0731": "字段用法 · Flash 0731",
    "pro0813": "字段用法 · Pro 0813",
    "lean": "精简说明与范例",
    "plain": "精简说明无范例",
    "rediscover": "字段用法 · 每题重查",
    "evidence": "字段用法 · 只留事实",
    "examples": "字段用法 · 全部成功范例",
    "anchored": "核实类别分布 · Flash 1214",
    "consistent": "核实范围并区分行属性",
    "challenge": "追加复验",
    "alternate": "换模型复验",
    "confirmed": "预选方案复验",
    "fresh": "所选方案逐题重查",
}
OLD_NAMES = {
    "graph": "双网关键词",
    "review": "双网与失败提示",
    "reset": "每题重新探索",
    "history": "全部成功范例",
    "mem0": "Mem0 本机向量",
}
PUBLIC = {
    "claude-code-sonnet-4.6": "Claude Code · Sonnet 4.6",
    "mem0-gpt-5.4": "Mem0 · GPT-5.4",
    "icl-claude-opus-4.7": "ICL · Opus 4.7",
    "icl-claude-sonnet-4.6": "ICL · Sonnet 4.6",
    "icl-gemini-3-flash": "ICL · Gemini 3 Flash",
    "icl-gemini-3.1-pro-preview": "ICL · Gemini 3.1 Pro",
    "icl-gpt-5.4": "ICL · GPT-5.4",
    "icl-notepad-claude-sonnet-4-6": "笔记 · Sonnet 4.6",
    "icl-notepad-gemini-3.1-pro-preview": "笔记 · Gemini 3.1 Pro",
    "icl-notepad-gpt-5.4": "笔记 · GPT-5.4",
    "ace-gpt-5.4": "ACE · GPT-5.4",
}


def point(row):
    return [
        int(row["correct"]),
        len(row["queries"]),
        len(row["hits"]),
        len(row["turns"]),
        sum(q["error"] for q in row["queries"]),
        row.get("stop") or ("model" if row["submitted"] == p.fingerprint("") else ""),
    ]


def detail(summary, positions, title, source, kind):
    return dict(
        name=title,
        source=source,
        kind=kind,
        points=positions,
        runs=[r["score"] for r in summary["runs"]],
        **{
            k: summary[k]
            for k in (
                "mean",
                "sem",
                "trace",
                "correct",
                "queries",
                "successful_queries",
                "before",
                "after",
            )
        },
        tokens=summary.get("total_tokens"),
        calls=summary.get("model_calls"),
        missing=summary.get("missing_usage"),
        empty=summary.get("empty"),
    )


def report(preview=False):
    data = p.read(TARGET)
    top = verify(data)
    local = {}
    selected = (
        p.read(HERE / "selection.json")["winner"]
        if (HERE / "selection.json").exists()
        else None
    )
    folders = sorted(folder for folder in HERE.glob("round*") if folder.is_dir())
    for folder in folders:
        result = archive(folder)
        for key, summary in result["arms"].items():
            title = TITLES[key]
            if key == "confirmed":
                title += " · " + TITLES[selected]
            if key in {"challenge", "alternate"}:
                title += " · " + TITLES[p.read(HERE / (key + ".json"))["winner"]]
            rows = [
                r
                for i in range(5)
                for r in p.read(folder / f"{key}-{i}.json.gz")["rows"]
            ]
            local[key] = detail(
                summary,
                [point(x) for x in rows],
                title,
                folder.name + "/results.json",
                "local",
            )
    public = {
        s["name"]: detail(
            s,
            [v for r in s["runs"] for v in r["positions"]],
            PUBLIC[s["name"]],
            "leaders.json",
            "public",
        )
        for s in data["systems"]
        if s["n"] == 5
    }
    old = OLD / "official02"
    check((old / "evidence.sha256").read_text() == seal(old), "previous experiment")
    orders = []
    for arm, name in OLD_NAMES.items():
        runs = [p.read(old / f"{arm}-{i}.json.gz")["rows"] for i in range(5)]
        stats = [metrics(counts(rows)) for rows in runs]
        flat = [r for rows in runs for r in rows]
        turns = [t for r in flat for t in r["turns"]]
        summary = dict(
            **totals(stats),
            runs=stats,
            total_tokens=sum(t.get("tokens") or 0 for t in turns),
            model_calls=len(turns),
            missing_usage=sum(t.get("tokens") is None for t in turns),
        )
        local["previous-" + arm] = detail(
            summary,
            [point(x) for x in flat],
            name,
            "../official/official02/results.json",
            "previous",
        )
        orders = [v["qid"] for v in flat]
    cross = HERE / "shifted/results.json"
    if not preview:
        check(
            "confirmed" in local and cross.exists(),
            "confirmation and generated tests required",
        )
    default = (
        "challenge"
        if "challenge" in local
        else ("confirmed" if "confirmed" in local else "scoped")
    )
    stress = HERE / "counter/results.json"
    followup = HERE / "retest/results.json"
    return dict(
        arms={**local, **public},
        orders=orders,
        leader=top["name"],
        winner=selected,
        main=default,
        updated=data["updated"],
        transfer=p.read(cross) if cross.exists() else None,
        pressure=p.read(stress) if stress.exists() else None,
        followup=p.read(followup) if followup.exists() else None,
    )


def render(preview=False):
    summary = report(preview)
    raw = json.dumps(
        summary, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    html = (HERE / "view.template").read_text()
    check(html.count("@@DATA@@") == 1, "template placeholder")
    out = html.replace("@@DATA@@", raw)
    check(not p.PRIVATE.search(raw), "unredacted data")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--preview", type=Path)
    opt = ap.parse_args()
    html = render(opt.preview is not None)
    if opt.preview:
        opt.preview.write_text(html)
    else:
        dst = HERE / "comparison.html"
        if opt.save:
            dst.write_text(html)
        check(dst.read_text() == html, "offline view changed")
    print("verified", len(html.encode()), "bytes")
