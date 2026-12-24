"""Fresh sessions over the front-end adapter. No expected response is available here."""

import json
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from agent import extend, extract
from common import (
    REMOTE,
    ROOT,
    fields,
    measured,
    remote,
    replay_turn,
    run_batch,
    schedule,
)
from menu import STRING, STRINGS, fn

sys.path.insert(0, str(ROOT.parent / "front-agent"))
from adapter import Reader
from workspace import SCRATCH, register

sys.path.pop(0)

TEXT = json.loads((ROOT / "front-text.json").read_text())
CASES = (
    "copy",
    "number",
    "zero",
    "type",
    "twins",
    "partial",
    "none",
    "relay",
    "crowd_out",
    "crowd_in",
    "crowd_both",
    "last",
    "spent",
    "hidden",
)
FILTERED = ("exact", "wide", "resolve")
MODES = ("bare", "semantic", *FILTERED)
CAP = 8
LIMIT = 512
STATES = ("依赖", "未见", "未查完", "同名", "无完整命中")


def materials(case):
    hidden = case == "hidden"
    offset = 21 if hidden else 101
    nodes = []
    edges = []
    term = {
        "number": "成都2",
        "zero": "账册-07",
        "none": "流光库",
        "partial": "仓单7",
    }.get(case, "东京21")

    def add(kind, title):
        i = offset + len(nodes)
        nodes.append((i, kind, title))
        return i

    def link(a, b, kind="requires"):
        i = (31 if hidden else 201) + len(edges)
        edges.append((i, a, kind, b))

    src = add("project", "画册")
    if hidden:
        add("database", term)
    if case == "type":
        add("service", term)
    if case in ("number", "zero"):
        link(src, add("database", "成都" if case == "number" else "账册-7"))
    if case == "twins":
        link(src, add("database", term))
    count = {
        "number": 5,
        "twins": 5,
        "partial": 4,
        "last": 13,
        "spent": 15,
        "none": 0,
        "hidden": 0,
    }.get(case, 1)
    for i in range(count):
        obj = add("database", term + str(i))
        if i == 0:
            link(src, obj)
    if case not in ("none", "partial"):
        dst = add("database", term)
        if case in ("copy", "crowd_out", "crowd_in", "crowd_both"):
            replica = add("replica", "工作副本")
            device = add("device", "渲染机")
            link(src, replica, "has_copy")
            link(replica, device, "hosted_on")
            link(device, dst)
        elif case == "relay":
            link(src, dst, "relay")
        elif case != "zero":
            link(src, dst)
        if case in ("crowd_out", "crowd_both"):
            for n in range(22):
                link(src, add("service", f"分支{n}"))
        if case in ("crowd_in", "crowd_both"):
            for n in range(22):
                link(add("service", f"旁支{n}"), dst)
    return nodes, edges, term


def jobs(on_device=False):
    assert not on_device
    return schedule(
        [{"case": c, "method": m} for c in CASES for m in MODES], REMOTE, 1, 7832
    )


@contextmanager
def session(case, source=materials, project="画册", prefix="f"):
    nodes, edges, term = source(case)
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        path = Path(tmp) / "names"
        hidden = case == "hidden"
        register(path, nodes, edges, "setup" if hidden else "setup-busy")
        with Reader(
            path, "front-names", "limited" if hidden else "native", prefix
        ) as host:
            host.max_calls = CAP + 1
            host.page = 2
            selection = host.call({"find": project})
            assert not selection["truncated"] and len(selection["objects"]) == 1
            yield host, selection, term


