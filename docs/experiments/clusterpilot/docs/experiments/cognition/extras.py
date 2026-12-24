"""Two independent tasks: extract registrations for a new reader, review a local change."""

import json
import random

from experiment import SEEDS, parse
from provider import RemoteError, chat
from world import PROJECTS, Graph, World, dumps, link


def consult(row, send, model, instruction, data, limit=650):
    try:
        s, u = chat(
            send,
            model,
            [
                {"role": "system", "content": instruction},
                {"role": "user", "content": dumps(data)},
            ],
            limit,
        )
    except RemoteError as err:
        row["status"] = str(err)
        return None
    turn = {"usage": u, "input": data, "action": {}}
    row["turns"].append(turn)
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return None


AUDIT = """你是资源图复核员。现在时刻30。builds 表示持续承担构建职责。根据操作日志、任务轨迹、独立登记判断这条关系。remove 登记代表明确否定，put 代表确认，until 是失效时刻。仅返回 {"decision":"remove"} 或 {"decision":"keep"} 或 {"decision":"unknown"}，分别代表应撤销、确认保留、证据不足。"""
BUILD = """把设备登记和任务记录整理成长期关系。图中对象用原编号。仅输出 JSON {"edges":[[源编号,"关系",目标编号],...]}。可用 has_copy 项目到副本、hosted_on 副本到设备、relay 项目到常设中继、builds 项目到长期构建机。一次任务的角色留在日志，未知不补，禁止编造对象。"""
READ = """你刚接手资源图。只使用可见的图事实，返回官网实际承载设备的编号列表（去重），无法确认用空列表。has_copy 指向副本，hosted_on 指向设备。只输出 {"answer":[数字,...]}。"""


def audit(send, model, w, kind, row):
    expected = {
        "unknown": "unknown",
        "valid": "keep",
        "expired": "unknown",
        "false": "remove",
    }[kind]
    with Graph() as g:
        w.begin(g, "hybrid")
        r = g.query(
            "audit",
            project=w.project["官网"],
            relay=w.host["香港中继"],
            executor=w.host["东京机"],
            registration=kind,
        )
        edges = g.nearby(w.project["官网"])
        assert any(e[1] == "relay" for e in edges)
        assert any(e[1] == "builds" for e in edges) == (kind != "false")
        assert (
            r["after"]["actions"][: len(r["journal"]["actions"])]
            == r["journal"]["actions"]
        )
        assert r["changed"] == (kind == "false")
    row.update(kernel=r, expected=expected)
    res = consult(
        row,
        send,
        model,
        AUDIT,
        {"journal": r["journal"], "observations": r["observations"]},
    )
    if isinstance(res, dict) and res.get("decision") in ("remove", "keep", "unknown"):
        row["turns"][-1]["action"] = {"decision": res["decision"]}
        row.update(status="answer", verified=res["decision"] == expected)


def construct(send, model, w, seed, row):
    rng = random.Random(seed)
    known = {v: k for k, v in w.host.items()}
    vertices = w.devices.copy()
    statements = []
    truth = set()
    for p in PROJECTS[:3]:
        project = w.project[p]
        known[project] = p
        part = w.parts[p]
        for entry in part:
            if entry["type"] == "object":
                vertices.append(entry)
                known[entry["id"]] = entry["name"]
            elif entry["kind"] != "relay":
                truth.add((entry["source"], entry["kind"], entry["target"]))
        slots = [i for i in w.slot if w.slot[i][0] == p]
        for i in slots:
            statements.append(
                f"登记：副本{i}位于设备{w.slot[i][1]}，属于项目{project}。"
            )
        statements.append(
            f"一次任务：项目{project}经{w.host['香港中继']}中继，由{w.host['首尔机']}构建。"
        )
    statements.append(f"常设安排：官网指定设备{w.host['香港中继']}作中继。")
    truth.add((w.project["官网"], "relay", w.host["香港中继"]))
    rng.shuffle(statements)
    row.update(expected=sorted(truth), reader_expected=[w.host["东京机"]])
    res = consult(row, send, model, BUILD, {"对象": known, "材料": statements}, 1600)
    if (
        not isinstance(res, dict)
        or not isinstance(res.get("edges"), list)
        or len(res["edges"]) > 40
    ):
        return
    edges = set()
    rejected = 0
    classes = {v["id"]: v["class"]["entity"] for v in vertices}
    allowed = {
        "has_copy": ("project", "replica"),
        "hosted_on": ("replica", "device"),
        "builds": ("project", "device"),
        "relay": ("project", "device"),
    }
    for e in res["edges"]:
        if (
            type(e) != list
            or len(e) != 3
            or type(e[0]) != int
            or type(e[2]) != int
            or type(e[1]) != str
            or e[1] not in allowed
            or (classes.get(e[0]), classes.get(e[2])) != allowed[e[1]]
        ):
            rejected += 1
        else:
            edges.add(tuple(e))
    row["turns"][0]["action"] = {"edges": sorted(edges)}
    row.update(
        missing=sorted(truth - edges),
        extra=sorted(edges - truth),
        rejected=rejected,
        duplicates=len(res["edges"]) - rejected - len(edges),
    )
    with Graph() as g:
        g.store(vertices + [link(3000 + i, *e) for i, e in enumerate(sorted(edges))])
        local = g.nearby(w.project["官网"])
        copies = sorted({e[2] for e in local if e[1] == "has_copy"})
        context = {
            "官网": w.project["官网"],
            "关系": local,
            "副本附近": {i: g.nearby(i) for i in copies},
        }
        result = consult(row, send, model, READ, context)
        final = parse(dumps(result))
        if "answer" not in final:
            return
        row["turns"][-1]["action"] = final
        row.update(
            status="answer",
            reader_ok=final["answer"] == row["reader_expected"],
            verified=edges == truth
            and not rejected
            and final["answer"] == row["reader_expected"],
        )


def evaluate(send, model, kind, seed):
    row = {
        "model": model,
        "mode": kind,
        "seed": seed,
        "task": "build" if kind == "build" else "audit",
        "verified": False,
        "status": "format",
        "turns": [],
    }
    w = World(seed, "stable")
    if kind == "build":
        construct(send, model, w, seed, row)
    else:
        audit(send, model, w, kind, row)
    return row


def cases(group):
    if group != "extras":
        raise ValueError()
    return evaluate, [
        (kind, s)
        for kind in ("build", "false", "valid", "expired", "unknown")
        for s in SEEDS
    ]
