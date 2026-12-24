"""Effects of putting one or many real, equally necessary judgments in a prompt."""

import argparse
from functools import cache

from bundle_trial import OBS, RULE, Grouped, fixture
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
from isolate import STATES

LIMIT = 256


@cache
def material():
    j = {
        "axis": "projects",
        "size": 24,
        "seed": 24,
        "change": "none",
        "method": "given",
    }
    g, root, ledgers, _ = fixture(j)
    with opened(g) as k:
        view = Grouped(k, j, root, ledgers)
        return view.query(view.host.root)["groups"]


def selection(j):
    items = material()
    return [items[i % len(items)] for i in range(j["index"], j["index"] + j["target"])]


def jobs(on_device):
    cells = [
        {
            "kind": "signatures",
            "variant": f"{n}-{style}",
            "index": first,
            "target": n,
            "swapped": False,
            "fmt": "constrained",
        }
        for n in (1, 2, 3, 6)
        for first in range(6)
        for style in ("base", "hint")
    ]
    return schedule(
        cells, (LOCAL,) if on_device else REMOTE, 3 if on_device else 1, 9921
    )


def request(j):
    sel = selection(j)
    prompt = OBS + RULE + "按给出的组号分别填状态，只输出 JSON。"
    if j["variant"].endswith("hint"):
        prompt += "同日既有在用事件又有完成切走时保留未知。空集合也填未知。"
    msg = [
        {"role": "system", "content": prompt},
        {
            "role": "user",
            "content": "这些组现在还用不用图册库？" + compact({"groups": sel}),
        },
    ]
    form = fields({r[0]: {"type": "string", "enum": STATES} for r in sel})
    return msg, schema(form)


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
