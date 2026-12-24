"""Normalize a native function exchange without interpreting any resource evidence."""

import json

import routing
from host import CAP, HOPS, SCOPES, TOOLS, compact, messages, width
from release import FIELDS, MENU, MODES, RESULTS, prompt
from sources import CASES

# isort: split
from pages import response_type

STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def fields(properties, required=None):
    return {
        "type": "object",
        "properties": properties,
        "required": required or list(properties),
        "additionalProperties": False,
    }


def function(name, description, parameters):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


def functions(method):
    if method in MODES:
        utils = [function(k, MENU[k], fields({k: STRING})) for k in MODES[method]]
        entry = fields(
            {
                k: (
                    {"type": "string", "enum": list(RESULTS)}
                    if k == "result"
                    else STRING
                )
                for k in FIELDS
            }
        )
        return utils + [
            function(
                "report",
                "提交最终答案，answer 仅含一行。",
                fields({"answer": {"type": "array", "items": entry}}),
            )
        ]
    out = []
    for op in SCOPES[method]:
        parameters = {op: STRING}
        needed = [op]
        if op in ("log", "change"):
            parameters["project"] = STRING
        if op == "walk":
            parameters["direction"] = {
                "type": "string",
                "enum": ["incoming", "outgoing"],
            }
            needed.append("direction")
        if method in routing.SEPARATE:
            definition = routing.DESCRIPTIONS[op]
            if op == "graph" and method == "rule":
                definition += routing.COPY_RULE
        else:
            definition = routing.HINT[op] if method in routing.METHODS else TOOLS[op]
        out.append(function(op, definition, fields(parameters, needed)))
    entry = fields(
        {
            "project": STRING,
            "via": STRINGS,
            "state": {"type": "string", "enum": ["在用", "已迁", "未知"]},
            "proof": STRINGS,
        }
    )
    out.append(
        function(
            "report",
            "提交最终答案。每项目一行。outside 指可见登记以外。",
            fields({"answer": {"type": "array", "items": entry}, "outside": STRING}),
        )
    )
    return out


def initial(job):
    if job.get("guided"):
        from guided import start

        return start(job)
    if job.get("version"):
        return prompt(job)
    method = job["method"]
    if method in routing.SEPARATE:
        return routing.goal(job, CAP)
    history = messages(CASES[job["case"]], method)
    if job.get("native"):
        rules = (
            history[0]["content"]
            .split("返回按请求顺序。", 1)[1]
            .split("最终直接输出", 1)[0]
        )
        history[0]["content"] = (
            "你是刚接入的只读资源助手。独立查证，只根据本任务工具实际返回作答。"
            f"每轮最多调用 {width(method)} 次查询，整个任务最多 {CAP} 次查询。库名用用户指定的准确名称。"
            + rules
            + "最后单独调用 report 提交你的答案。via 从项目到库依次列完整关系引用。每个项目一次，"
            "查完无项目用空数组。outside 填未知，表示可见登记以外无法确认。"
        )
        if method in HOPS:
            history[0]["content"] = history[0]["content"].replace(
                "graph 是登记反查，",
                "near 是单次查询返回。请从库出发自己沿入边逐层核实。每个可达的非项目节点均需展开，遇到项目即为起点。",
            )
        if job.get("routing"):
            extra, history[1]["content"] = routing.instructions(job)
            history[0]["content"] += "\n" + extra
    return history


def options(job):
    if not job.get("native"):
        return {"response_format": {"type": "json_object"}}
    tools = functions(job["method"])
    if job.get("argument") == "named":
        tools[0] = function(
            "collect",
            MENU["collect"].replace("参数 collect", "参数 site_purpose"),
            fields(
                {
                    "site_purpose": {
                        "type": "string",
                        "description": "用户指定的站点用途短名。不填品牌、版本角色或发布单号。",
                    }
                }
            ),
        )
    return {
        "tools": tools,
        "parallel_tool_calls": width(job["method"]) > 1,
        "tool_choice": "required",
    }


def decode(calls, method, named=False):
    if not calls:
        return None, "no_calls"
    actions = []
    received = set()
    try:
        for call in calls:
            if call["type"] != "function" or not call["id"] or call["id"] in received:
                return None, "invalid_call"
            received.add(call["id"])
            fn = call["function"]
            name = fn["name"]
            data = json.loads(fn["arguments"])
            if not isinstance(data, dict):
                return None, "invalid_arguments"
            if name == "report":
                if len(calls) != 1 or "answer" not in data:
                    return None, "invalid_report"
                return data, "report"
            if named:
                if name != "collect" or set(data) != {"site_purpose"}:
                    return None, "invalid_arguments"
                data = {"collect": data["site_purpose"]}
            if (
                name not in (MODES if method in MODES else SCOPES)[method]
                or name not in data
            ):
                return None, "invalid_function"
            actions.append(data)
    except (KeyError, TypeError, ValueError, RecursionError):
        return None, "invalid_call"
    return {"ask": actions}, "functions"


def exchange(send, payload, turn, job):
    params = options(job)
    if job.get("guided"):
        from guided import PICK, schema

        params = schema(job, payload["messages"][0]["content"].startswith(PICK))
    result = send(dict(payload, **params))
    if not job.get("native"):
        turn["format"] = response_type(result)
        return result
    try:
        message = result["choices"][0]["message"]
        obj, turn["format"] = decode(
            message.get("tool_calls"), job["method"], job.get("argument") == "named"
        )
    except (KeyError, AttributeError, IndexError, TypeError):
        turn["format"] = "schema"
        return result
    # Reuse the existing metering reader. No free text can stand in for a call.
    return dict(result, choices=[{"message": {"content": compact(obj)}}])


def extend(history, job, obj, answers):
    if job.get("guided"):
        from guided import finish

        history[:] = finish(job, answers[0])
        return
    if not job.get("native"):
        history.extend(
            [
                {"role": "assistant", "content": compact(obj)},
                {"role": "user", "content": compact(answers)},
            ]
        )
        return
    # Stateless requests use consistent, task-local IDs on both sides of each pair.
    calls = []
    follow = []
    for i, (action, out) in enumerate(zip(obj["ask"], answers)):
        available = MODES if job.get("version") else SCOPES
        op = next(k for k in action if k in available[job["method"]])
        if job.get("argument") == "named":
            action = {"site_purpose": action[op]}
        ref = f"call_{len(history)}_{i}"
        calls.append(
            {
                "id": ref,
                "type": "function",
                "function": {"name": op, "arguments": compact(action)},
            }
        )
        follow.append({"role": "tool", "tool_call_id": ref, "content": compact(out)})
    history.append({"role": "assistant", "content": None, "tool_calls": calls})
    history.extend(follow)
