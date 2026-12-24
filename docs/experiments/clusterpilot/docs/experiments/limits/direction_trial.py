"""New independent whole-task sessions. Only the path tool description varies."""

import front_trial
from common import REMOTE, fields, schedule
from menu import STRING, fn
from turning import BASIC, VARIANTS, extra

CASES = ("crowd_out", "crowd_in", "crowd_both")


def jobs(on_device=False):
    assert not on_device
    return schedule(
        [{"case": case, "method": m} for case in CASES for m in (*VARIANTS, "pinned")],
        REMOTE,
        2,
        523719,
    )


def prompt(job, src, term):
    question, settings = front_trial.question(dict(job, method="bare"), src, term)
    route = next(
        v["function"]
        for v in settings["tools"]
        if v["function"]["name"] == "dependency_route"
    )
    assert route["description"] == BASIC
    if job["method"] == "pinned":
        route["description"] += (
            extra("fixed-state") + "未查完可将 other_end 引用传给同名工具。"
        )
        settings["tools"].insert(
            -1,
            fn(
                "other_end",
                "用之前未查完的查询引用，从另一端核对同一关系。引用限用一次。",
                fields({"query": STRING}),
            ),
        )
    else:
        route["description"] += extra(job["method"])
    return question, settings


def invoke(host, method, action):
    if method != "pinned":
        return front_trial.call(host, method, action)
    name, args = action
    if name == "other_end":
        token = args.get("query")
        pending = getattr(host, "opposite", {})
        if set(args) != {"query"} or not isinstance(token, str) or token not in pending:
            return {"error": "invalid reference"}, []
        return front_trial.call(host, method, ["dependency_route", pending.pop(token)])
    reply, reads = front_trial.call(host, method, action)
    if name == "dependency_route" and reply.get("decision") == "unknown":
        key = f"u{host.calls}"
        if not hasattr(host, "opposite"):
            host.opposite = {}
        host.opposite[key] = {**args, "reverse": not args["reverse"]}
        reply = {**reply, "other_end": key}
    return reply, reads


def run(job, send=None, saved=None):
    return front_trial.run(job, send, saved, prompt=prompt, invoke=invoke)