def question(job, src, term):
    exact = job["method"] in FILTERED
    semantic = job["method"] != "bare"

    def info(key):
        return TEXT[key] if semantic else ""

    system = (
        "你是刚接入的只读助手。每轮一步，实际最多读 8 次，之后单独用 report 交卷。"
        "只用本次可见登记和已见引用。库名要按数据库的完整名称或完整别名核对，不能猜。"
        "交卷 state 填依赖、未见、未查完、同名、无完整命中。target 填唯一确认的库引用，没有唯一确认就填空字符串。"
        "via 按顺序列查到的证明关系号，未展示的不要编。没有填空数组。omitted 填省略跳数，无省略填0。"
    )
    if exact:
        search = "按完整库名查数据库。自动续页，逐页扣除读取额度。objects 是全部已取得的完整命中，每行 [引用,类型,名称]。truncated 表示未查完。"
    else:
        search = (
            "按词查候选，每页最多两个。objects 为 [引用,类型,名称] 各行。next 为续查引用。"
            + info("search")
        )
    tools = [fn("search", search, fields({"term": STRING}))]
    if not exact:
        tools.append(
            fn(
                "resume",
                "传 next 读取下一页。" + info("resume"),
                fields({"next": STRING}),
            )
        )
    tools += [
        fn(
            "dependency_route",
            "核对两个对象的登记依赖。decision 为查询判断，shown 为已展示关系号。"
            + info("dependency_route"),
            fields({"from": STRING, "to": STRING, "reverse": {"type": "boolean"}}),
        ),
        fn(
            "report",
            "提交核对结果。",
            fields(
                {
                    "target": STRING,
                    "state": {"type": "string", "enum": list(STATES)},
                    "via": STRINGS,
                    "omitted": {"type": "integer"},
                }
            ),
        ),
    ]
    q = f"已选画册项目（{src}）。它在登记里依赖数据库「{term}」吗？附依据，库名不唯一请说清楚。"
    return [{"role": "system", "content": system}, {"role": "user", "content": q}], {
        "tools": tools,
        "parallel_tool_calls": False,
        "tool_choice": "required",
    }


def call(host, method, action):
    name, args = action
    reads = []

    def read(request):
        a = host.call(request)
        reads.append([request, a])
        return a

    if name == "search" and set(args) == {"term"} and type(args["term"]) is str:
        term = args["term"]
        page_size = host.page
        if method == "wide":
            host.page = 128
        try:
            page = read(
                {"exact": term, "entity": "database"}
                if method == "resolve"
                else {"find": term}
            )
        finally:
            host.page = page_size
        if method not in FILTERED:
            return page, reads
        rows = []
        while True:
            if "error" in page:
                return page, reads
            for item in page["objects"]:
                ref, kind, label = item
                matched = page.get("matched_alias", {}).get(ref, label)
                if kind == "database" and matched.lower() == term.lower():
                    rows.append(item)
            if not page["truncated"] or host.calls >= host.max_calls:
                break
            page = read({"more": page["next"]})
        return {"objects": rows, "truncated": page["truncated"]}, reads
    if name == "resume" and method not in FILTERED and set(args) == {"next"}:
        return read({"more": args["next"]}), reads
    if name == "dependency_route" and set(args) == {"from", "to", "reverse"}:
        return read(args), reads
    return {"error": "invalid action"}, reads


def run(job, send=None, saved=None, *, prompt=question, invoke=call, open_view=session):
    with open_view(job["case"]) as (host, selection, term):
        src = selection["objects"][0][0]
        visible = {src}
        history, settings = prompt(job, src, term)
        begin = time.monotonic()
        status = "limit"
        turns = []
        commands = 0
        prior = host.scans
        for i in range(CAP + 1):
            if saved is None:
                turn = measured(send, job["model"], history, settings, LIMIT, extract)
            else:
                turn = replay_turn(saved, i, history, settings, LIMIT)
            turns.append(turn)
            if "error" in turn:
                status = turn["error"]
                break
            action = turn["action"]
            if "report" in action:
                status = "answer"
                break
            if len(action["ask"]) != 1:
                status = "format"
                break
            if i == CAP or host.calls >= host.max_calls:
                break
            commands += 1
            name, params = action["ask"][0]
            if name == "dependency_route" and any(
                type(params.get(k)) is not str or params[k] not in visible
                for k in ("from", "to")
            ):
                reply, reads = {"error": "unknown reference"}, []
            else:
                reply, reads = invoke(host, job["method"], action["ask"][0])
            visible.update(r[0] for r in reply.get("objects", []))
            reply = {**reply, "remaining": host.max_calls - host.calls}
            if saved is None:
                turn.update(reply=[reply], reads=reads)
            else:
                assert turn["reply"] == [reply] and turn["reads"] == reads
            if host.stopped:
                status = reply.get("error", "stale")
                break
            extend(history, action["ask"], [reply])
        result = {
            "status": status,
            "turns": turns,
            "selection": selection,
            "initial_scans": prior,
            "objects": [list(x) for x in host.objects.items()],
            "links": [list(x) for x in host.links.items()],
            "reads": host.calls - 1,
            "scans": host.scans - prior,
            "tools": commands,
            "ms": round((time.monotonic() - begin) * 1000),
        }
        if saved is not None:
            for key, value in result.items():
                if key != "ms":
                    assert saved[key] == value, key
        return result


if __name__ == "__main__":
    run_batch(sys.argv[1], jobs(), run, remote(), 3)
