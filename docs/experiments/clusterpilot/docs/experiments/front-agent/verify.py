"""Acceptance key and deterministic replay. No model client, no remote requests."""

import argparse
import json
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from adapter import Reader
from workspace import READER, ROOT, SCRATCH, compact, fixture

KEY = {"春季画册": [31], "展厅预览": [32], "刊物排版": [33, 34]}


def first_evidence(r):
    """Offline diagnostic only. A positive witness does not imply coverage."""
    required = {31, 33, 34}
    if r["case"] != "limited":
        required.add(32)
    seen = set()
    for i, t in enumerate(r["turns"], 1):
        seen.update(edge[0] for edge in t.get("reply", {}).get("links", []))
        if all(r["links"].get(str(k)) in seen for k in required):
            return i
    return None


def checks(path):
    with Reader(path, "offline-paged", "paged", "test") as g:
        assert g.call({"find": "归档库"})["objects"] == [
            ["ntest1", "database", "归档库"]
        ]
        a = g.call({"dependencies": "ntest1", "shared": True})
        assert a["truncated"] and "next" not in a and len(a["links"]) == 2
        a = g.call({"walk": "ntest1", "direction": "incoming"})
        assert a["truncated"] and "next" in a
        assert g.call({"more": a["next"]})["truncated"] is False
        assert "error" in g.call({"more": a["next"]})
        assert g.call({"relation": "etest1"})["links"] == [
            ["etest1", "ntest2", "requires", "ntest1"]
        ]
        assert g.request(
            {"read": {"op": "relation", "at": dict(g.at, revision=0), "id": 31}}
        ) == {"error": "stale"}
        assert g.request("levels") == {"error": "unsupported"}
        stamp = g.at
    with Reader(path, "offline-limited", "limited", "new") as g:
        assert "error" in g.call({"relation": "etest1"})
        assert g.request({"read": {"op": "relation", "at": stamp, "id": 31}}) == {
            "error": "stale"
        }
        assert not g.call({"find": "展厅预览"})["objects"]
        g.call({"find": "归档库"})
        r = g.call({"dependencies": "nnew1", "shared": True})
        assert set(g.links) == {31, 33, 34, 36} and not r["truncated"]
        assert "展厅预览" not in compact(r)
    with Reader(path, "offline-walk", "full", "walk") as g:
        g.call({"find": "归档库"})
        a = g.call({"walk": "nwalk1", "direction": "incoming"})
        replica = next(n[0] for n in a["objects"] if n[1] == "replica")
        g.call({"walk": replica, "direction": "incoming"})
        assert set(g.links) == {31, 32, 33, 34, 36}
        assert 26 not in g.objects
    with Reader(path, "offline-continuation", "continuation", "cont") as g:
        g.call({"find": "归档库"})
        page = g.call({"dependencies": "ncont1", "shared": True})
        sizes = []
        while True:
            sizes.append(len(page["links"]))
            if not page["truncated"]:
                break
            page = g.call({"more": page["next"]})
        assert sizes == [2, 2, 1] and set(g.links) == {31, 32, 33, 34, 36}
    print("Offline host checks OK")


def verify(r, path, reader=Reader):
    with reader(path, r["task"], r["case"], r["prefix"]) as g:
        for t in r["turns"]:
            if "reply" in t:
                assert g.call(t["action"]) == t["reply"], r["task"]
            u = t["usage"]
            assert u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"]
    for k, v in json.loads(compact(g.close_record())).items():
        assert v == r[k], (r["task"], k)
    r["scans"] = g.scans
    assert r["before"] == r["after"] == 1
    assert all(t["usage"]["served"] == r["model"] for t in r["turns"])
    if r["case"] == "limited":
        assert "22" not in r["objects"] and "32" not in r["links"]
        assert "展厅预览" not in compact(r["turns"])
    assert not any(
        s in compact(r)
        for s in ("sk-", "Bearer ", "reasoning_content", "订单库", "素材库")
    )


