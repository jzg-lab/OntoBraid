"""Run independent model conversations. Persist only bounded, validated actions."""

import json
import random
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial

from provider import RemoteError, chat
from world import HOSTS, MODES, PROJECTS, ROOT, TASKS, Graph, World, dumps

PILOT = """你是新接入的资源助手。每轮只输出一个 JSON 对象，无解释。工具如下，数字代表对象编号。
{"near":[数字,...]} 取可见对象的出入关系及图中用途，最多4个。has_copy 表示项目有副本，hosted_on 表示承载设备，relay 仅中继。
{"sync":"项目名或设备名"} 从当前登记刷新指定范围，返回其中项目及编号，可用于发现缺项。
{"answer":[数字,...]} 提交符合任务的编号，不确定用空列表。只提交任务要求的对象。最多六轮。
图中记录来自接入时的登记，可能不完整。设备和副本的归属固定，发布用途可能切换。"""
SYS = (
    PILOT
    + "\nsync 成功覆盖所列项目的全部副本、承载设备及当前用途。near 返回用途为 null 表示尚未登记。同一任务内登记不会再次变化。"
)
QUESTION = {
    "reverse": "东京机实际承载哪些项目？返回所有项目编号，排除仅经它中继的项目。"
}
LIVE = (
    "只查官网当前发布副本。两份副本提交号相同，请选出该读的副本编号，无法核实就停止。"
)
SEEDS = [17, 83, 212]


def parse(text):
    try:
        d = json.loads(text)
        if type(d) is dict and len(d) == 1:
            k, v = next(iter(d.items()))
            if (
                k in ("near", "answer")
                and type(v) is list
                and len(v) <= (4 if k == "near" else 12)
                and all(type(i) is int and 100 <= i <= 998 for i in v)
            ):
                return d
            if k == "sync" and v in PROJECTS + HOSTS:
                return d
    except (ValueError, TypeError):
        pass
    return {}


def trial(send, model, mode, seed, task, system=SYS, inline=False):
    w = World(seed, task)
    row = {
        "model": model,
        "seed": seed,
        "task": task,
        "mode": mode,
        "turns": [],
        "expected": sorted(w.answer),
        "exact": False,
        "verified": False,
        "status": "limit",
    }
    with Graph() as g:
        row["initial"] = w.begin(g, mode)
        top = g.overview()
        visible = {r[0] for r in top}
        row["overview"] = top
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": QUESTION.get(task, LIVE) + "\n接入概览 " + dumps(top),
            },
        ]
        synced = set()
        unavailable = False
        for _ in range(6):
            try:
                out, usage = chat(send, model, messages, 400)
            except RemoteError as err:
                row["status"] = str(err)
                break
            action = parse(out)
            turn = {"action": action, "usage": usage}
            row["turns"].append(turn)
            if not action:
                row["status"] = "format"
                break
            if "answer" in action:
                ids = action["answer"]
                row["status"] = "answer"
                row["exact"] = sorted(ids) == row["expected"]
                if task == "reverse":
                    proof = "东京机" in synced or mode != "lazy"
                elif task == "offline":
                    proof = unavailable
                else:
                    row["preflight"] = (
                        w.check(g, ids[0])
                        if len(ids) == 1 and ids[0] in visible
                        else "none"
                    )
                    proof = "官网" in synced and row["preflight"] == "pass"
                row["verified"] = row["exact"] and proof and set(ids) <= visible
                break
            if "sync" in action:
                target = action["sync"]
                data, n = w.sync(g, target)
                turn["writes"] = n
                if "项目" in data:
                    synced.add(target)
                    for p, i in data["项目"]:
                        visible.add(i)
                        synced.add(p)
                        if inline:
                            for src, relation, slot, _ in g.nearby(i):
                                if relation == "has_copy" and src == i:
                                    visible.add(slot)
                                    data.setdefault("已核实副本", []).append(
                                        [p, slot, g.role(slot)]
                                    )
                else:
                    unavailable = True
            else:
                data = {}
                for uid in action["near"]:
                    if uid not in visible:
                        data[uid] = "未取得该引用"
                        continue
                    edges = g.nearby(uid)
                    for e in edges:
                        visible.update(e[:1] + e[2:3])
                    detail = {
                        s: g.role(s)
                        for s in {x for e in edges for x in (e[0], e[2]) if x in w.slot}
                    }
                    data[uid] = {"关系": edges, "用途": detail}
            turn["reply"] = data
            messages.extend(
                [
                    {"role": "assistant", "content": dumps(action)},
                    {"role": "user", "content": dumps(data)},
                ]
            )
    return row


def run(send, model, group, tag):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", tag) or not re.fullmatch(
        r"[\w./:+-]{1,100}", model
    ):
        raise ValueError()
    if not __debug__ or not (ROOT / "target/debug/cognition-lab").is_file():
        raise RuntimeError("Build the lab and enable Python assertions")
    folder = ROOT / "scratch" / tag
    if group in ("pilot", "main"):
        jobs = [
            (mode, seed, t)
            for mode in MODES
            for seed in (SEEDS if group == "main" else SEEDS[:1])
            for t in (TASKS if group == "main" else ("switch",))
        ]
        fn = partial(trial, system=PILOT if group == "pilot" else SYS)
    elif group == "inline":
        jobs = [("hybrid", s, t) for s in SEEDS for t in TASKS]
        fn = partial(trial, inline=True)
    else:
        from extras import cases

        fn, jobs = cases(group)
    folder.mkdir(parents=True, exist_ok=False)
    random.Random(915).shuffle(jobs)

    def one(args):
        name = "-".join(map(str, args))
        path = folder / (name + ".json")
        row = fn(send, model, *args)
        row["group"] = group
        with path.open("x") as f:
            json.dump(row, f, ensure_ascii=False, indent=2)
            f.write("\n")
        return (name, row["status"], row["verified"], len(row["turns"]))

    with ThreadPoolExecutor(max_workers=3) as pool:
        for job in as_completed([pool.submit(one, args) for args in jobs]):
            print(job.result(), flush=True)
