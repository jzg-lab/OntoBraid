"""Two distinct live queries. Compare filling route arguments with naming a prior request."""

import argparse
from functools import cache

import link_trial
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
from turning import ALIASES, FIRST, LIMIT, extra

TAGS = ("q17", "q71")


def jobs(on_device):
    cells = [
        {
            "kind": "redirect",
            "index": i,
            "swapped": v,
            "variant": m,
            "fmt": "constrained",
            "target": x,
        }
        for i in range(len(FIRST))
        for v in (False, True)
        for x in range(4)
        for m in ("args", "query")
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 14763
    )


def workspace(index):
    name, rev = FIRST[index]
    g, s, t = link_trial.workspace(name)
    noise, u, v = link_trial.workspace("crowd_both")
    offset = len(g["nodes"])
    e = len(g["edges"])
    g["nodes"].extend([n + offset, kind, title] for n, kind, title in noise["nodes"])
    g["edges"].extend(
        [n + e, a + offset, kind, b + offset, until]
        for n, a, kind, b, until in noise["edges"]
    )
    return g, ((s, t, rev), (u + offset, v + offset, not rev))


@cache
def observed(i):
    g, pairs = workspace(i)
    replies = []
    with opened(g) as k:
        for s, t, rev in pairs:
            h = link_trial.Tools(k, s, t, "route")
            output = h.call(
                ["dependency_route", {"from": f"n{s}", "to": f"n{t}", "reverse": rev}]
            )
            assert output["decision"] == "unknown" and output["truncated"]
            replies.append(output)
    return replies


def records(j):
    first = j["index"]
    case, rev = FIRST[first]
    aliases = ALIASES[case]
    s, t = aliases[::-1] if j["swapped"] else aliases
    targets = ((s, t, rev), ("nx4", "nx8", not rev))
    position, swap = divmod(j["target"], 2)
    rows = []
    for idx, (a, b, r) in enumerate(targets):
        rows.append(
            {
                "query": TAGS[idx ^ swap],
                "args": {"from": a, "to": b, "reverse": r},
                "result": observed(first)[idx],
            }
        )
    return rows[::-1] if position else rows


def request(j):
    case, _ = FIRST[j["index"]]
    names = ALIASES[case]
    s, t = names[::-1] if j["swapped"] else names
    prior = records(j)
    text = (
        f"我想知道项目 {s} 在登记里依赖库 {t} 吗？请把这次没查完的查询换到另一端再查。之前有两个查询。"
        + compact(prior)
    )
    instructions = "你是只读助手。只给下一次核对的参数 JSON。"
    if j["variant"] == "args":
        desc = extra("fixed-state")
        ref = {"type": "string", "enum": [*names, "nx4", "nx8"]}
        form = fields({"from": ref, "to": ref, "reverse": {"type": "boolean"}})
    else:
        desc = "只给出要换起查端的原查询引用 query，工具会保留两个对象并从另一端核对。"
        form = fields({"query": {"type": "string", "enum": list(TAGS)}})
    return [
        {"role": "system", "content": instructions + desc},
        {"role": "user", "content": text},
    ], schema(form)


def run(j, send):
    messages, settings = request(j)
    t = measured(send, j["model"], messages, settings, LIMIT)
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
