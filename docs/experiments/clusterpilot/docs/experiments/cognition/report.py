"""Local audit and summary. No credential, model or network required."""

import argparse
import json
import re
from collections import Counter, defaultdict
from statistics import median

import experiment
import extras
import fixtures
from world import ROOT, dumps


def read_logs(tag=None):
    paths = (
        (ROOT / "scratch" / tag).glob("*.json")
        if tag
        else (ROOT / "runs").glob("*/*.json")
    )
    return [(p, json.loads(p.read_text())) for p in sorted(paths)]


def metrics(row):
    used = [s["usage"] for s in row["turns"]]
    return {
        k: sum(u[k] for u in used)
        for k in ("prompt_tokens", "completion_tokens", "total_tokens", "elapsed_ms")
    }


def validate(path, r):
    records = iter(r["turns"])
    messages_sent = []

    def reply(_send, _model, messages, *_):
        t = next(records, None)
        if t is None and r["status"] not in ("format", "limit", "answer"):
            raise experiment.RemoteError(r["status"])
        assert t is not None, path
        messages_sent.append(tuple(m["content"] for m in messages))
        return dumps(t["action"]), t["usage"]

    group = r["group"]
    assert not any(
        v in dumps(r) for v in ["sk-", "Bearer ", "Authorization:", "reasoning_content"]
    )
    assert group in ("pilot", "main", "inline", "extras")
    old_a, old_b = extras.chat, experiment.chat
    try:
        extras.chat = experiment.chat = reply
        args = (None, r["model"], r["mode"], r["seed"])
        if group == "extras":
            replay = extras.evaluate(*args)
            if "duplicates" in r:
                # Unaccepted and repeated edges are counted, not replayed.
                replay["duplicates"] = r["duplicates"]
                replay["rejected"] = r["rejected"]
                if r["rejected"]:
                    replay["verified"] = False
        else:
            replay = experiment.trial(
                *args,
                r["task"],
                system=experiment.PILOT if group == "pilot" else experiment.SYS,
                inline=group == "inline",
            )
        replay["group"] = group
        assert json.loads(dumps(replay)) == r, path
        assert next(records, None) is None, path
    finally:
        extras.chat, experiment.chat = old_a, old_b
    return messages_sent


def by_group(rows):
    out = {}
    for path, row in rows:
        k = path.parent.name + "/" + row["mode"]
        out.setdefault(k, []).append(row)
    return out


def local_reads(logs, write):
    receipts = {
        p.stem: fixtures.replay(r)
        for p, r in logs
        if p.parent.name == "inline" and r["task"] in ("stable", "switch")
    }
    assert len(receipts) == 2 * len(experiment.SEEDS)
    path = ROOT / "receipts.json"
    if write:
        path.write_text(json.dumps(receipts, ensure_ascii=False, indent=2) + "\n")
    else:
        assert json.loads(path.read_text()) == receipts, path
    print("Local receipt replay OK", len(receipts))


