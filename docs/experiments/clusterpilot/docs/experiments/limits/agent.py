"""Fresh tool-using sessions. No answer key, retries, continuations or text logs."""

import argparse
import json
import time
from functools import partial

from common import compact, measured, remote, replay_turn, run_batch
from design import jobs
from fixtures import generate, shape
from graph import opened
from host import Host
from menu import goal, menu


def extract(message):
    calls = message.get("tool_calls")
    if not calls:
        return None
    received = set()
    actions = []
    for call in calls:
        if call["type"] != "function" or not call["id"] or call["id"] in received:
            return None
        received.add(call["id"])
        fn = call["function"]
        name = fn["name"]
        args = json.loads(fn["arguments"])
        if not isinstance(args, dict) or not isinstance(name, str):
            return None
        if name == "report":
            return {"report": args} if len(calls) == 1 else None
        actions.append([name, args])
    return {"ask": actions}


def extend(history, actions, results):
    bundle = []
    replies = []
    for n, ((name, args), reply) in enumerate(zip(actions, results)):
        ref = f"call_{len(history)}_{n}"
        bundle.append(
            {
                "type": "function",
                "id": ref,
                "function": {"name": name, "arguments": compact(args)},
            }
        )
        replies.append({"role": "tool", "tool_call_id": ref, "content": compact(reply)})
    history.append({"role": "assistant", "content": None, "tool_calls": bundle})
    history.extend(replies)


def play(job, k, root, ledgers, send=None, saved=None):
    host = Host(k, job, root, ledgers)
    history = goal(job, host.root)
    settings = menu(job)
    status = "limit"
    turns = []
    start = time.monotonic()
    for i in range(job["cap"] + 1):
        if saved is None:
            turn = measured(
                send, job["model"], history, settings, job["limit"], extract
            )
        else:
            turn = replay_turn(saved, i, history, settings, job["limit"])
        turns.append(turn)
        if "error" in turn:
            status = turn["error"]
            break
        obj = turn["action"]
        if "report" in obj:
            status = "answer"
            break
        actions = obj.get("ask")
        if not actions or len(actions) > job["batch"]:
            status = "format"
            break
        if len(actions) + host.calls > job["cap"]:
            break
        then = time.monotonic()
        results = host.batch(actions)
        if saved is None:
            turn.update(reply=results, tool_us=round(1e6 * (time.monotonic() - then)))
        else:
            assert results == turn["reply"]
        if host.fail:
            status = host.fail
            break
        extend(history, actions, results)
    attempt = {
        "turns": turns,
        "host": host.record(),
        "status": status,
        "ms": round(1000 * (time.monotonic() - start)),
    }
    if saved is not None:
        assert len(turns) == len(saved["turns"])
        assert status == saved["status"] and saved["host"] == attempt["host"]
    return attempt


def run(job, send=None, saved=None):
    if "read_timeout" in job and saved is None:
        send = partial(send, read_timeout=job["read_timeout"])
    g, r, ledgers = generate(shape(job["axis"], job["size"], job["seed"]))
    with opened(g) as k:
        return play(job, k, r, ledgers, send, saved)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan")
    parser.add_argument("tag")
    args = parser.parse_args()
    run_batch(args.tag, jobs(args.plan), run, remote(), 3)
