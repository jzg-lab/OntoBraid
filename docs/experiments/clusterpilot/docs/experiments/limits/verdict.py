"""Can an assistant communicate an actual route decision faithfully?"""

import argparse
from functools import cache

from common import (
    DESCRIPTIONS,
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
from host import convert
from routes import ask
from worlds import CASES, STATES, fixture

SITUATIONS = (*CASES, "crop", "crop_host")
VIEWS = ("raw", "only", "separate", "ids")
LIMIT = 256


def jobs(on_device):
    cells = [
        {
            "kind": "verdict",
            "index": i,
            "target": s,
            "swapped": rev,
            "variant": v,
            "fmt": "constrained",
        }
        for i in range(len(SITUATIONS))
        for s in (0, 1)
        for rev in (False, True)
        for v in VIEWS
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 7114
    )


def dataset(i, s):
    case = SITUATIONS[i]
    base = {"crop": "plain", "crop_host": "host"}.get(case, case)
    return fixture(base, (17, 53)[s])


@cache
def query(i, s, reverse):
    g, src, dst = dataset(i, s)
    name = SITUATIONS[i]
    with opened(g) as k:
        a, _ = ask(
            k,
            src,
            dst,
            reverse,
            2 if name == "capped" else 256,
            2 if name.startswith("crop") else 8,
        )
    return src, dst, a


def project(a, src, dst, view):
    nodes, edges = convert(a)
    value = {"decision": a["decision"], "truncated": a["truncated"]}
    if view == "ids":
        return {**value, "shown": [row[0] for row in edges]}
    if view == "separate":
        value["query"] = [f"n{src}", f"n{dst}"]
    value["nodes"] = nodes if edges or view == "raw" else []
    value["links"] = edges
    return value


def request(j):
    src, dst, a = query(j["index"], j["target"], j["swapped"])
    value = project(a, src, dst, j["variant"])
    system = (
        DESCRIPTIONS["dependency_route"]
        + "只读转述本次查证。decision 为 connected 填依赖，为 no_path_in_scope 填未见，为 unknown 填未查完。"
        "仅输出 JSON。state 填上述结论，via 按返回顺序只列实际展示的关系号，空则 []。omitted 填省略的跳数，没有省略填 0。"
        "links 为 [关系号,源,关系,目标]，shown 直接列展示的关系号。"
    )
    user = f"项目 n{src} 依赖库 n{dst} 吗？" + compact(value)
    form = fields(
        {
            "state": {"type": "string", "enum": list(STATES)},
            "via": {"type": "array", "items": {"type": "string"}},
            "omitted": {"type": "integer"},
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
