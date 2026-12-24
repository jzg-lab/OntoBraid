"""Holdout on new registrations with a true opposite-direction dependency."""

import json
from contextlib import contextmanager

import front_trial
from common import REMOTE, ROOT, fields, schedule
from menu import STRING, fn

CANDIDATE = json.loads((ROOT / "candidate-text.json").read_text())
PROJECT = "译稿"
CASES = (
    "straight",
    "chain5",
    "opposite",
    "transit",
    "namesake",
    "substring",
    "out_yes",
    "in_yes",
    "both_yes",
    "out_no",
    "in_no",
    "both_no",
)
METHODS = ("previous", "clarified", "focus")


def jobs(on_device=False):
    assert not on_device
    return schedule(
        [{"case": c, "method": m} for c in CASES for m in METHODS], REMOTE, 1, 904377
    )


def materials(case):
    assert case in CASES
    nodes = []
    edges = []

    def add(kind, name):
        identifier = 101 + len(nodes)
        nodes.append((identifier, kind, name))
        return identifier

    def link(a, b, kind="requires"):
        edges.append((201 + len(edges), a, kind, b))

    term = ("青禾-07", "松江102", "墨河3")[CASES.index(case) % 3]
    src = add("project", PROJECT)
    add("service", term)
    link(src, add("database", term + "0"))
    link(src, add("database", term + "-上月"))
    if case == "substring":
        return nodes, edges, term
    dst = add("database", term)
    if case == "namesake":
        link(src, dst)
        link(add("database", term), src)
    elif case == "straight":
        link(src, dst)
    elif case == "transit":
        link(src, dst, "relay")
    elif case == "opposite":
        link(dst, src)
    else:
        if case != "chain5":
            link(dst, src)
        # Make the decisive edge occur after the busy side's scan cap.
        if case.startswith(("out_", "both_")):
            for n in range(18):
                link(src, add("service", f"无关索引{n}"))
        if case.startswith(("in_", "both_")):
            for n in range(18):
                link(add("service", f"无关索引{n + 20}"), dst)
        replica = add("replica", "编辑副本")
        device = add("device", "排版机")
        server = add("service", "缓存")
        proxy = add("service", "网关")
        link(src, replica, "has_copy")
        link(replica, device, "hosted_on")
        link(device, server, "relay" if case.endswith("_no") else "requires")
        link(server, proxy)
        link(proxy, dst)
    return nodes, edges, term


@contextmanager
def session(case):
    with front_trial.session(
        case, source=materials, project=PROJECT, prefix="v"
    ) as view:
        host, selection, _ = view
        host.selected_project = selection["objects"][0][0]
        yield view


def prompt(j, src, term):
    messages, options = front_trial.question(dict(j, method="resolve"), src, term)
    messages[1]["content"] = messages[1]["content"].replace("画册", PROJECT)
    tools = options["tools"]
    tools[0] = fn(
        "resolve_name",
        "本次按完整库名查数据库。自动续页，每页扣一次读取。objects 每行是 [引用,类型,名称]。"
        + CANDIDATE["resolve_name"],
        fields({"term": STRING}),
    )
    route = tools[1]["function"]
    if j["method"] == "clarified":
        route["description"] = route["description"].replace(
            front_trial.TEXT["dependency_route"], CANDIDATE["dependency_route"]
        )
    if j["method"] == "focus":
        desc = (
            CANDIDATE["dependency_route"]
            .replace("from 是否沿", "用户已选项目是否沿")
            .replace("依赖 to。", "依赖 database。")
            .replace(
                "只切换 reverse，from 和 to 保持原值。",
                "只切换 start，database 保持原值。",
            )
        )
        tools[1] = fn(
            "project_route",
            "decision 为查询判断，shown 为已展示关系号。" + desc,
            fields(
                {
                    "database": STRING,
                    "start": {"type": "string", "enum": ["项目", "库"]},
                }
            ),
        )
    return messages, options


def invoke(host, method, action):
    name, args = action
    if name == "resolve_name":
        return front_trial.call(host, "resolve", ["search", args])
    if method == "focus":
        if (
            name != "project_route"
            or set(args) != {"database", "start"}
            or args.get("start") not in ("项目", "库")
        ):
            return {"error": "invalid action"}, []
        request = {
            "from": host.selected_project,
            "to": args["database"],
            "reverse": args["start"] == "库",
        }
        return front_trial.call(host, "resolve", ["dependency_route", request])
    if name != "dependency_route":
        return {"error": "invalid action"}, []
    return front_trial.call(host, "resolve", action)


def run(job, send=None, saved=None):
    return front_trial.run(
        job, send, saved, prompt=prompt, invoke=invoke, open_view=session
    )
