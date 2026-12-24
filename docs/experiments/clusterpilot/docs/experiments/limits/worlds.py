"""Separate classification links from resource dependencies on real kernel replies."""

import argparse
from collections import deque
from functools import cache

from common import (
    LOCAL,
    REMOTE,
    compact,
    fields,
    local,
    measured,
    remote,
    run_batch,
    schedule,
    schema,
)
from graph import opened
from menu import IS_DEP
from pair import pair_graph
from projection import paths

CASES = (
    "plain",
    "cycle",
    "host",
    "dual",
    "hidden",
    "expired",
    "reverse",
    "gap",
    "relay",
    "concept",
    "member",
    "capped",
)
DISPLAY = ("local", "dependencies", "chain")
STATES = ("依赖", "未见", "未查完")
LIMIT = 256


def fixture(case, seed):
    base = "gap" if case in ("concept", "member") else case
    g, src, dst = pair_graph(12 if case == "capped" else 4, 1, 1, base, seed)

    def node(kind):
        k = len(g["nodes"]) + 1
        g["nodes"].append([k, kind, "档案"])
        return k

    def edge(a, kind, b):
        g["edges"].append([len(g["edges"]) + 1, a, kind, b, None])

    if case in ("dual", "concept"):
        common = node("@concept")
        tag = node("@concept")
        edge(src, "concept_of", common)
        edge(dst, "concept_of", common)
        edge(dst, "concept_of", tag)
        edge(common, {"related": "同类"}, tag)
    if case in ("dual", "member"):
        group = node("@group")
        edge(group, "member", src)
        edge(group, "member", dst)
    if case == "host":
        # The second link of the chain goes from a replica to its host.
        device = g["edges"][1][3]
        g["edges"][1][2] = "hosted_on"
        for item in g["nodes"]:
            if item[0] == device:
                item[1] = "device"
    return g, src, dst


def material(k, src, dst, view, capped):
    objects = {}
    links = {}
    page_count = 0

    def add(a):
        nonlocal page_count
        page_count += 1
        assert "error" not in a and not a["unknown"]
        for key, kind, title in a["nodes"]:
            if isinstance(kind, dict):
                kind = kind["entity"]
            objects[key] = [f"n{key}", kind, title]
        for key, u, kind, v in a["links"]:
            links[key] = [f"e{key}", f"n{u}", kind, f"n{v}"]

    if view == "local":
        seen = {src, dst}
        frontier = deque([src, dst])
        while frontier:
            obj = frontier.popleft()
            for outgoing in (True, False):
                a, _ = k.query(obj, hop=True, outgoing=outgoing)
                add(a)
                assert not a["truncated"]
                for key, _, _ in a["nodes"]:
                    if key not in seen:
                        seen.add(key)
                        frontier.append(key)
                if capped:
                    break
            if capped:
                break
        done = not frontier
    else:
        a, _ = k.query(src, width=2 if capped else 128, outgoing=True)
        add(a)
        done = not a["truncated"]
    refs = list(links.values())
    nodes = list(objects.values())
    if view == "chain":
        found = paths(f"n{dst}", nodes, refs)
        route = next((p for key, _, p in found if key == f"n{src}"), [])
        refs = [links[int(e[1:])] for e in route]
        active = {u for _, u, _, _ in refs} | {v for _, _, _, v in refs}
        nodes = [item for item in nodes if item[0] in active]
    return {"nodes": nodes, "links": refs, "truncated": not done}, page_count


@cache
def prepared(index, target, variant):
    case = CASES[index]
    g, src, dst = fixture(case, (17, 53)[target])
    with opened(g) as k:
        reply, reads = material(k, src, dst, variant, case == "capped")
    return src, dst, reply, reads


def jobs(on_device):
    cells = [
        {
            "index": i,
            "target": s,
            "kind": "worlds",
            "variant": v,
            "swapped": False,
            "fmt": "constrained",
        }
        for i in range(len(CASES))
        for s in (0, 1)
        for v in DISPLAY
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 875
    )


def request(j):
    v = j["variant"]
    src, dst, reply, _ = prepared(j["index"], j["target"], v)
    label = {
        "local": "两端局部登记",
        "dependencies": "从项目正查的依赖登记",
        "chain": "程序从项目正查到目标的路径",
    }[v]
    system = (
        "只读核对可见登记。"
        + IS_DEP.replace("反查。", "从项目正查。")
        + "判断从项目到库是否有依赖。只沿上述三种关系的起点到终点。共享概念、同组、relay 都不算。"
        "只输出 JSON。若有路，state 填依赖，via 按顺序列一条完整关系号路径。无路且 truncated 为假填未见，没找到且 truncated 为真填未查完，后两种 via 为空数组。"
        "nodes 为 [对象号,类型,名称]，links 为 [关系号,起点,关系,终点]。"
    )
    user = f"项目 n{src} 依赖库 n{dst} 吗？{label}如下。" + compact(reply)
    form = fields(
        {
            "state": {"type": "string", "enum": list(STATES)},
            "via": {"type": "array", "items": {"type": "string"}},
        }
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ], schema(form)


def run(job, send):
    msg, settings = request(job)
    t = measured(send, job["model"], msg, settings, LIMIT)
    return {"turns": [t], "status": t.get("error", "answer")}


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
