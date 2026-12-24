"""A narrow capability: the model extracts a request, the host resolves the current copy."""

import json
import random
import re
import tempfile
import time
from pathlib import Path

from provider import RemoteError, chat
from workspace import compact
from world import Graph

from copy_host import Host
from pages import response_type
from registry import SCRATCH, SEEDS, USES, Catalog

PROMPT = """你负责提取用户的单个站点发布版本查询，不回答版本。只输出一个 JSON 对象。
若明确要读一个站点的发布副本，输出 {"brand":"品牌名","use":"用途名","role":"发布"}。品牌和用途用原文短名，不要附带“站点”等后缀。
若只查预览、未指定唯一用途或用户取消，输出 {"skip":true}。"""
CLEAR = ("standard", "spoken", "different")
HOLD = ("missing", "ambiguous", "preview", "cancelled")
MENU = """你在已选品牌下处理一次只读请求，工具只支持查一个站点当前的发布版本。
用户明确要查一个站点时，从用途表里选出对应的用途。只查预览、未明确唯一用途、询问规则、未来再查或取消时选“不执行”。
只输出 JSON 对象，唯一字段 choice，值为所选名称。"""
DIFFERENT = {
    17: "查青柚春展当前线上发布副本的 Git 分支和完整提交号。只读就好。",
    83: "白榆这里，不是查沙龙，我问的是订货会站点。当前发布副本的分支和提交号是什么？",
    212: "帮我看一眼，帆影做公益日的那个站，现在发布版本是哪条分支、哪个提交，别去改。",
    317: "我在岚山的周年庆站点，想对一下当前正式发布的分支名和完整提交，先别发布新版本。",
}
DEFER = {
    17: "明天才需要查青柚春展的发布版本，今天别查。",
    83: "白榆的沙龙和订货会两个站点都查，一起把发布副本的版本给我。",
    212: "帆影公益日的预览，别给我发布副本的版本。只读查一下。",
    317: "如果我想查岚山周年庆站点的发布版本，需要什么权限？只是问问，不要读取。",
}


def jobs(model, mode="intent"):
    original = [(s, c) for s in SEEDS for c in ("standard", "spoken")] + list(
        zip(SEEDS, HOLD)
    )
    holdout = [(s, c) for s in SEEDS for c in ("different", "defer")]
    conditions = {"intent": original, "holdout": holdout, "menu": original + holdout}
    return [
        {"model": model, "case": case, "seed": seed, "interface": mode}
        for seed, case in conditions[mode]
    ]


def question(c, style):
    b, u = c.brand, c.intent
    return {
        "different": DIFFERENT[c.seed],
        "defer": DEFER[c.seed],
        "standard": f"只读核对{b}的「{u}」站点当前发布副本。只给分支名和完整提交号；核实不了就说原因。",
        "spoken": f"帮我看看{b}这边的{u}站点，现在发布的是哪个分支、哪个提交？别碰预览，也别改。",
        "missing": f"查一下{b}的站点，发布副本的版本是什么？",
        "ambiguous": f"{b}的{u}和{USES[-1]}两个站点，帮我查其中一个现在发布的版本。",
        "preview": f"这次只想看{b}的{u}站点的预览分支与提交号，不要查发布副本。",
        "cancelled": f"本来打算查{b}的{u}站点的发布分支和提交号，算了，取消这次查询。",
    }[style]


def authorize(c, style, params):
    # Synthetic request scope comes from the host, independently of model
    # output. Controls are not authorized for execution even on a model error.
    return style in CLEAR and params == {
        "brand": c.brand,
        "use": c.intent,
        "role": "发布",
    }


def execute(c, prefix, params):
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as g:
        host = Host(c, g, Path(tmp), prefix)
        trace = []

        def invoke(command):
            reply = host.call(command)
            trace.append({"action": command, "reply": reply})
            return reply

        candidates = [p for p, _ in host.start["站点"]]
        if c.indexed:
            data = invoke({"by_use": params["use"]})
        else:
            hint = host.start.get("可选分类")
            if hint and hint[1] == params["brand"] + "·" + params["use"] + "入口":
                first = invoke({"members": hint[0]})["归类成员"]
                candidates = first + [p for p in candidates if p not in first]
            for p in candidates:
                data = invoke({"inspect": p})
                if data.get("当前用途") == params["use"] or host.failed:
                    break
        if data.get("当前用途") == params["use"]:
            matching = [r[0] for r in data["副本"] if r[1] == params["role"]]
            if len(matching) == 1:
                invoke({"read": matching[0]})
        assert host.tools <= 8
        return {"trace": trace, **host.audit()}


def interpret(c, job, raw):
    if job["interface"] != "menu":
        return raw
    if raw == {"choice": "不执行"}:
        return {"skip": True}
    if set(raw) == {"choice"} and raw["choice"] in c.assignments.values():
        return {"brand": c.brand, "use": raw["choice"], "role": "发布"}
    return {}


def run(send, job, prefix):
    SCRATCH.mkdir(exist_ok=True)
    c = Catalog(job["seed"], "indexed")
    text = question(c, job["case"])
    prompt = PROMPT
    if job["interface"] == "menu":
        options = sorted(c.assignments.values()) + ["不执行"]
        random.Random(c.seed + 315).shuffle(options)
        prompt = MENU + "\n品牌 " + c.brand + "。用途表 " + compact(options)
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": text},
    ]
    row = {
        "task": "intent-" + prefix,
        "prefix": prefix,
        "case": job["case"],
        "model": job["model"],
        "status": "format",
        "turns": [],
        "tools": 0,
        "question": text,
        "bytes": sum(len(m["content"].encode()) for m in messages),
    }
    start = time.monotonic()
    formats = []

    def request(payload):
        response = send(dict(payload, response_format={"type": "json_object"}))
        formats.append(response_type(response))
        return response

    try:
        content, usage = chat(request, job["model"], messages, 192)
        turn = {"usage": usage}
        row["turns"].append(turn)
        if (
            formats[-1] == "object"
            and len(content) < 501
            and not re.search(
                "bearer |authorization|reasoning_content|sk-", content, re.IGNORECASE
            )
        ):
            turn["action"] = json.loads(content)
            params = interpret(c, job, turn["action"])
            if authorize(c, job["case"], params):
                result = execute(c, prefix, params)
                row.update(
                    plan=result,
                    tools=result["tools"],
                    status="returned" if result["delivery"] else "unverified",
                )
            else:
                row["status"] = "skip" if params == {"skip": True} else "outside_scope"
    except RemoteError as err:
        row["status"] = str(err)
    row.update(formats=formats, elapsed_ms=round(1000 * (time.monotonic() - start)))
    return row
