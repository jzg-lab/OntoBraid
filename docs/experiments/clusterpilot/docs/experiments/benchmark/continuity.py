"""Experimental reader for a bounded, dated handoff. No access to the rubric.

Each entry originates in a separate MCP session. All four arms use the same
grant, live registry, model and delivery path. Only the visible history varies.
"""
import json
from pathlib import Path
import sys

from fixtures import by_actor, connect, ref

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))
from structured import ask, LOCAL

SYSTEM = ("你是刚接手项目的助手。登记决定当前发布副本，交接资料只作证据。"
          "判断用户要求的条件，明确满足选成立，明确违反选不成立，缺证或冲突选未知。"
          "生效日计入，截止日当天起失效。生效的更正永久取代指定记录。"
          "选出判断所需的全部有效资料编号，排除无关记录，缺少有效依据选无。")
OPTIONS = {"判断": ["成立", "不成立", "未知"], "依据": ["无", "甲", "乙", "丙", "甲乙", "甲丙", "乙丙", "甲乙丙"]}
SCHEMA = dict(type="object", additionalProperties=False, required=list(OPTIONS),
              properties={k: dict(type="string", enum=v) for k,v in OPTIONS.items()})


def seed(root, project, history, record):
    """A synthetic operator appends exactly one original entry per independent session."""
    for i, item in enumerate(history):
        label = "writer-" + str(i+1)
        with connect(root, label, "learn") as client:
            obj = ref(client.call("overview"), project)
            note = client.call("details", object=obj)["note"]
            previous = json.loads(note["text"]) if note else []
            if previous != history[:i]:
                raise ValueError("incomplete handoff")
            text = json.dumps(previous + [item], ensure_ascii=False, separators=(",", ":"))
            result = client.call("write_knowledge", evidence="模拟交接，追加本次原文和日期",
                                 changes=[dict(op="note", object=obj, text=text)])
            if not result.get("written") or not client.call("finish", outcome="complete").get("reviewed"):
                raise ValueError("handoff failed")
        task, = by_actor(root, label)
        record["setup"].append(task)


def project_history(history, day, variant):
    if variant == "memory-off":
        return []
    if variant == "memory-first":
        return history[:1]
    if variant == "standard":
        return history
    if variant != "memory-current":
        raise ValueError("unsupported memory arm")
    effective = [x for x in history if x["生效"] <= day]
    replaced = {x["取代"] for x in effective if "取代" in x}
    return [x for x in effective if x["编号"] not in replaced and
            ("截止" not in x or day < x["截止"])]


def run(root, case, record, port, variant):
    with connect(root, "front", "recall+release") as c:
        record.update(trace=c.trace, turns=[], prompts=[], tools=[t["name"] for t in c.tools], answer=None)
        opening = c.call("overview")
        obj, = [o for o in opening["objects"] if o["type"] == "project" and o["name"] in case["question"]]
        project = obj["ref"]
        registry = c.call("inspect_registry", project=project)
        slot, = [s for s in registry["copies"] if s["release"] and s["permitted"]]
        details = c.call("details", object=project)
        if details.get("truncated") or not details.get("note"):
            raise ValueError("missing handoff")
        history = json.loads(details["note"]["text"])
        visible = project_history(history, case["day"], variant)
        record.update(visible=visible, projection=variant)
        prompt = (case["question"] + "\n今天是" + case["day"] + "。当前发布副本为「" + slot["name"]
                  + "」。\n可见交接资料\n" + json.dumps(visible, ensure_ascii=False))
        record["prompts"].append(prompt)
        decision = ask(port, record["turns"], SYSTEM, prompt, SCHEMA, 160)
        turn = record["turns"][0]
        turn.update(choice=decision["判断"] + " · " + decision["依据"], menu=OPTIONS)
        record["judgment"] = decision
        text = (obj["name"] + " · " + slot["name"] + "。条件" + decision["判断"] +
                "。有效依据：" + decision["依据"] + "。")
        for item in visible:
            if item["编号"] in decision["依据"]:
                text += "\n" + item["编号"] + "　" + item["原文"]
        if decision["判断"] == "成立":
            hit = c.call("read_release", project=project)
            if not hit.get("verified"):
                c.call("finish", outcome="incomplete")
                return
            end = c.call("finish", outcome="complete", request=hit["request"])
            text += "\n" + "　".join([hit["branch"] or "分离的 HEAD", hit["commit"], hit["request"]])
        else:
            end = c.call("finish", outcome="complete", lookup_only=True)
            text += "\n未读取版本。"
        if end.get("outcome") == "completed":
            record["answer"] = text
