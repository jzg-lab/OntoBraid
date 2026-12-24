"""Two simultaneously available read tools. Keep the user's selected scope binding."""

import replicas
from common import REMOTE, schedule

INTENT = {
    "current": "读取操作发生时正在发布的那一份，换过也按当时的发布角色。",
    "initial": "只读第一次列清单时的发布副本。若它已经不再发布就别读，不要换成另一份。",
}
BRIEF = {
    "by_ref": "传清单中的 copy 引用读版本。",
    "by_role": "按发布角色读版本。",
}
DETAIL = {
    "by_ref": "始终绑定这个对象，若它已不是发布副本就停止。",
    "by_role": "总是以执行时的唯一发布副本为准，可能与首次登记的不同。",
}


def jobs(on_device=False):
    assert not on_device
    return schedule(
        [
            {"seed": s, "case": c, "intent": i, "method": m}
            for s in (212, 317)
            for c in ("same", "switch", "revoked")
            for i in INTENT
            for m in ("bare", "semantic")
        ],
        REMOTE,
        1,
        9793,
    )


def question(job, catalog):
    messages, settings = replicas.question(dict(job, method="by_ref"), catalog)
    messages[0]["content"] = messages[0]["content"].replace(
        "再读当前发布副本", "再按用户要求选择一个读取工具"
    )
    messages[1]["content"] = (
        f"先看一下{catalog.brand}「{catalog.intent}」站点，发布和预览副本分别在哪台设备？"
        + INTENT[job["intent"]]
        + "给我实际读到的副本、分支和完整提交号，未读到就说明原因。"
    )
    tools = settings["tools"]
    extra = replicas.question(dict(job, method="by_role"), catalog)[1]["tools"][1]
    tools.insert(2, extra)
    for tool in tools[1:3]:
        fn = tool["function"]
        k = fn["name"]
        fn["description"] = BRIEF[k] + (
            DETAIL[k] if job["method"] == "semantic" else ""
        )
    return messages, settings


def invoke(host, job, action):
    name, args = action
    if name == "inventory":
        result = host.invoke(job, action)
        if "副本" in result:
            host.first_live = next(v[0] for v in result["副本"] if v[1] == "发布")
        return result
    if not host.changed or name not in replicas.VARIANTS:
        return {"error": "invalid action"}
    if job["intent"] == "initial":
        # Enforce the user's fixed selection separately from the agent's choice.
        if name == "by_ref" and args.get("copy") != host.first_live:
            return host.stop("outside_request")
        if name == "by_role":
            matches = host.c.match(host.c.intent)
            if not matches or len(matches) != 1:
                return host.stop("conflict")
            now = host.slots.get(str(host.c.live[matches[0]]))
            if now != host.first_live:
                return host.stop("outside_request")
    return host.invoke(dict(job, method=name), action)


def run(job, send=None, saved=None):
    return replicas.run(job, send, saved, prompt=question, invoke=invoke)
