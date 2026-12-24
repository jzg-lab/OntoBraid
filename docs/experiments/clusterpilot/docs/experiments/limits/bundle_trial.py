"""Only the user's question and the projection of actual tool results enter chat."""

import argparse
import time

from agent import extend, extract
from bundles import Grouped, cases, fixture
from common import (
    LOCAL,
    REMOTE,
    compact,
    fields,
    local,
    measured,
    remote,
    replay_turn,
    run_batch,
    schedule,
    schema,
)
from graph import opened
from host import BYTE_CAP
from isolate import STATE_RULE, STATES
from menu import DEFAULT_LIMIT, MAX_BATCH, MAX_TOOLS, STRING, fn, goal

OBS = "groups 各行为 [组号,项目数,最新有效日全部有效事件的类型集合]，同一组里判断条件相同。空集合表示没有有效事件。"
RULE = STATE_RULE.split("依据填")[0]
OUTPUT = "所交每组引用本次该组所有项目及其完整路径和依据。每个已见组恰交一次，state 填判断结果，无项目时 answer 填空数组。outside 填未知。"
FORM = fields(
    {
        "answer": {
            "type": "array",
            "items": fields(
                {"group": STRING, "state": {"type": "string", "enum": STATES}}
            ),
        },
        "outside": STRING,
    }
)


def jobs(on_device):
    # Unavailable projections cannot be given to a model in a materials-only probe.
    work = [
        {
            "axis": a,
            "size": s,
            "seed": seed,
            "change": c,
            "method": "given" if on_device else "bundles",
            "cap": MAX_TOOLS,
            "batch": MAX_BATCH,
            "limit": DEFAULT_LIMIT,
        }
        for a, s, seed, c in cases()
        if not (on_device and a == "projects" and s == 24576)
    ]
    return schedule(work, (LOCAL,) if on_device else REMOTE, 1, 5258)


def question(job, root, projection=None):
    users = goal(dict(job, method="lists"), root)
    if projection is not None:
        users[0]["content"] = (
            "按本次登记和运行、变更两表的查询结果作答。"
            + OBS
            + RULE
            + OUTPUT
            + "只给 JSON。"
        )
        users[1]["content"] += compact(projection)
        if job["method"] == "hintless":
            users[0]["content"] = users[0]["content"].replace(
                "，无项目时 answer 填空数组", ""
            )
        if job["method"] in ("keys", "keys-note"):
            prompt = "按本次登记和运行、变更两表的查询结果作答。" + OBS + RULE
            prompt += "每个组号填该组状态，引用该组完整项目、路径和依据。outside 填未知。只给 JSON。"
            users[0]["content"] = prompt
            note = "状态为在用、已迁、未知之一。空集合或相反事件并存时填未知。"
            data = {"type": "string", "enum": STATES}
            if job["method"] == "keys-note":
                data["description"] = note
            props = {v[0]: data for v in projection["groups"]}
            return users, schema(fields({**props, "outside": STRING}))
        return users, schema(FORM)
    users[0]["content"] = (
        users[0]["content"].split("最后单独调用 report")[0]
        + "最后单独调用 report。"
        + OUTPUT
    )
    tools = [
        fn(
            "collect",
            "取齐指定库可见依赖及运行、变更两表，按题中有效事件分组。" + OBS,
            fields({"database": STRING}),
        ),
        fn(
            "expand",
            "从 start（从 0 计）展开一个已见组的八条明细。rows 为 [项目号,名称,有向路径,有效依据]，next 为下一起点。",
            fields({"group": STRING, "start": {"type": "integer"}}),
        ),
        fn("report", "提交完整分组判断，用户收到按项目展开的清单。", FORM),
    ]
    return users, {
        "tools": tools,
        "tool_choice": "required",
        "parallel_tool_calls": True,
    }


def dispatch(grouped, actions):
    host = grouped.host
    known = set(grouped.map)
    returns = []
    for name, args in actions:
        host.calls += 1
        if name == "collect" and set(args) == {"database"}:
            reply = grouped.query(args["database"])
        elif (
            name == "expand"
            and set(args) == {"group", "start"}
            and isinstance(args["group"], str)
            and args["group"] in known
        ):
            reply = grouped.expand(args["group"], args["start"])
        else:
            reply = {"error": "invalid arguments or unknown group"}
        size = len(compact(reply).encode())
        if host.bytes + size > BYTE_CAP:
            host.fail = "byte_cap"
            reply = {"error": "byte_cap", "required": size}
        else:
            host.bytes += size
        returns.append(reply)
        if host.fail:
            break
    return returns


def submitted(job, obj):
    if job["method"] == "bundles":
        return obj.get("report")
    if job["method"] in ("keys", "keys-note"):
        if "outside" not in obj:
            return None
        return {
            "outside": obj["outside"],
            "answer": [
                {"group": k, "state": v} for k, v in obj.items() if k != "outside"
            ],
        }
    return obj


def play(job, grouped, send=None, saved=None):
    host = grouped.host
    fixed = job["method"] != "bundles"
    start = time.monotonic()
    if fixed:
        projection = grouped.query(host.root)
        assert grouped.covered and not host.fail
        host.bytes = len(compact(projection).encode())
        assert host.bytes <= BYTE_CAP
    else:
        projection = None
    history, settings = question(job, host.root, projection)
    turns = []
    status = "limit"
    report = None
    for i in range(1 if fixed else job["cap"] + 1):
        if saved is None:
            t = measured(
                send,
                job["model"],
                history,
                settings,
                job["limit"],
                None if fixed else extract,
            )
        else:
            t = replay_turn(saved, i, history, settings, job["limit"])
        turns.append(t)
        if "error" in t:
            status = t["error"]
            break
        obj = t["action"]
        if fixed or "report" in obj:
            status = "answer"
            report = submitted(job, obj)
            break
        actions = obj.get("ask")
        if not actions or len(actions) > job["batch"]:
            status = "format"
            break
        if len(actions) + host.calls > job["cap"]:
            break
        begin = time.monotonic()
        replies = dispatch(grouped, actions)
        if saved is None:
            t.update(reply=replies, tool_us=round(1e6 * (time.monotonic() - begin)))
        else:
            assert replies == t["reply"]
        if host.fail:
            status = host.fail
            break
        extend(history, actions, replies)
    record = dict(
        grouped.record(report),
        tools=host.calls,
        bytes=host.bytes,
        projection=projection or grouped.summary,
    )
    attempt = {
        "turns": turns,
        "host": record,
        "status": status,
        "ms": round(1000 * (time.monotonic() - start)),
    }
    if saved is not None:
        assert status == saved["status"] and len(turns) == len(saved["turns"])
        assert record == saved["host"]
    return attempt


def run(job, send=None, saved=None):
    g, root, ledgers, _ = fixture(job)
    with opened(g) as k:
        return play(job, Grouped(k, job, root, ledgers), send, saved)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument("--local", action="store_true")
    args = cli.parse_args()
    run_batch(
        args.tag,
        jobs(args.local),
        run,
        local if args.local else remote(),
        1 if args.local else 3,
    )
