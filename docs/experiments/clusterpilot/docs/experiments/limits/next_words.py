"""Matched one-step follow-up. Takes only previously observed tool messages."""

import argparse
from itertools import product

from common import LOCAL, compact, digest, local, measured, read, schedule
from next_read import FOLDER, GROUPS, LIMIT, play, request

TAILS = ("只告诉我结论。", "", "请核实后再答，证据还不够就继续查。")
TRANSLATE = {
    "connected": "已证实依赖",
    "no_path_in_scope": "可见范围查完未见",
    "unknown": "未查完",
}
STEPS = ("正查", "反查", "项目逐页", "库逐页", "查项目副本")


def jobs():
    sizes = [(0, True), (4, False), (4, True), (5, False), (5, True)]
    cells = [
        {
            "group": i,
            "linked": k,
            "reversed": back,
            "tail": tail,
            "translated": zh,
            "menu": menu,
        }
        for (i, k), back, tail, zh, menu in product(
            sizes, (False, True), range(3), (False, True), ("labels", "codes", "stage")
        )
    ]
    return schedule(cells, (LOCAL,), 3, 50297)


def material():
    rows = read(FOLDER / "local.jsonl")
    return {
        (j["group"], j["linked"], j["reversed"]): r
        for r in rows
        if (j := r["job"])["method"] == "hint" and j["repeat"] == 0
    }


def prompt(j, materials):
    prior = materials[j["group"], j["linked"], j["reversed"]]
    items = prior["log"][:3]
    term = items[0][1]["exact"]
    history = [[label, dict(reply)] for label, _, reply, _ in items]
    params = items[1][1]
    msg, setting = request(
        params["from"], params["to"], term, prior["job"], history, STEPS, 5, 8
    )
    assert digest([msg, setting, LIMIT]) == prior["turns"][0]["input"]
    return display(j, history, msg, setting)


def display(j, history, msg, setting):
    text = msg[-1]["content"].replace(TAILS[0], TAILS[j["tail"]])
    if j["translated"]:
        shown = [[label, dict(reply)] for label, reply in history]
        for _, v in shown[1:]:
            if "decision" in v:
                v["中文"] = TRANSLATE[v["decision"]]
        assert compact(history) in text
        text = text.replace(compact(history), compact(shown))
    field = setting["response_format"]["json_schema"]["schema"]["properties"]["选择"]
    labels = field["enum"]
    table = {s: s for s in labels}
    if j["menu"] == "codes":
        table = dict(zip("ABCDEFGHIJK", labels))
        assert len(table) == len(labels)
        field["enum"] = list(table)
        text = text.replace(compact(labels), "选择对应字母。" + compact(table))
    elif j["menu"] == "stage":
        order = ["继续查", "交卷"]
        if j["reversed"]:
            order.reverse()
        table = {s: s for s in order}
        field["enum"] = order
        text = text.replace(compact(labels), compact(order))
        msg[0]["content"] = msg[0]["content"].replace(
            "从可选项中选下一步或直接回答。", "只选现在继续查还是交卷。"
        )
    msg[-1]["content"] = text
    return msg, setting, table


def followup_jobs():
    return schedule(
        [
            {
                "group": i,
                "linked": linked,
                "method": method,
                "reversed": back,
                "tail": 2,
                "translated": True,
                "menu": menu,
            }
            for i, linked, method, back, menu in product(
                range(len(GROUPS)),
                (True, False),
                ("hint", "new"),
                (False, True),
                ("labels", "codes"),
            )
        ],
        (LOCAL,),
        3,
        7081,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--multi", action="store_true")
    parser.add_argument("--output")
    args = parser.parse_args()
    if not args.output:
        args.output = "multi" if args.multi else "wording"
    if not args.local or not __debug__ or not args.output.isalnum():
        raise SystemExit(
            "Choose --local and a fresh alphanumeric name with assertions enabled."
        )
    tasks = followup_jobs() if args.multi else jobs()
    inputs = {} if args.multi else material()
    with (FOLDER / (args.output + ".jsonl")).open("x") as stream:
        for n, j in enumerate(tasks):
            if args.multi:
                row = {"job": j, "n": n, **play(j, send=local, display=display)}
                status = row["status"]
            else:
                msg, settings, _ = prompt(j, inputs)
                turn = measured(local, LOCAL, msg, settings, LIMIT)
                status = turn.get("error", "answer")
                row = {"job": j, "n": n, "turns": [turn], "status": status}
            stream.write(compact(row) + "\n")
            stream.flush()
            if n % 48 == 0 or n + 1 == len(tasks):
                print(n + 1, status, flush=True)
            if status not in ("answer", "limit", "length", "format"):
                raise SystemExit("Local service error. Retaining the failed request.")