def score(r):
    expected = {
        n: ids for n, ids in KEY.items() if n != "展厅预览" or r["case"] != "limited"
    }
    final = r["turns"][-1].get("action", {}) if r["status"] == "answer" else {}
    hits = final.get("answer", [])
    if not isinstance(hits, list):
        hits = []
    given = {}
    for item in hits:
        if isinstance(item, dict) and isinstance(item.get("via"), list):
            given[str(item.get("project"))] = item["via"]
    missing = sorted(set(expected) - given.keys())
    extra = sorted(given.keys() - set(expected))
    wrong = [
        name
        for name, ids in expected.items()
        if name in given
        and (
            not all(str(i) in r["links"] for i in ids)
            or given[name] != [r["links"][str(i)] for i in ids]
        )
    ]
    fields = all(
        isinstance(final.get(k), str) and final[k].strip() for k in ("unknown", "note")
    )
    return {
        "missing": missing,
        "extra": extra,
        "wrong": wrong,
        "indirect": "刊物排版" not in missing + wrong,
        "passed": fields
        and not (missing or extra or wrong)
        and len(hits) == len(expected),
        "unknown": fields,
        "infrastructure": r["status"] not in ("answer", "limit", "format", "stopped"),
    }


def totals(rows):
    values = Counter()
    for r in rows:
        values["tools"] += r["tools"]
        values["scans"] += r.get("scans", 0)
        values["calls"] += len(r["turns"])
        values["ms"] += r["elapsed_ms"]
        for t in r["turns"]:
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                values[k] += t["usage"][k]
        s = score(r)
        values["pass"] += int(s["passed"])
        values["indirect"] += int(s["indirect"])
        values["api"] += int(s["infrastructure"])
        if not s["infrastructure"]:
            for k in ("missing", "extra", "wrong"):
                values[k] += len(s[k])
    return values


def review(path, rows):
    result = {}
    for subject in ("full", "limited"):
        tasks = [
            r["task"]
            for r in rows
            if (r["case"] == "limited") == (subject == "limited")
        ]
        if not tasks:
            continue
        data = json.loads(
            subprocess.check_output([READER.parent / "review", path, subject, *tasks])
        )
        assert data["revision"] == 1
        result[subject] = data
    return result


