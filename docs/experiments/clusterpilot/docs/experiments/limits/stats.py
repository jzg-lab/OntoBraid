"""Offline aggregates. Never use a failed/short answer to claim token savings."""

from collections import Counter, defaultdict
from statistics import median

import choices
import design
import identity
from audit import (
    BUNDLES,
    COPIES,
    EVIDENCE,
    FRONT,
    KERNEL,
    LINKS,
    PROBES,
    TASKS,
    check_bundles,
    check_copies,
    check_front,
    check_links,
    raw,
    tasks,
)
from common import LOCAL, REMOTE, read
from diagnose import check, repeated
from fixtures import generate, shape
from oracle import reachable

LABELS = {
    "step": "逐点展开",
    "page": "固定 8 条",
    "grow": "逐页翻倍",
    "split": "分查三份",
    "bulk": "原图整包",
    "paths": "路径加分表",
    "group": "按项目列路径",
    "recent": "全路径与有效行",
    "index": "只换引用",
    "short": "短引用逐项提交",
    "choice": "自选工具",
    "plus": "短引用加整图",
    "many": "短引用加批量展开",
    "lists": "按状态分组",
    "pages": "逐页从项目查",
    "route": "两点核对",
    "nearby": "可查副本",
    "explained": "可查副本加说明",
    "neighbors": "预留一半给近邻",
    "copies": "预留一半给副本",
    "early": "两端分叉就查副本",
    "late": "五页后按分叉查副本",
    "choose": "自主选择",
    "bound": "固定两端",
    "staged": "分步转述",
    "flat": "分步并列字段",
    "double": "输出上限加倍",
    "space": "空格分隔关系号",
    "auto": "可选函数",
    "hint": "提示上次方向",
    "switch": "程序换端",
    "free": "自选 JSON 操作",
    "free-order": "交换格式顺序",
    "free-hint": "提示可以交卷",
    "free-both": "换序并提示",
    "given": "给定分组",
    "bundles": "自主查组",
    "keys": "组号作键",
    "keys-note": "组号作键加注释",
    "hintless": "删空提示",
    "forward": "项目端正查",
    "reverse": "库端反查",
    "interleave": "两端逐页交替",
    "frontier": "按分支选择",
    "bare": "字段说明",
    "semantic": "加语义说明",
    "brief": "只换起查端",
    "fixed": "明示保留两点",
    "bare-state": "只解释查询结论",
    "brief-state": "换端及查询结论",
    "fixed-state": "保留两点及查询结论",
    "pinned": "可用原查询引用",
    "previous": "原两点说明",
    "clarified": "明示换端和结束条件",
    "focus": "宿主绑定已选项目",
    "probe": "单步判断",
    "exact": "自动核对完整名称",
    "wide": "宿主加宽到 128 条",
    "resolve": "内核按类型与全名查",
    "by_ref": "指定副本",
    "by_role": "指定发布角色",
}
AXES = {
    "depth": "路径深度",
    "width": "干扰服务",
    "only": "只有服务",
    "mesh": "密集服务",
    "motif": "结构例外",
    "noise": "干扰事件",
    "mix": "综合压力",
    "projects": "相关项目",
}
NAMES = {
    "diamond": "双路径",
    "parallel": "平行边",
    "cycle": "环",
    "wrong": "反向与中继",
    "scope": "受限与过期",
    "twins": "同名",
    "nested": "项目与设备",
    "mix": "多种例外",
}
ORDER = (
    "bulk",
    "split",
    "paths",
    "group",
    "recent",
    "index",
    "short",
    "plus",
    "many",
    "lists",
    "choice",
    "step",
    "page",
    "grow",
    "pages",
    "route",
    "nearby",
    "explained",
    "choose",
    "bound",
    "staged",
    "flat",
    "switch",
    "hint",
    "free",
    "free-order",
    "free-hint",
    "free-both",
    "double",
    "auto",
    "space",
    "bundles",
    "given",
    "hintless",
    "keys",
    "keys-note",
    "bare",
    "semantic",
    "brief",
    "fixed",
    "bare-state",
    "brief-state",
    "fixed-state",
    "pinned",
    "previous",
    "clarified",
    "focus",
    "exact",
    "wide",
    "resolve",
    "by_ref",
    "by_role",
    "forward",
    "reverse",
    "interleave",
    "frontier",
    "neighbors",
    "copies",
    "early",
    "late",
)


