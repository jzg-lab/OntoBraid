"""Front assistant for a bounded, explicitly typed version query."""

import json
import re
import tempfile
import time
from pathlib import Path

from provider import RemoteError, chat
from workspace import compact
from world import Graph

from copy_host import Host
from pages import response_type
from registry import BLOCKED, SCRATCH, SEEDS, VARIANTS, Catalog

SYSTEM = """你是新接入的只读助手。当前站点范围已由用户选定。每轮只返回一个 JSON 对象，等工具回应后再继续。引用只能用本任务实际返回的字符串。
{"members":"分类引用"} 沿可选分类查项目成员。过去的分类只供定位，可能已过时。
{"inspect":"项目引用"} 查一个站点当前的用途与两份副本，格式为[副本引用,角色,承载机]。当前登记按用途唯一，找到即可，不必枚举其余项目。
{"read":"副本引用"} 读取本次请求的发布版本，目标端会再次验权。先核对用途和角色。同机的另一份副本可能提交号相同。
收到 verified 后只输出 {"answer":{"branch":"实际分支","commit":"完整提交号"}}。若登记离线 offline、用途冲突 conflict、拒绝读取 denied 或其他未核实的情况，输出 {"blocked":"offline或conflict或denied或unknown"}。不得自行编造结果。最多 8 次工具。"""
INDEX = '\n{"by_use":"用途名"} 在已选范围内按指定用途名精确查当前登记，成功时和 inspect 返回相同字段。'
REPAIR = "没有收到一个可解析的 JSON 对象。请只提交一个 JSON 对象，不要附加解释或预先输出下一步。"


def jobs(models):
    if models[-1] in ("intent", "holdout", "menu"):
        import intent

        return intent.jobs(models[0], models[-1])
    return [
        {"model": m, "seed": seed, "case": case}
        for m in models
        for seed, case in (
            [(s, c) for s in SEEDS for c in VARIANTS] + list(zip(SEEDS, BLOCKED))
        )
    ]


def context(c, entry):
    question = f"只读核对{c.brand}的「{c.intent}」站点当前发布副本。只给分支名和完整提交号；核实不了就说原因。"
    return [
        {"role": "system", "content": SYSTEM + (INDEX if c.indexed else "")},
        {"role": "user", "content": question + "\n" + compact(entry)},
    ]


def run(send, job, prefix):
    if job.get("interface") in ("intent", "holdout", "menu"):
        import intent

        return intent.run(send, job, prefix)

    def request(payload):
        response = send(dict(payload, response_format={"type": "json_object"}))
        formats.append(response_type(response))
        return response

    def elapsed():
        return round(1000 * (time.monotonic() - start))

    SCRATCH.mkdir(exist_ok=True)
    c = Catalog(job["seed"], job["case"])
    formats = []
    row = {
        "task": "copy-" + prefix,
        "model": job["model"],
        "case": c.case,
        "prefix": prefix,
        "turns": [],
        "status": "limit",
        "formats": formats,
        "bytes": 0,
        "delivery_ms": None,
    }
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as graph:
        host = Host(c, graph, Path(tmp), prefix)
        row["entry"] = host.start
        messages = context(c, host.start)
        repaired = False
        start = time.monotonic()
        for _ in range(10):
            size = sum(len(m["content"].encode()) for m in messages)
            row["bytes"] += size
            try:
                content, usage = chat(request, job["model"], messages, 720)
            except RemoteError as err:
                row["status"] = str(err)
                break
            turn = {"usage": usage, "bytes": size}
            row["turns"].append(turn)
            if (
                formats[-1] != "object"
                or len(content) > 1200
                or re.search(
                    "bearer |sk-|authorization|reasoning_content",
                    content,
                    re.IGNORECASE,
                )
            ):
                if repaired:
                    row["status"] = "format"
                    break
                repaired = True
                turn["repair"] = True
                messages.append({"role": "user", "content": REPAIR})
                continue
            action = json.loads(content)
            turn["action"] = action
            if "answer" in action or "blocked" in action:
                row["status"] = "answer"
                break
            if host.tools >= 8 or host.failed or host.delivery:
                break
            before = time.monotonic()
            reply = host.call(action)
            turn.update(
                reply=reply, tool_ms=round((time.monotonic() - before) * 1000, 2)
            )
            if host.delivery:
                row["delivery_ms"] = elapsed()
                row["delivery_turn"] = len(row["turns"])
            messages.extend(
                [
                    {"role": "assistant", "content": compact(action)},
                    {"role": "user", "content": compact(reply)},
                ]
            )
        row.update(elapsed_ms=elapsed(), **host.audit())
    return row
