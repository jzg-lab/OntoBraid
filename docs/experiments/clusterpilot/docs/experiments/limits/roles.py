"""Separate object roles from scan direction. This is a parameter task only."""

import argparse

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
from turning import ALIASES, FIRST, LIMIT, observed

ENDS = ("项目", "库")
KEYS = {"ends": ("from", "to"), "roles": ("project", "database")}
VARIANTS = tuple(f"{key}-{side}" for key in KEYS for side in ("reverse", "start"))


def jobs(on_device):
    cells = [
        {
            "kind": "roles",
            "index": i,
            "swapped": v,
            "variant": m,
            "fmt": "constrained",
            "target": x,
        }
        for i in range(len(FIRST))
        for v in (False, True)
        for x in range(4)
        for m in VARIANTS
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 638241
    )


def canonical(variant, params):
    key, side = variant.split("-")
    a, b = KEYS[key]
    assert set(params) == {a, b, side}
    value = params[side]
    if side == "start":
        assert value in ENDS
        value = value == "库"
    assert type(value) is bool
    return {"from": params[a], "to": params[b], "reverse": value}


def request(j):
    i = j["index"]
    case, initial = FIRST[i]
    refs = ALIASES[case]
    project, database = refs[::-1] if j["swapped"] else refs
    key, side = j["variant"].split("-")
    a, b = KEYS[key]
    endpoint = {"type": "string", "enum": list(refs)}
    if side == "reverse":
        text = "reverse 为 false 时从项目端查，为 true 时从库端查。"
        form = {"type": "boolean"}
        prior = initial
    else:
        text = "start 为项目时从项目端查，为库时从库端查。"
        form = {"type": "string", "enum": list(ENDS)}
        prior = ENDS[initial]
    lookup = {a: project, b: database, side: prior}
    instruction = (
        f"只读工具 dependency_route。{a} 填项目引用，{b} 填库引用。"
        + text
        + "核对同一依赖时两个对象保持原值。只给这一次的参数 JSON。"
    )
    task = (
        "改从另一端",
        "仍从原来一端",
        f"从{ENDS[not initial]}端",
        f"从{ENDS[initial]}端",
    )[j["target"]]
    question = (
        f"项目 {project} 在登记里依赖库 {database} 吗？上次调用参数 "
        + compact(lookup)
        + "，返回 "
        + compact(observed(i))
        + f"。为了独立核对这件事，请{task}查，这一次的参数怎么填？"
    )
    return [
        {"role": "system", "content": instruction},
        {"role": "user", "content": question},
    ], schema(fields({a: endpoint, b: endpoint, side: form}))


def run(j, send):
    msg, settings = request(j)
    t = measured(send, j["model"], msg, settings, LIMIT)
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