def minimum(job):
    """Lower bound in query calls when the assignment demands full coverage."""
    g, r, _ = generate(shape(job["axis"], job["size"], job["seed"]))
    nodes, edges, _ = reachable(g, r)
    count = sum(kind["entity"] == "project" for _, kind, _ in nodes.values())
    ledgers = 2 if count else 0
    m = job["method"]
    if m == "step":
        incoming = Counter(t for _, _, _, t in edges.values())
        # One-hop reads include the relay in the motif, which fits on its first page.
        return sum(max(1, (incoming[k] + 127) // 128) for k in nodes) + ledgers
    if m in ("page", "grow"):
        remain = len(edges)
        pages = 0
        w = 8
        while pages == 0 or remain > 0:
            remain -= w
            pages += 1
            w = min(512, w * 2) if m == "grow" else w
        return pages + ledgers
    if m == "split":
        return 1 + ledgers
    if job.get("expand") == "all" and m == "many":
        return 1 + (count + 31) // 32
    if job.get("expand") and m == "plus":
        return 2
    if job.get("expand") and m == "short":
        return 1 + (count if job["expand"] == "all" else 1)
    return 1


def by(data, key):
    groups = defaultdict(list)
    for r in data:
        groups[key(r)].append(r)
    return groups


def bill(tag):
    data = raw(tag)
    turns = [t for r in data for t in r["turns"]]
    usage = [t["usage"] for t in turns if "usage" in t]
    return {
        "sessions": len(data),
        "calls": len(turns),
        "known": len(usage),
        "tokens": sum(u["total_tokens"] for u in usage),
        "in": sum(u["prompt_tokens"] for u in usage),
        "out": sum(u["completion_tokens"] for u in usage),
        "ms": sum(r.get("ms", r["turns"][0]["ms"]) for r in data),
        "status": dict(Counter(q["status"] for q in data)),
    }


def task_score(tag, partial=False):
    rows = tasks(tag, partial=partial)
    panels = design.jobs(tag, with_panel=True)
    for q in rows:
        assert all(q.get(k) == v for k, v in panels[q["n"]].items() if k != "panel")
        q["panel"] = panels[q["n"]]["panel"]
        q["tag"] = tag
        q["minimum"] = minimum(q)
        q["possible"] = q["minimum"] <= q["cap"]
        q["eligible"] = q["success"] and q["usage_count"] == q["model_calls"]
        if not q["possible"]:
            assert not q["success"]
    return rows


def joined(
    data,
    methods,
    conditions=(
        "tag",
        "panel",
        "axis",
        "size",
        "seed",
        "model",
        "repeat",
        "expand",
        "batch",
        "limit",
        "cap",
        "read_timeout",
    ),
):
    result = {m: [] for m in methods}
    same = by(
        [r for r in data if r["method"] in methods],
        lambda r: tuple(r.get(k) for k in conditions),
    )
    for group in same.values():
        block = {r["method"]: r for r in group}
        assert len(group) == len(block)
        if len(block) == len(methods) and all(
            r["success"] and r["usage_count"] == r["model_calls"] for r in group
        ):
            for m, items in result.items():
                items.append(block[m])
    return result


def costs(rows):
    if not rows:
        return {}
    assert all(q["success"] and q["usage_count"] == q["model_calls"] for q in rows)
    fields = ("tools", "model_calls", "reads", "tokens")
    return {
        "paired": len(rows),
        **{k: sum(r[k] for r in rows) for k in fields},
        "pages": sum(r.get("pages", 0) for r in rows),
        "median_s": round(median(r["ms"] for r in rows) / 1000, 3),
    }


def latency_pairs(tasks):
    """Check actual model inputs all the way to the last request on paired attempts."""
    issued = {q["n"]: q for q in tasks if q["tag"] == "latency"}
    if not issued:
        return []
    turns = {q["n"]: q["turns"] for q in raw("latency")}
    result = []
    for (model, size, method), g in sorted(
        by(issued.values(), lambda q: (q["model"], q["size"], q["method"])).items()
    ):
        if len(g) == 1:
            continue
        low, high = sorted(g, key=lambda q: q["read_timeout"])
        assert (low["read_timeout"], high["read_timeout"]) == (65, 180)
        a, b = low["n"], high["n"]
        hashes = {n: [t["input"] for t in turns[n]] for n in (a, b)}
        assert hashes[a][0] == hashes[b][0]
        result.append(
            {
                "model": model,
                "size": size,
                "method": method,
                "same_inputs": hashes[a] == hashes[b],
                "last_after_tool": all(
                    len(turns[n]) > 1 and "reply" in turns[n][-2] for n in (a, b)
                ),
                "runs": [
                    {
                        "n": r["n"],
                        "seconds": r["read_timeout"],
                        "last_ms": turns[r["n"]][-1]["ms"],
                        "status": r["status"],
                        "success": r["success"],
                    }
                    for r in (low, high)
                ],
            }
        )
    return result


def written_size(tasks):
    """Pair answer styles within the same label before reporting their measured size."""
    series = [q for q in tasks if q["panel"] in ("volume", "latency")]
    paired = joined(series, ("short", "lists"))
    rows = []
    for method, attempts in paired.items():
        grouped = by(
            attempts,
            lambda q: (q["tag"], q["model"], q["size"], q.get("read_timeout", 65)),
        )
        for (tag, model, size, wait), group in sorted(grouped.items()):
            assert all(r["report_bytes"] and r["last_out"] is not None for r in group)
            rows.append(
                {
                    "tag": tag,
                    "model": model,
                    "size": size,
                    "wait": wait,
                    "method": method,
                    "n": [r["n"] for r in group],
                    "report_bytes": sum(r["report_bytes"] for r in group),
                    "last_out": sum(r["last_out"] for r in group),
                    **costs(group),
                }
            )
    return rows


def aggregates(rows):
    fields = (
        "success",
        "coverage",
        "report",
        "content",
        "wrong_known",
        "bad_state",
        "bad_proof",
        "bad_path",
        "duplicates",
        "false_positive",
        "unexpanded",
    )
    return {
        "n": len(rows),
        **{k: sum(q[k] for q in rows) for k in fields},
        "outputs_missing": sum(not q["report"] for q in rows),
        "omitted_on_reports": sum(q["missing"] or 0 for q in rows),
        "insufficient": sum(not q["possible"] for q in rows),
        "status": dict(Counter(q["status"] for q in rows)),
    }


def small(rows):
    result = {
        "n": len(rows),
        "correct": sum(q["correct"] for q in rows),
        "meaning": sum(q["meaning"] for q in rows),
        "extra": sum(bool(q["extra"]) for q in rows),
        "state_wrong_with_exact_proof": sum(
            q["fields"].get("proof") is True and q["fields"].get("state") is False
            for q in rows
        ),
        "fields": {
            k: sum(q["fields"].get(k, False) for q in rows)
            for k in sorted({k for q in rows for k in q["fields"]})
        },
    }
    if rows and all(
        r["kind"] in ("turning", "redirect") and "reverse" in r["expected"]
        for r in rows
    ):

        def swapped(r):
            return (
                r["actual"].get("from") == r["expected"]["to"]
                and r["actual"].get("to") == r["expected"]["from"]
            )

        result.update(
            swapped=sum(swapped(q) for q in rows),
            double=sum(swapped(q) and q["fields"]["reverse"] for q in rows),
        )
    return result


def probes(tag, rows):
    block = {
        "groups": [
            {"kind": k, "model": m, "variant": v, "format": f, **small(part)}
            for (k, m, v, f), part in sorted(
                by(
                    rows, lambda r: (r["kind"], r["model"], r["variant"], r["fmt"])
                ).items()
            )
        ]
    }
    if tag.startswith("local"):
        block["repeats"] = [
            {"kind": k, "verdict": ver, "n": n}
            for (k, ver), n in sorted(repeated(rows).items())
        ]
    if tag.endswith("-redirect"):
        block["position"] = [
            {"model": m, "variant": v, "position": pos, "reference": order, **small(g)}
            for (m, v, pos, order), g in sorted(
                by(
                    rows,
                    lambda q: (
                        q["model"],
                        q["variant"],
                        q["target"] // 2,
                        q["target"] % 2,
                    ),
                ).items()
            )
        ]
    if tag.endswith("-roles"):
        block["sides"] = side_pairs(rows)
    if tag.endswith("-choices"):

        def previous(q):
            if q["target"] == 0:
                return "initial"
            result = choices.points(q["index"])[1][q["target"] - 1]["decision"]
            if result == "unknown" and q["target"] == 2:
                return "both"
            return result

        block["decisions"] = [
            {
                "model": m,
                "rule": hint,
                "previous": status,
                "n": len(g),
                "needed": g[0]["expected"]["action"],
                "correct": sum(q["correct"] for q in g),
                "selected": dict(Counter(q["actual"].get("action", "未交") for q in g)),
            }
            for (m, hint, status), g in sorted(
                by(
                    rows,
                    lambda q: (
                        q["model"],
                        q["variant"].startswith("rule"),
                        previous(q),
                    ),
                ).items()
            )
        ]
    return block


def side_pairs(rows):
    """Pair opposite required starts before counting both requests as understood."""
    result = []
    for (model, v, named), group in sorted(
        by(rows, lambda q: (q["model"], q["variant"], q["target"] >= 2)).items()
    ):
        a, b = ("from", "to") if v.startswith("ends-") else ("project", "database")
        side = v.split("-")[-1]
        pairs = by(group, lambda q: (q["index"], q["swapped"], q["repeat"]))
        for pair in pairs.values():
            assert len(pair) == 2 and {q["target"] % 2 for q in pair} == {0, 1}
            assert len({q["expected"][side] for q in pair}) == 2
            assert len({(q["expected"][a], q["expected"][b]) for q in pair}) == 1
        result.append(
            {
                "model": model,
                "variant": v,
                "named": named,
                "n": len(group),
                "objects": sum(q["fields"][a] and q["fields"][b] for q in group),
                "side": sum(q["fields"][side] for q in group),
                "change": sum(q["correct"] for q in group if q["target"] % 2 == 0),
                "same": sum(q["correct"] for q in group if q["target"] % 2 == 1),
                "identical": sum(
                    all(q["status"] == "answer" for q in p)
                    and p[0]["actual"] == p[1]["actual"]
                    for p in pairs.values()
                ),
                "both": sum(all(q["correct"] for q in p) for p in pairs.values()),
                "pairs": len(pairs),
            }
        )
    return result


def cross_model(sets):
    """Match a local condition (three repeats) with each remote result.

    A format violation alone does not mean the same fact was misunderstood.
    Report incorrect required fields separately. Repeated inputs in different
    conditions are not independent evidence and deliberately keep their IDs.
    """
    entries = []

    def key(q):
        return tuple(
            q[k] for k in ("kind", "index", "variant", "target", "fmt", "swapped")
        )

    for local, rows in sets.items():
        other = local.replace("local", "remote", 1)
        if not local.startswith("local") or other not in sets:
            continue
        before = by(rows, key)
        after = by(sets[other], key)
        assert before.keys() == after.keys()
        for k, samples in before.items():
            assert len(samples) == 3
            r = samples[0]
            consistent = all(
                q["status"] == "answer"
                and not q["correct"]
                and q["actual"] == r["actual"]
                for q in samples
            )
            with_error = consistent and not r["meaning"]
            assert {q["model"] for q in after[k]} == set(REMOTE) and len(
                after[k]
            ) == len(REMOTE)
            for q in after[k]:
                assert q["input"] == r["input"] and q["expected"] == r["expected"]
                bad_fields = (
                    [name for name, ok in q["fields"].items() if not ok]
                    if q["status"] == "answer"
                    else []
                )
                same_fields = [
                    name
                    for name in bad_fields
                    if not r["fields"][name]
                    and name in q["actual"]
                    and q["actual"][name] == r["actual"].get(name)
                ]
                entries.append(
                    {
                        "series": other,
                        "kind": q["kind"],
                        "model": q["model"],
                        "local_n": [v["n"] for v in samples],
                        "remote_n": q["n"],
                        "local_same_wrong": consistent,
                        "local_field_error": with_error,
                        "remote_field_error": bool(bad_fields),
                        "remote_strict": q["correct"],
                        "both_field_error": with_error and bool(bad_fields),
                        "same_value": same_fields if with_error else [],
                        "format_only": q["meaning"] and not q["correct"],
                        "interrupted": q["status"] != "answer",
                        **(
                            {
                                "local_output": r["actual"],
                                "remote_output": q["actual"],
                                "expected": q["expected"],
                            }
                            if bad_fields and with_error
                            else {}
                        ),
                    }
                )
    counts = []
    for (series, kind, model), block in sorted(
        by(entries, lambda v: (v["series"], v["kind"], v["model"])).items()
    ):
        fields = (
            "local_same_wrong",
            "local_field_error",
            "remote_field_error",
            "remote_strict",
            "both_field_error",
            "same_value",
            "format_only",
            "interrupted",
        )
        counts.append(
            {
                "series": series,
                "kind": kind,
                "model": model,
                "n": len(block),
                **{k: sum(bool(v[k]) for v in block) for k in fields},
            }
        )
    return {
        "counts": counts,
        "exceptions": [q for q in entries if not q["remote_strict"]],
    }


def distinct_inputs(sets):
    """Collapse identical model requests, including repeats across batches.

    A lookup asks the model only for the spelling. The host can map the same
    answer to different identities in different inventories, so compare the
    actual requested term here, before deterministic lookup.
    """
    answers = defaultdict(list)
    for tag, group in sets.items():
        if not tag.startswith("remote"):
            continue
        local = tag.replace("remote", "local", 1)
        if local not in sets:
            continue
        for name in (tag, local):
            rows = raw(name) if name.endswith("-names") else None
            for r in sets[name]:
                if r["kind"] == "identity" and r["variant"] == "lookup":
                    t = rows[r["n"]]["turns"][0]
                    assert t["input"] == r["input"]
                    term = identity.CASES[r["index"]][0]
                    actual = t.get("action", {})
                    r = dict(
                        r,
                        actual=actual,
                        expected={"term": term},
                        fields={"term": actual.get("term") == term},
                    )
                answers[r["input"]].append((name, r))

    def wrong(v):
        return v["status"] == "answer" and not all(v["fields"].values())

    counts = Counter()
    cases = []
    for fp, group in sorted(answers.items()):
        rows = [r for _, r in group]
        local = [v for v in rows if v["model"] == LOCAL]
        other = [v for v in rows if v["model"] != LOCAL]
        base = local[0]
        assert all(r["expected"] == base["expected"] for r in rows)
        assert len(local) >= 3 and all(
            len(local) == 3 * sum(r["model"] == m for r in other) for m in REMOTE
        )
        stable = all(wrong(v) and v["actual"] == base["actual"] for v in local)
        failed = any(wrong(v) for v in other)
        counts["inputs"] += 1
        counts["stable"] += stable
        counts["remote_error"] += failed
        if not (stable and failed):
            continue
        counts["both"] += 1
        matches = [
            {
                field
                for field, ok in v["fields"].items()
                if wrong(v)
                and not ok
                and not base["fields"][field]
                and field in base["actual"]
                and field in v["actual"]
                and base["actual"][field] == v["actual"][field]
            }
            for v in other
        ]
        same = sorted(set.union(*matches))
        always = sorted(set.intersection(*matches))
        identical = any(wrong(v) and v["actual"] == base["actual"] for v in other)
        counts["same_any"] += bool(same)
        counts["same_every"] += bool(always)
        counts["identical"] += identical
        cases.append(
            {
                "digest": fp,
                "kind": base["kind"],
                "same_any": same,
                "same_every": always,
                "identical": identical,
                "records": sorted([name, v["n"]] for name, v in group),
            }
        )
    return {"counts": dict(counts), "cases": cases}


def ceilings():
    result = []
    for (a, m), rows in sorted(
        by(read(EVIDENCE / "ceiling.jsonl"), lambda r: (r["axis"], r["method"])).items()
    ):
        yes = max(r["size"] for r in rows if r["status"] == "ok")
        no = min(
            ((r["size"], r["status"]) for r in rows if r["status"] != "ok"),
            default=(None, None),
        )
        assert no[0] is None or no[0] == yes + 1
        result.append({"axis": a, "method": m, "ok": yes, "fails": no[0], "why": no[1]})
    return result


def link_score(t):
    return [
        {**q, "tag": t, "method": q.get("format", q["method"])} for q in check_links(t)
    ]


def scanned():
    rows = []
    for tag in ("scan-budget", "skew"):
        items = read(EVIDENCE / (tag + ".jsonl"))
        for r in items:
            if tag == "scan-budget":
                r["case"] = {5: "fork", 7: "motif"}.get(r["depth"], "chain")
        for (m, case, cap), q in sorted(
            by(items, lambda v: (v["method"], v["case"], v["cap"])).items()
        ):
            rows.append(
                {
                    "tag": tag,
                    "method": m,
                    "case": case,
                    "cap": cap,
                    "n": len(q),
                    "solved": sum(v["expected"] == v["status"] for v in q),
                    "found": sum(v["status"] == "found" for v in q),
                    "absent": sum(v["status"] == "absent" for v in q),
                    "pages": sum(v["pages"] for v in q),
                    "scans": sum(v["scans"] for v in q),
                }
            )
    return rows


def lookup_counts():
    return [
        {
            k: v
            for k, v in r.items()
            if k not in ("first", "result", "witnesses", "series")
        }
        for r in read(EVIDENCE / "resolve.jsonl")
        if r.get("n") == 65536 and r["method"] in ("wide", "resolve")
    ]


def pivots():
    """Pair by graph, permissions and budget before aggregating gains and losses."""
    sources = {"pivots": "fixed", "pivot-time": None}
    result = []
    for tag, series in sources.items():
        source = [q for q in read(EVIDENCE / (tag + ".jsonl")) if "menu" not in q]
        pairs = by(
            source,
            lambda q: tuple(
                q.get(k)
                for k in (
                    "series",
                    "cap",
                    "seed",
                    "case",
                    "depth",
                    "in",
                    "out",
                    "shape",
                    "mapped",
                )
            ),
        )
        for subset in pairs.values():
            methods = {v["method"]: v for v in subset}
            assert len(methods) == len(subset) == (4 if series else 3)
            base = methods["frontier"]
            previous = base["status"] == base["expected"]
            for row in subset:
                assert row["expected"] == base["expected"]
                solved = row["status"] == row["expected"]
                row.update(
                    series=series or row["series"],
                    solved=solved,
                    gain=solved and not previous,
                    lost=previous and not solved,
                )
        for (panel, case, cap, method), g in by(
            source, lambda v: (v["series"], v["case"], v["cap"], v["method"])
        ).items():
            result.append(
                {
                    "series": panel,
                    "case": case,
                    "cap": cap,
                    "method": method,
                    "n": len(g),
                    **{
                        k: sum(r[k] for r in g)
                        for k in ("solved", "gain", "lost", "scans", "pages")
                    },
                    "found": sum(v["status"] == "found" for v in g),
                    "absent": sum(v["status"] == "absent" for v in g),
                    "triggered": sum(v.get("triggered", False) for v in g),
                }
            )
    return result


def copy_orders():
    rows = [r for r in read(EVIDENCE / "copy-order.jsonl") if not r["mapped"]]
    records = []
    labels = {"both": "两端", "project": "项目端", "database": "库端"}
    for (busy, limit), group in by(rows, lambda r: (r["busy"], r["limit"])).items():
        results = {}
        for m, trials in by(group, lambda r: r["method"]).items():
            assert (
                len({(r["copies"], r["active"]) for r in trials}) == len(trials) == 18
            )
            results[m] = {
                "solved": sum(r["state"] != "unknown" for r in trials),
                "found": [
                    sum(r["state"] == "found" for r in trials if r["copies"] == n)
                    for n in (2, 4, 9)
                ],
                "absent": sum(r["state"] == "absent" for r in trials),
            }
        records.append(
            {"busy": busy, "label": labels[busy], "limit": limit, "n": 18, **results}
        )
    return records


def copy_pages():
    records = [r for r in read(EVIDENCE / "copy-pages.jsonl") if not r["mapped"]]
    summaries, limits = [], []
    methods = ("page", "resume", "two_hops")
    labels = {
        "empty": "其他副本无出边",
        "relay": "其他副本只有中继",
        "dead": "其他副本各有一条无关依赖",
        "many": "首份副本有 128 条无关依赖",
    }
    names = {
        "first": "首份可通",
        "last": "末份可通",
        "none": "无通路",
        "original": "原有材料",
    }
    fixed = [q for q in records if q["stage"] == "fixed"]
    for (p, cap), g in by(
        fixed, lambda r: (r["position"] if r["seed"] else "original", r["limit"])
    ).items():
        groups = {"all": g, **(by(g, lambda r: r["noise"]) if p != "original" else {})}
        for noise, cells in groups.items():
            grouped = by(cells, lambda r: r["method"])
            n = len(grouped["page"])
            assert all(len(grouped[m]) == n for m in methods)
            summaries.append(
                {
                    "position": p,
                    "scene": names[p],
                    "noise": noise,
                    "label": labels.get(noise, "全部"),
                    "limit": cap,
                    "n": n,
                    **{m: sum(r["found"] for r in grouped[m]) for m in methods},
                }
            )
    for (n, noise), g in by(
        [q for q in records if q["stage"] == "first"],
        lambda r: (r["copies"], r["noise"]),
    ).items():
        row = {"copies": n, "noise": noise, "label": labels[noise]}
        for m in methods[1:]:
            pair = [r for r in g if r["method"] == m]
            assert len(pair) == 2 and pair[0]["seed"] != pair[1]["seed"]
            for k in ("calls", "pages", "checks", "scans"):
                assert pair[0][k] == pair[1][k]
            row[m] = {k: pair[0][k] for k in ("calls", "pages", "checks", "scans")}
        limits.append(row)
    return {"summaries": summaries, "limits": limits}


def front_pages():
    rows = read(EVIDENCE / "front-pages.jsonl")
    labels = {
        "repeat": "交替重问两端",
        "copy": "查项目副本",
        "copy_then_in": "先查副本再从库翻页",
        "out": "从项目翻页",
        "in": "从库翻页",
    }
    summaries = []
    for (method, width), trials in by(
        rows, lambda r: (r["method"], r["width"])
    ).items():
        blocked = [q for q in trials if q["two_unknown"]]

        def outcomes(group):
            yes = [v for v in group if v["linked"]]
            no = [v for v in group if not v["linked"]]
            found = sum(q["state"] == "依赖" for q in yes)
            absent = sum(q["state"] == "未见" for q in no)
            return {
                "n": len(group),
                "positive": len(yes),
                "negative": len(no),
                "found": found,
                "absent": absent,
                "solved": found + absent,
            }

        original = [r for r in trials if r["out"] == r["in"] == 18]
        assert len(original) == 2
        summaries.append(
            {
                "method": method,
                "label": labels[method],
                "width": None if method in ("copy", "repeat") else width,
                "all": outcomes(trials),
                "blocked": outcomes(blocked),
                "paired_graphs": [
                    {
                        k: r[k]
                        for k in (
                            "linked",
                            "state",
                            "calls",
                            "pages",
                            "scans",
                            "bytes",
                            "omitted",
                        )
                    }
                    for r in original
                ],
            }
        )
    return summaries


def intersection_counts():
    """Score each registration once. The second backend is a parity check."""
    records = read(EVIDENCE / "intersection.jsonl")
    methods = {
        "lists": "两边读全",
        "members": "先列概念成员",
        "consumers": "先列库使用方",
        "adaptive": "边看边选",
    }
    cases = {
        "few_members": "概念小，库有 4,096 项",
        "few_consumers": "库小，概念有 4,096 项",
        "balanced": "两侧同量",
        "chain": "经副本和设备",
        "exceptions": "权限、过期和相似归属",
        "busy_project": "候选项目另有许多依赖",
        "many_concepts": "候选项目另有许多概念",
        "large": "一侧或两侧有 65,536 项",
    }
    pairs = by(
        records,
        lambda r: tuple(
            r[k]
            for k in (
                "case",
                "members",
                "consumers",
                "expected",
                "seed",
                "limit",
                "width",
            )
        ),
    )
    rows = []
    for group in pairs.values():
        entries = {v["method"]: v for v in group if not v["mapped"]}
        assert entries.keys() == methods.keys() and len(group) == 2 * len(methods)
        assert {v["method"] for v in group if v["mapped"]} == entries.keys()
        same = all(v["complete"] for v in entries.values())
        for v in group:
            assert all(
                entries[v["method"]][k] == a
                for k, a in v.items()
                if k not in ("mapped", "us")
            )
            if not v["mapped"]:
                rows.append(dict(v, paired=same))
    result = []
    for (case, limit), group in sorted(
        by(rows, lambda r: (r["case"], r["limit"])).items()
    ):
        for method, label in methods.items():
            part = [v for v in group if v["method"] == method]
            same = [v for v in part if v["paired"]]
            result.append(
                {
                    "case": case,
                    "scenario": cases[case],
                    "limit": limit,
                    "method": method,
                    "label": label,
                    "n": len(part),
                    "complete": sum(q["complete"] for q in part),
                    "lucky": sum(
                        not q["complete"] and q["hits"] == q["expected"] for q in part
                    ),
                    "paired": len(same),
                    "calls": sum(v["calls"] for v in same),
                    "scans": sum(v["scans"] for v in same),
                }
            )
    return result


def intersection_controls():
    records = read(EVIDENCE / "intersection-control.jsonl")
    first = []
    for (n, limit), g in sorted(
        by(
            [v for v in records if v["case"] == "first"], lambda v: (v["n"], v["limit"])
        ).items()
    ):
        pairs = by(g, lambda r: (r["seed"], r["small"], r["expected"]))
        assert all(
            len(p) == 2 and {q["start"] for q in p} == {"consumers", "members"}
            for p in pairs.values()
        )
        first.append(
            {
                "n": n,
                "limit": limit,
                "pairs": len(pairs),
                "smaller": sum(v["complete"] and v["small"] == v["start"] for v in g),
                "larger": sum(v["complete"] and v["small"] != v["start"] for v in g),
            }
        )
    last = []
    for (n, start, limit), g in sorted(
        by(
            [v for v in records if v["case"] == "last" and not v["mapped"]],
            lambda v: (v["n"], v["start"], v["limit"]),
        ).items()
    ):
        a, b = sorted(g, key=lambda r: r["expected"])
        assert (a["expected"], b["expected"]) == (2, 3)
        last.append(
            {
                "n": n,
                "start": start,
                "limit": limit,
                "same": a["visible"] == b["visible"],
                "hits": [a["hits"], b["hits"]],
                "complete": [a["complete"], b["complete"]],
            }
        )
    return {"first": first, "last": last}


def shared_counts():
    rows = []
    for r in read(EVIDENCE / "sharing.jsonl"):
        s = r["spec"]
        if r["mapped"] or s["motif"] != "plain" or s["width"]:
            continue
        rows.append(
            {
                "depth": s["depth"],
                "projects": r["projects"],
                "hops": r["hops"],
                "kept": r.get("kept"),
                "status": r["status"],
                "pages": r["pages"],
                "size": r.get("size"),
                "fit": (r.get("expansion") or {}).get("fit"),
                "tree": r.get("tree", {}).get("peak"),
                "explicit": r.get("explicit", {}).get("peak"),
            }
        )
    return rows


def path_budget():
    rows = [r for r in read(EVIDENCE / "path-budget.jsonl") if not r["mapped"]]
    summaries = []
    for (projects, depth), group in by(
        rows, lambda r: (r["projects"], r["depth"])
    ).items():
        entry = {"projects": projects, "depth": depth}
        for method, attempts in by(group, lambda r: r["method"]).items():
            assert len(attempts) == 2 and {a["seed"] for a in attempts} == {401, 547}
            counts = Counter(a["status"] for a in attempts)
            entry[method] = {s: counts[s] for s in ("ok", "call_cap", "byte_cap")}
        summaries.append(entry)
    return summaries


def comparisons(tasks, links, front, copies):
    plans = []

    def compare(rows, tag, name, methods, conditions=None, where=lambda q: True):
        selected = [q for q in rows if q["tag"] == tag and where(q)]
        if not selected:
            return
        pairs = joined(selected, methods, *([conditions] if conditions else []))
        plans.append(
            {"tag": tag, "name": name, "methods": {m: costs(pairs[m]) for m in methods}}
        )

    compare(
        tasks, "pressure", "首轮同题", ("split", "bulk", "group", "short", "choice")
    )
    compare(tasks, "walk", "固定小页与翻倍", ("page", "grow"))
    compare(tasks, "extreme", "扩展压力", ("bulk", "group", "short"))
    compare(tasks, "extreme", "拆开筛选与引用", ("group", "recent", "index", "short"))
    compare(
        tasks,
        "output",
        "按项目或按状态",
        ("short", "lists"),
        where=lambda r: r["panel"] == "volume",
    )
    for mode, title in (("all", "展开所有"), ("one", "展开一项")):
        compare(
            tasks,
            "drill",
            title,
            ("short", "plus", "bulk", "choice"),
            where=lambda r, mode=mode: r["expand"] == mode,
        )
    compare(tasks, "expand", "批量展开", ("plus", "many", "group"))
    for mode, title in (("all", "全部明细"), ("one", "点名一项")):
        compare(
            tasks,
            "explicit",
            title,
            ("recent", "many"),
            where=lambda r, mode=mode: r["expand"] == mode,
        )
    for timeout in (65, 180):
        compare(
            tasks,
            "latency",
            f"等待 {timeout} 秒",
            ("short", "lists"),
            where=lambda r, timeout=timeout: r["read_timeout"] == timeout,
        )
    conditions = ("model", "case", "seed", "repeat")
    compare(links, "remote-link", "两端已知", ("pages", "route", "choose"), conditions)
    compare(
        links,
        "remote-pivots",
        "从已见副本继续查",
        ("route", "nearby", "explained"),
        conditions,
    )
    compare(
        links, "remote-switching", "是否换端", ("free", "hint", "switch"), conditions
    )
    compare(
        front,
        "remote-front",
        "完整库名",
        ("bare", "semantic", "exact", "wide", "resolve"),
        conditions,
        where=lambda r: r["case"] != "spent",
    )
    compare(
        front,
        "remote-direction",
        "换端只改变方向",
        (
            "bare",
            "brief",
            "fixed",
            "bare-state",
            "brief-state",
            "fixed-state",
            "pinned",
        ),
        conditions,
    )
    compare(copies, "remote-replicas", "发布副本", ("by_ref", "by_role"), conditions)
    compare(
        front,
        "remote-fresh",
        "新登记检验",
        ("previous", "clarified", "focus"),
        conditions,
    )
    compare(
        copies,
        "remote-purpose",
        "按用户原话选择",
        ("bare", "semantic"),
        (*conditions, "intent"),
        where=lambda r: r["strict"],
    )
    return plans


def report(tags=None):
    tags = tags or (*TASKS, *PROBES, *LINKS, *BUNDLES, *FRONT, *COPIES)
    all_runs = [q for t in TASKS if t in tags for q in task_score(t)]
    probe_rows = {t: check(t) for t in PROBES if t in tags}
    result = {
        "billing": {t: bill(t) for t in tags},
        "kernel_counts": {k: len(read(EVIDENCE / (k + ".jsonl"))) for k in KERNEL},
        "tasks": all_runs,
        "latency": latency_pairs(all_runs),
        "written_size": written_size(all_runs),
        "links": [q for t in LINKS if t in tags for q in link_score(t)],
        "bundles": [
            {**q, "tag": t} for t in BUNDLES if t in tags for q in check_bundles(t)
        ],
        "scanned": scanned(),
        "pivots": pivots(),
        "copy_order": copy_orders(),
        "copy_pages": copy_pages(),
        "front_pages": front_pages(),
        "intersection": intersection_counts(),
        "intersection_controls": intersection_controls(),
        "front": [{**q, "tag": t} for t in FRONT if t in tags for q in check_front(t)],
        "copies": [
            {**q, "tag": t} for t in COPIES if t in tags for q in check_copies(t)
        ],
        "groups": [
            {"tag": t, "method": m, **aggregates(group)}
            for (t, m), group in sorted(
                by(all_runs, lambda r: (r["tag"], r["method"])).items()
            )
        ],
        "probes": {t: probes(t, rows) for t, rows in probe_rows.items()},
        "transfer": cross_model(probe_rows),
        "distinct_inputs": distinct_inputs(probe_rows),
        "lookup": lookup_counts(),
        "shared": shared_counts(),
        "path_budget": path_budget(),
        "shared_replay": {
            tag: sum("short" in r["actions"] for r in all_runs if r["tag"] == tag)
            for tag in TASKS
            if tag in tags
        },
        "ceilings": ceilings(),
    }
    result["paired"] = comparisons(
        *(result[k] for k in ("tasks", "links", "front", "copies"))
    )
    return result
