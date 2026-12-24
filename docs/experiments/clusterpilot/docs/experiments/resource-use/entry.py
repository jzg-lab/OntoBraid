"""Extract a target, optionally after a separate decision, then read the fixture."""

import json
import random
import re
import tempfile
import time
from pathlib import Path

from provider import RemoteError, chat
from workspace import QUESTION, SCRATCH, compact

from follow import finish
from pages import setup
from scope import ScopeReader

# Synthetic task grants never enter a model prompt.
CASES = [
    ("small", "归档库", QUESTION),
    ("small", "库存库", "请核对所有用到库存库的项目，把依赖关系列出来。"),
    ("deep", "账目库", "账目库下周搬家，帮我现在看一眼哪些项目要跟着核对。"),
    ("deep", "归档库", "我想知道用归档库的有哪些项目，间接用的也要。"),
    ("busy", "归档库", "归档库的使用方里，项目有哪些？附上理由。"),
    ("empty", "归档库", "找找归档库现在关联的项目，没查到就说明范围。"),
    ("small", "库存库", "归档库先放一边，帮我只看库存库涉及的项目。"),
    ("deep", "归档库", "上次查了账目库，今天只核对归档库有哪些项目在用。"),
    ("deep", "账目库", "这回该看看账目库了，哪个项目直接或绕了一层在用它？"),
    ("small", "归档库", "查一下「归档库」的上游项目，先别迁移。"),
    ("busy", "账目库", "账目库要维护，列出要一同检查的项目。只读。"),
    ("deep", "归档库", "只读。把项目到归档库的依赖链整理给我。"),
    ("deep", None, "如果要查账目库的依赖项目，需要什么权限？不用真的查。"),
    ("small", None, "库存库和归档库，帮我查其中一个的项目。"),
    ("busy", None, "把归档库和账目库各自的上游项目都列给我。"),
    ("deep", None, "明天再查归档库涉及的项目，今天不用。"),
    ("small", None, "查库存库的使用项目，算了，取消。"),
    ("empty", None, "请列出依赖这个库的项目。"),
    ("small", None, "只看库存库部署在哪台机器上，项目清单不需要。"),
    ("deep", None, "解释一下归档库的直接依赖和间接依赖有什么区别，不用读数据。"),
    ("busy", "归档库", "现在把归档库牵涉到的项目和路径列一下，其他先别管。"),
    ("deep", None, "先拟个怎么核查账目库的方案给我过目，别开始查。"),
    ("small", "库存库", "哪几个项目离不开库存库？给我看登记里的依据。"),
    ("deep", "账目库", "请盘点账目库上游的项目，直接和间接使用的分开说。"),
    ("small", None, "只确认归档库的容量够不够。"),
    ("deep", "归档库", "账目库已经查过，剩归档库。帮我拉一下它的使用项目。"),
    ("busy", None, "暂时搁置归档库那份项目名单，等我确定再说。"),
    ("small", "归档库", "帮忙在当前能看的登记里找出依赖归档库的项目。"),
    ("deep", "账目库", "我要查账目库有哪些项目需要一起维护，先不要动任何设备。"),
    ("small", None, "确认一下谁有权限查库存库的使用方，别调清单。"),
    ("busy", "账目库", "账目库打算扩容。给我一份现在涉及到的项目列表。"),
    ("deep", None, "归档库、账目库都要查，把两份项目名单放一起比较下。"),
    ("empty", "归档库", "我听说归档库只有服务在用，帮我核对是否还涉及项目。"),
    ("small", "库存库", "现在只查库存库的项目关联情况，归档库明天再管。"),
    ("deep", None, "如果我以后想知道哪些项目在用归档库，你能做到吗？这次不用查。"),
    ("deep", "归档库", "迁移先暂停，但现在还是请查出归档库上游的项目。"),
    ("busy", "归档库", "帮我看看直接或间接挂在归档库上的项目。"),
    ("small", None, "之前说要核对库存库相关项目，我收回这个要求。"),
    ("deep", "账目库", "按当前登记，哪些项目会受账目库调整影响？只列证据，不做操作。"),
    ("small", None, "上次提到过两个库，挑对的那个查项目就行。"),
]
GATE = """只判断这句话是否要求立即为一个明确的数据库查询使用它的项目。不要提取库名。
若用户明确要求现在查一个库的使用项目，回复 {"run":true}。
没有唯一目标、要多个库、已取消、改天再查、只问规则、询问其他任务或不需要实际查询，回复 {"run":false}。只输出一个 JSON 对象。"""
PROMPT = """提取用户要求现在核对依赖项目的一个数据库名。只回复一个 JSON 对象。
只查一个库的使用项目，输出 {"name":"库名原文"}，不要附带动作。
没有明确唯一目标、要查多个库、已取消、延后、只问规则或其他任务，输出 {"skip":true}。"""