def release_summary(logs, local, reference):
    lines = [
        "",
        "## 发布副本选择",
        "",
        "仅算用途不变和切换。每个编号下两次都选对才算整对通过。未完成的请求也计入消耗。",
        "",
        "| 组别 | 通过 | 整对通过 | 调用 | 总 Token | 消息总字节 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    grouped = defaultdict(list)
    for path, row in logs:
        if row["group"] in ("main", "inline") and row["task"] in ("stable", "switch"):
            grouped[path.parent.name + "/" + row["mode"]].append((path, row))
    for group, entries in grouped.items():
        seeds = defaultdict(set)
        for _, r in entries:
            if r["verified"]:
                seeds[r["seed"]].add(r["task"])
        pairs = sum(len(v) == 2 for v in seeds.values())
        passed = sum(r["verified"] for _, r in entries)
        calls = sum(len(r["turns"]) for _, r in entries)
        tokens = sum(metrics(r)["total_tokens"] for _, r in entries)
        size = sum(local[p] for p, _ in entries) if local else "待复验"
        lines.append(
            f"| {group} | {passed}/{len(entries)} | {pairs}/{len(experiment.SEEDS)} | {calls} | {tokens} | {size} |"
        )
    if not reference:
        return lines
    lines.extend(
        [
            "",
            "另见 [本地读取回执](receipts.json)。它们来自离线重放，只覆盖 inline 组的六次发布选择，不计入模型调用。",
        ]
    )
    return lines


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--write", action="store_true")
    cli.add_argument(
        "--tag",
        help="Inspect a new run in scratch without touching the reference results",
    )
    opts = cli.parse_args()
    if opts.tag is not None and (
        opts.write or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", opts.tag)
    ):
        cli.error("Use a valid tag without --write")
    logs = read_logs(opts.tag)
    if not logs:
        cli.error("No results found")
    if not __debug__:
        cli.error("Verification requires enabled assertions")
    local = {}
    if (opts.verify or opts.write) and not opts.tag:
        for group, count in {
            "pilot": 3,
            "main": 36,
            "inline": 12,
            "extras": 15,
        }.items():
            assert (
                sum(p.parent.name == group and r["group"] == group for p, r in logs)
                == count
            ), group
    if opts.verify or opts.write:
        counts = defaultdict(set)
        for path, r in logs:
            sent = validate(path, r)
            local[path] = sum(
                len(content.encode()) for message in sent for content in message
            )
            if (
                sent
                and r["group"] in ("main", "inline")
                and "prompt_tokens" in r["turns"][0]["usage"]
            ):
                counts[sent[0]].add(r["turns"][0]["usage"]["prompt_tokens"])
        print("Offline replay OK", len(logs))
        if not opts.tag:
            local_reads(logs, opts.write)
        print(
            "Identical first messages, unequal reported prompt tokens:",
            [(len(str(msg)), sorted(v)) for msg, v in counts.items() if len(v) > 1][:6],
        )
    total = Counter()
    summary = [
        "# 分组结果",
        "",
        "由 report.py 从逐任务记录生成。分组与判分见[实验说明](README.md)。连通探针不计入表内。耗时按任务内各次模型请求相加，未含本地查图时间。字节为各次请求中消息正文的 UTF-8 大小之和，包含重复传入的历史，不含协议字段。Token 按接口上报值统计，个别样本有明显波动。",
        "",
        "| 组别 | 通过 | 调用 | 输入 Token | 输出 Token | 总 Token | 每任务平均 Token | 任务耗时中位数（秒） | 每任务平均字节 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, rs in by_group(logs).items():
        uses = Counter()
        for r in rs:
            uses.update(metrics(r))
            uses["calls"] += len(r["turns"])
        passed = sum(r["verified"] for r in rs)
        total.update(uses)
        avg_bytes = (
            round(sum(local[p] for p, r in logs if r in rs) / len(rs))
            if local
            else "待复验"
        )
        summary.append(
            f"| {k} | {passed}/{len(rs)} | {uses['calls']} | {uses['prompt_tokens']} | {uses['completion_tokens']} | {uses['total_tokens']} | {uses['total_tokens'] / len(rs):.0f} | {median(metrics(r)['elapsed_ms'] for r in rs) / 1000:.2f} | {avg_bytes} |"
        )
    summary.extend(release_summary(logs, local, not opts.tag))
    print("\n".join(summary))
    print(total)
    summary.extend(
        [
            "",
            f"合计 {len(logs)} 个任务，共 {total['calls']} 次有用量记录的模型调用，{total['total_tokens']} Token。",
            "",
            "## 逐项记录",
            "",
            "三个编号对应三份合成世界。操作序列中，刷新会查模拟登记，邻近会查内核，回答是实际选择。格式错误或未完成时保留失败状态。",
            "",
            "| 记录 | 任务 | 是否通过 | 状态 | Token | 选择顺序 |",
            "|---|---|---|---|---:|---|",
        ]
    )
    for path, r in logs:
        title = path.parent.name + "/" + path.stem
        ops = [
            " ".join((k, dumps(v))) if k != "edges" else f"建图 {len(v)} 条"
            for s in r["turns"]
            for k, v in s["action"].items()
        ]
        status = "通过" if r["verified"] else "未通过"
        if status == "未通过":
            print(title, r["status"], r.get("exact"), ops)
        summary.append(
            f"| [{title}]({path.relative_to(ROOT)}) | {r['task']} | {status} | {r['status']} | {metrics(r)['total_tokens']} | {' → '.join(ops)} |"
        )
    if opts.write:
        (ROOT / "results.md").write_text("\n".join(summary) + "\n")


if __name__ == "__main__":
    main()
