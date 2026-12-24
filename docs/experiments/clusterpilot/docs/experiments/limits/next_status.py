"""Compare preservation of connected, no_path_in_scope and unknown."""

import argparse
from itertools import product

import next_result
from common import LOCAL, compact, fields, local, measured, schedule, schema
from next_read import FOLDER, GROUPS, LIMIT

SAMPLES = (*GROUPS, (18, 18, 3, 8), (31, 31, 3, 8), (15, 15, 8, 8), (23, 23, 8, 8))
TAGS = {
    "brief": next_result.LABELS,
    "distinct": ("确认依赖", "范围内已排除", "证据不足"),
    "copy": ("connected", "no_path_in_scope", "unknown"),
}


def jobs():
    return schedule(
        [
            {
                "group": idx,
                "linked": linked,
                "reversed": back,
                "format": fmt,
                "truncated": flag,
                "method": "decision",
            }
            for idx, linked, back, fmt, flag in product(
                range(len(SAMPLES)), (True, False), (False, True), TAGS, (False, True)
            )
        ],
        (LOCAL,),
        3,
        98401,
    )


def material():
    records = {}
    for i in range(len(SAMPLES)):
        for linked in (True, False):
            j = {"group": i, "linked": linked, "reversed": False, "method": "decision"}
            r = next_result.run(j, preflight=True, groups=SAMPLES)
            records[i, linked] = r
    return records


def prompt(j, records):
    asset = records[j["group"], j["linked"]]
    log = asset["log"]
    term = log[0][1]["exact"]
    src = asset["selection"]["objects"][0][0]
    dst = log[0][2]["objects"][0][0]
    result = dict(asset["result"])
    if j["truncated"]:
        result["truncated"] = result["decision"] == "unknown"
    msg, _ = next_result.prompt(j, src, dst, term, log, result)
    keys = TAGS[j["format"]]
    system = msg[0]["content"]
    if j["format"] == "distinct":
        system = system.replace(
            "connected 已证实依赖，no_path_in_scope 可见范围查完未见，unknown 未查完。",
            "connected 确认依赖，no_path_in_scope 范围内已排除，unknown 证据不足。",
        )
    if j["format"] == "copy":
        system = system.replace("选一个结论。", "请原样填入 decision 的英文值。")
    if j["truncated"]:
        system += "truncated 为 true 表示尚未查完，不能排除。"
    msg[0]["content"] = system
    values = list(keys)
    if j["reversed"]:
        values.reverse()
    msg[-1]["content"] = (
        msg[-1]["content"].split("可选项：")[0] + "可选项：" + compact(values)
    )
    return msg, schema(fields({"结论": {"type": "string", "enum": values}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--output", default="statuses")
    args = parser.parse_args()
    if not args.local or not __debug__ or not args.output.isalnum():
        raise SystemExit(
            "Choose --local and a fresh alphanumeric name with assertions enabled."
        )
    inputs = material()
    with (FOLDER / (args.output + ".jsonl")).open("x") as output:
        for n, j in enumerate(jobs()):
            msg, setting = prompt(j, inputs)
            turn = measured(local, LOCAL, msg, setting, LIMIT)
            status = turn.get("error", "answer")
            row = {
                "n": n,
                "job": j,
                "turns": [turn],
                "status": status,
                "result": inputs[j["group"], j["linked"]]["result"],
            }
            output.write(compact(row) + "\n")
            output.flush()
            if n % 60 == 0 or n == 863:
                print(n + 1, status, flush=True)
            if status not in ("answer", "format", "length"):
                raise SystemExit("Local service error. Retaining the failed request.")