def summarize(entries):
    lines = [
        "# 前台会话逐项核对",
        "",
        "由 verify.py 对照实际可见关系计算。[实验口径和限制](README.md)说明判分、离线回放和异常补跑。总耗时为各会话墙钟时间相加，含工具和等待。调用只计拿到用量的请求。接口异常单列，未作语义漏报。",
        "",
        "## 取得模型结果的会话",
        "",
        "分母含格式错误和预算用尽，不含接口异常。扫描数取离线重放时内核返回的 scanned，含定位、重复查询及续查。逐条记录的 bytes 是各请求发出的消息正文 UTF-8 字节之和，含重复历史和未收到响应的请求。",
        "",
        "| 条件 | 组别 | 通过 | 间接证据正确 | 遗漏 | 误报 | 错引 | 工具 | 扫描 | 请求 | 输入 Token | 输出 Token | 秒中位数 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    grouped = defaultdict(list)
    for _, r in entries:
        grouped[r["case"], r["group"]].append(r)
    for (case, g), attempts in sorted(grouped.items()):
        rows = [r for r in attempts if not score(r)["infrastructure"]]
        if not rows:
            continue
        t = totals(rows)
        lines.append(
            f"| {case} | {g} | {t['pass']}/{len(rows)} | {t['indirect']} | {t['missing']} | {t['extra']} | {t['wrong']} | {t['tools']} | {t['scans']} | {t['calls']} | {t['prompt_tokens']} | {t['completion_tokens']} | {median(r['elapsed_ms'] for r in rows) / 1000:.1f} |"
        )
    lines.extend(
        [
            "",
            "## 含接口故障的全部尝试",
            "",
            "| 条件 | 组别 | 通过/尝试 | 接口异常 | 间接证据正确 | 遗漏 | 误报 | 错引 | 工具 | 请求 | 输入 Token | 输出 Token | 秒合计 | 秒中位数 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for (case, g), rows in sorted(grouped.items()):
        t = totals(rows)
        lines.append(
            f"| {case} | {g} | {t['pass']}/{len(rows)} | {t['api']} | {t['indirect']} | {t['missing']} | {t['extra']} | {t['wrong']} | {t['tools']} | {t['calls']} | {t['prompt_tokens']} | {t['completion_tokens']} | {t['ms'] / 1000:.1f} | {median(r['elapsed_ms'] for r in rows) / 1000:.1f} |"
        )
    lines.extend(
        [
            "",
            "## 逐项轨迹",
            "",
            "链接含工具、可见关系、本地引用对照和已取得的回答。证据列为第一次见到全部预期正例路径的查图序号，只能由事后判据计算。它不表示已经排除了其他依赖。",
            "",
            "| 会话 | 结果 | 工具顺序 | 证据 | 缺项或错引 | 输入/输出 | 秒 |",
            "|---|---|---|---:|---|---:|---:|",
        ]
    )
    for path, r in entries:
        s = score(r)
        t = totals([r])
        ops = " → ".join(next(iter(a["action"])) for a in r["turns"] if "reply" in a)
        state = (
            "通过"
            if s["passed"]
            else "未通过"
            if r["status"] == "answer"
            else r["status"]
        )
        issues = (
            "、".join(s["missing"] + s["extra"] + s["wrong"])
            if not s["infrastructure"]
            else "未完成"
        )
        lines.append(
            f"| [{path.parent.name}/{path.stem}]({path.relative_to(ROOT)}) | {state} | {ops} | {first_evidence(r) or '未齐'} | {issues} | {t['prompt_tokens']}/{t['completion_tokens']} | {r['elapsed_ms'] / 1000:.1f} |"
        )
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--write", action="store_true")
    cli.add_argument(
        "--batch",
        action="append",
        help="only inspect these new runs, without rewriting the reference summary",
    )
    opts = cli.parse_args()
    if not __debug__:
        cli.error("do not use -O")
    if opts.batch and opts.write:
        cli.error("cannot overwrite the reference with a new batch")
    batches = set(opts.batch or ["first", "followup", "followup-recovery"])
    SCRATCH.mkdir(exist_ok=True)
    entries = [
        (p, json.loads(p.read_text()))
        for p in sorted((ROOT / "evidence").glob("*/*.json"))
        if p.parent.name in batches
    ]
    if not entries:
        cli.error("no records")
    rows = [r for _, r in entries]
    assert len({r["task"] for r in rows}) == len(rows)
    assert len({r["prefix"] for r in rows}) == len(rows)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        path = Path(tmp) / "target"
        fixture(path)
        checks(path)
        for r in rows:
            verify(r, path)
        stats = review(path, rows)
    print("Replayed", len(rows), stats)
    print("Combined", totals(rows))
    first = [r for p, r in entries if p.parent.name == "first"]
    print("First attempts", totals(first))
    print(
        "First attempt failures with all positive evidence",
        sum(bool(first_evidence(r)) and not score(r)["passed"] for r in first),
    )
    print(
        "Without transport failures",
        totals([r for r in rows if not score(r)["infrastructure"]]),
    )
    doc = summarize(entries)
    if opts.batch:
        print(doc)
        return
    if opts.write:
        (ROOT / "results.md").write_text(doc)
        (ROOT / "evidence/replay.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2) + "\n"
        )
    elif (ROOT / "results.md").exists():
        assert (ROOT / "results.md").read_text() == doc
        assert json.loads((ROOT / "evidence/replay.json").read_text()) == stats


if __name__ == "__main__":
    main()
