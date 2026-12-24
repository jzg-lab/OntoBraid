"""Controlled harness for testing the small model on the same two-end questions."""

import argparse
import time

import link_trial
from common import (
    LOCAL,
    REMOTE,
    compact,
    fields,
    local,
    measured,
    remote,
    replay_turn,
    run_batch,
    schedule,
    schema,
)
from graph import opened
from link_trial import CAP, LABELS, LIMIT, Tools, goal, workspace
from menu import STRINGS
from worlds import STATES

FREE = ("free", "free-order", "free-hint", "free-both")


def jobs(on_device):
    cells = [
        {"case": case, "method": m}
        for case in LABELS
        for m in ("bound", "staged", "flat")
    ]
    return schedule(cells, (LOCAL,) if on_device else REMOTE, 1, 4712)


def request(question, replies, method, final):
    query = fields({"reverse": {"type": "boolean"}})
    report = fields(
        {
            "state": {"type": "string", "enum": list(STATES)},
            "via": STRINGS,
            "omitted": {"type": "integer"},
        }
    )
    describe = "仅输出 JSON。按本次结果，connected 表示依赖，no_path_in_scope 表示未见，unknown 表示未查完。state 填结论；via 顺序列最后一次的 shown 关系号，空则 []。omitted 填省略跳数，未省略填0。"
    choose = "选从哪端检查已指定的项目对库的依赖。只输出 JSON，reverse 为 false 从项目查或 true 从库反查。若上次未查完请换端。"
    if method in FREE:
        prompt = (
            "在 action 中选择查证（填 reverse）或根据已查结果交卷（填 state、via、omitted）。查证最多四次。"
            + choose
            + describe
        )
        if method in ("free-hint", "free-both") and replies:
            last = replies[-1]
            prompt += (
                f"上次 reverse 为 {compact(last['reverse'])}，返回 {last['decision']}。"
            )
            prompt += (
                "现在可以交卷，请只填 state、via、omitted。"
                if final
                else "可以改从另一端查询，请换 reverse 的值。"
            )
        options = (
            [report, query]
            if method in ("free-order", "free-both")
            else [query, report]
        )
        form = fields({"action": {"anyOf": options}})
    elif final:
        prompt = describe
        form = report
    else:
        prompt = choose
        if replies and method == "hint":
            last = compact(replies[-1]["reverse"])
            prompt += f"上次 reverse 是 {last}，查不完，请选另一个值。"
        form = query
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": question + compact(replies)},
    ], schema(form)


def run(job, send=None, saved=None):
    if job["method"] == "bound":
        return link_trial.run(job, send, saved)
    g, s, t = workspace(job["case"])
    question = goal(s, t)[1]["content"]
    turns = []
    status = "limit"
    replies = []
    with opened(g) as k:
        method = job["method"]
        tool = Tools(k, s, t, "staged" if method == "staged" else "flat")
        started = time.monotonic()
        for i in range(CAP + 1):
            final = bool(replies) and (
                replies[-1]["decision"] != "unknown"
                or i == CAP
                or len({q["reverse"] for q in replies}) > 1
            )
            history, settings = request(question, replies, method, final)
            if saved is not None:
                turn = replay_turn(saved, i, history, settings, LIMIT)
            else:
                turn = measured(send, job["model"], history, settings, LIMIT)
                if "action" in turn:
                    obj = turn["action"]
                    if method in FREE:
                        obj = obj["action"] if set(obj) == {"action"} else None
                        if not isinstance(obj, dict):
                            turn["error"] = "format"
                        elif set(obj) != {"reverse"}:
                            turn["action"] = {"report": obj}
                        else:
                            turn["action"] = {"ask": [["dependency_route", obj]]}
                        if "error" in turn:
                            turn.pop("action")
                    else:
                        turn["action"] = (
                            {"report": obj}
                            if final
                            else {"ask": [["dependency_route", obj]]}
                        )
            turns.append(turn)
            if "error" in turn:
                status = turn["error"]
                break
            if "report" in turn["action"]:
                assert final or method in FREE
                status = "answer"
                break
            if len(replies) >= CAP:
                break
            action = turn["action"]["ask"][0]
            answer = tool.call(action)
            responses = [answer]
            follow = None
            if method == "switch" and answer.get("decision") == "unknown":
                assert not replies
                follow = ["dependency_route", {"reverse": not action[1]["reverse"]}]
                responses.append(tool.call(follow))
            if saved is None:
                turn["reply"] = responses
                if follow:
                    turn["host_followup"] = follow
            else:
                assert turn["reply"] == responses
                assert turn.get("host_followup") == follow
            if "error" in answer:
                status = "format"
                break
            replies.append({**answer, "reverse": action[1]["reverse"]})
            if follow:
                replies.append({**responses[1], **follow[1]})
        ms = round(1000 * (time.monotonic() - started))
        if saved is not None:
            assert len(saved["turns"]) == len(turns) and saved["status"] == status
            assert saved["reads"] == tool.reads and saved["scans"] == tool.scans
        return {
            "turns": turns,
            "status": status,
            "reads": tool.reads,
            "scans": tool.scans,
            "ms": ms,
        }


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
