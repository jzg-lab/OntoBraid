"""Independent, local one-step controls for status and menu presentation."""

import argparse
import json
from itertools import product

import fresh
import next_status
from common import LOCAL, ROOT, compact, local, measured, read, schedule
from front_pages import material
from front_trial import session
from next_read import FOLDER, LIMIT

DIRECT = (
    (2, 3, False, "绢帛07"),
    (9, 11, True, "河畔数据"),
    (26, 5, True, "档案309"),
    (6, 20, False, "北岭-07"),
    (26, 5, False, "杜鹃21"),
    (6, 20, True, "山川账册"),
    (30, 17, True, "账本-58"),
    (20, 27, False, "芦苇9"),
)
TIP = "truncated 为 true 表示尚未查完，不能排除。"
OUTPUT = ROOT / "controls"
SCENES = ((17, 1, 8), (125, 1, 8), (30, 1, 8), (17, 5, 9), (65, 5, 9))
MODES = ("field", "order")


def jobs(mode):
    if mode == "order":
        return schedule(
            [
                {"scene": i, "letters": x, "actions": y}
                for i, (_, _, size) in enumerate(SCENES)
                for x, y in product(range(size), repeat=2)
            ],
            (LOCAL,),
            3,
            24034,
        )
    cells = []
    for source, groups in (("result", next_status.SAMPLES), ("direct", DIRECT)):
        variants = list(product(("brief",), (False, True), (False, True)))
        if source == "direct":
            variants.append(("distinct", False, False))
        for i, linked, back, (fmt, flag, tip) in product(
            range(len(groups)), (True, False), (False, True), variants
        ):
            cells.append(
                {
                    "source": source,
                    "group": i,
                    "linked": linked,
                    "reversed": back,
                    "format": fmt,
                    "truncated": flag,
                    "tip": tip,
                    "method": "decision",
                }
            )
    return schedule(cells, (LOCAL,), 3, 25034)


def fixture(case):
    group, linked = case
    a, b, _, term = DIRECT[group]
    objects, edges, orig = material((a, b, linked))
    return [(i, k, n.replace(orig, term)) for i, k, n in objects], edges, term


def direct(group, linked):
    with session(
        (group, linked), source=fixture, project=fresh.PROJECT, prefix="x" + str(group)
    ) as (r, selected, term):
        src = selected["objects"][0][0]
        query = {"exact": term, "entity": "database"}
        found = r.call(query)
        assert not found["truncated"] and len(found["objects"]) == 1
        dst = found["objects"][0][0]
        route = {"from": src, "to": dst, "reverse": DIRECT[group][2]}
        result = r.call(route)
        assert "error" not in result and r.calls == 3
        return {
            "selection": selected,
            "log": [["核对库名", query, found], ["两点", route, result]],
            "result": result,
            "objects": list(r.objects.items()),
            "links": list(r.links.items()),
        }


def prepare(mode):
    if mode == "field":
        return {
            "result": next_status.material(),
            "direct": {
                (i, b): direct(i, b)
                for i, b in product(range(len(DIRECT)), (True, False))
            },
        }
    from show import inspect_input

    rows = {v["n"]: v for v in read(FOLDER / "multi.jsonl")}
    return [inspect_input("next-multi", rows[n], k) for n, k, _ in SCENES]


def present(j, inputs):
    source = inputs[j["source"]]
    key = (j["group"], j["linked"])
    item = source[key]
    result = dict(item["result"])
    if not j["truncated"]:
        result.pop("truncated", None)
    msg, setting = next_status.prompt(j, {key: {**item, "result": result}})
    if j["truncated"] != j["tip"]:
        s = msg[0]["content"]
        msg[0]["content"] = s + TIP if j["tip"] else s.removesuffix(TIP)
    assert (TIP in msg[0]["content"]) == j["tip"]
    assert ('"truncated":' in msg[-1]["content"]) == j["truncated"]
    return msg, setting


def rotate(a, n):
    return a[n:] + a[:n]


def reorder(j, inputs):
    source = inputs[j["scene"]]
    msg = [dict(m) for m in source["messages"]]
    sep = "选择对应字母。"
    body, text = msg[-1]["content"].rsplit(sep, 1)
    mapping = json.loads(text)
    letters = rotate(list(mapping), j["letters"])
    actions = rotate(list(mapping.values()), j["actions"])
    table = dict(zip(letters, actions))
    assert len(table) == len(set(actions)) == SCENES[j["scene"]][2]
    msg[-1]["content"] = body + sep + compact(table)
    return msg, source["settings"], table


def prompt(mode, j, inputs):
    return present(j, inputs) if mode == "field" else reorder(j, inputs)[:2]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("--local", action="store_true")
    cli.add_argument("--output")
    args = cli.parse_args()
    tag = args.output or args.mode
    if not args.local or not tag.isalnum() or not __debug__:
        raise SystemExit(
            "Specify --local and a fresh alphanumeric name, with assertions enabled."
        )
    plan = jobs(args.mode)
    inputs = prepare(args.mode)
    OUTPUT.mkdir(exist_ok=True)
    with (OUTPUT / (tag + ".jsonl")).open("x") as f:
        for n, j in enumerate(plan):
            msg, setting = prompt(args.mode, j, inputs)
            turn = measured(local, LOCAL, msg, setting, LIMIT)
            status = turn.get("error", "answer")
            f.write(
                compact({"n": n, "job": j, "turns": [turn], "status": status}) + "\n"
            )
            f.flush()
            if not (n + 1) % 120 or n + 1 == len(plan):
                print(tag, n + 1, len(plan), status, flush=True)
            if status not in ("answer", "length", "format"):
                raise SystemExit("Local service error. Retaining failed request.")