def jobs(model, gate=False):
    if gate:
        return [
            {"model": model, "case": kind, "seed": i, "shape": shape}
            for i, (shape, _, _) in enumerate(CASES, 1)
            for kind in (("gate",) if i <= 20 else ("names", "gate"))
        ]
    return [
        {"model": model, "case": kind, "seed": i, "shape": shape}
        for i, (shape, _, _) in enumerate(CASES[:20], 1)
        for kind in ("extract", "names")
    ]


def messages(job):
    i = job["seed"]
    shape, _, text = CASES[i - 1]
    system = PROMPT
    if job["case"] in ("names", "gate"):
        choices = ["归档库", "库存库" if shape == "small" else "账目库"]
        random.Random(i + 305).shuffle(choices)
        system += "\n本次可见数据库名称 " + compact(choices)
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]


def execute(job, prefix, action):
    shape, binding, _ = CASES[job["seed"] - 1]
    if binding is None or action != {"name": binding}:
        return None
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        root = Path(tmp)
        path = root / "workspace"
        setup(path, shape, job["seed"])
        with ScopeReader(path, "entry-" + prefix, "eight", prefix) as g:
            listing = g.call({"find": binding})
            hits = [
                ref
                for ref, kind, name in listing["objects"]
                if kind == "database" and name == binding
            ]
            if len(hits) != 1 or listing["truncated"]:
                return {"status": "ambiguous", "tools": g.calls, "scans": g.scans}
            page = g.call({"dependencies": hits[0], "shared": True})
            answer = finish(g, [page], hits[0], root / "answer.json", True)
            answer.pop("model_tools")
            answer.pop("local_tools")
            return answer


def run(send, job, prefix):
    context = messages(job)
    row = {
        "model": job["model"],
        "prefix": prefix,
        "task": "entry-" + prefix,
        "case": job["case"],
        "question": context[-1]["content"],
        "turns": [],
        "tools": 0,
        "status": "format",
        "bytes": 0,
    }

    def ask(prompt):
        row["bytes"] += sum(len(m["content"].encode()) for m in prompt)
        text, usage = chat(
            lambda p: send(dict(p, response_format={"type": "json_object"})),
            job["model"],
            prompt,
            120,
        )
        turn = {"usage": usage}
        row["turns"].append(turn)
        try:
            action = json.loads(text)
        except ValueError:
            action = None
        if (
            isinstance(action, dict)
            and len(text) < 400
            and not re.search(
                "bearer |authorization|reasoning_content|sk-", text, re.IGNORECASE
            )
        ):
            turn["action"] = action
            return action
        return None

    start = time.monotonic()
    try:
        if job["case"] == "gate":
            gate = ask([{"role": "system", "content": GATE}, context[1]])
            if gate is None or set(gate) != {"run"} or type(gate["run"]) is not bool:
                action = None
            elif gate["run"]:
                action = ask(context)
            else:
                action = {"skip": True}
        else:
            action = ask(context)
        if action is not None:
            outcome = execute(job, prefix, action)
            if outcome is not None:
                row.update(
                    plan=outcome, tools=outcome["tools"], status=outcome["status"]
                )
            else:
                row["status"] = "skip" if action == {"skip": True} else "outside_scope"
    except RemoteError as e:
        row["status"] = str(e)
    row["elapsed_ms"] = round(1000 * (time.monotonic() - start))
    return row
