"""Bind tool arguments to returned handles, without consulting a fixture or an answer key."""
import json


def options(tools, trace, question):
    nodes, links, cursors = {}, set(), set()
    request, changed = None, False
    for call in trace:
        data = call["reply"]
        if data.get("references_expired"):
            nodes.clear()
            links.clear()
            cursors.clear()
        for node in data.get("objects", []):
            nodes[node["ref"]] = node
        links.update(link["ref"] for link in data.get("links", []))
        if data.get("next"):
            cursors.add(data["next"])
        cursors.discard(call["args"].get("cursor"))
        if data.get("verified"):
            request = data["request"]
        if data.get("written"):
            changed = True

    def seen(*types):
        return [k for k, o in nodes.items() if o["type"] in types]

    def enums(items):
        return {"type": "string", "enum": list(items)}

    def action(name, fields):
        return {"type": "object", "additionalProperties": False,
                "properties": {"tool": {"const": name}, **fields},
                "required": ["tool"] + list(fields)}

    refs = dict(object=list(nodes), owner=seen("person", "group"), project=seen("project"),
                dependency=seen("database"), device=seen("device"), copy=seen("replica"),
                link=sorted(links), cursor=sorted(cursors))
    refs["from"] = refs["to"] = list(nodes)
    choices, descriptions = [], []
    for spec in tools:
        name = spec["name"]
        if name == "finish":
            choices.append(action(name, {"outcome": {"const": "incomplete"}}))
            fields = {"outcome": {"const": "complete"}}
            if request:
                fields["request"] = {"const": request}
            choices.append(action(name, fields))
        elif name.startswith("read_") and request or name.startswith(("assign_", "record_")) and changed:
            continue
        else:
            schema = spec["inputSchema"]
            fields = {}
            for k, prop in schema["properties"].items():
                if k in refs:
                    if not refs[k] and k not in schema["required"]:
                        continue
                    fields[k] = enums(refs[k])
                elif prop["type"] == "boolean":
                    fields[k] = {"type": "boolean"}
                elif k in schema["required"]:
                    fields[k] = {key: val for key, val in prop.items() if key in ("type", "enum")}
            if any(not v.get("enum", True) for v in fields.values()):
                continue
            choices.append(action(name, fields))
            if "dependency" in fields:
                choices.append(action(name, {k: v for k, v in fields.items() if k != "dependency"}))
        descriptions.append(name + "(" + ",".join(spec["inputSchema"]["properties"]) + ") " + spec["description"])
    instruction = ("选择下一步工具。只返回一个 JSON，tool 是工具名，其他字段填参数。"
                   "按用户请求取证，已做完请选 finish，一步没有查明可继续，勿重复相同操作。"
                   "固定副本没出现在概览时，可用 resolve_name 查 replica。\n" +
                   "\n".join(descriptions) + "\n用户原问题：" + question)
    fmt = {"type": "json_schema", "json_schema": {"name": "select_tool", "strict": True,
                                                 "schema": {"oneOf": choices}}}
    return instruction, fmt


def parse(message):
    item = json.loads(message.get("content") or "")
    return item.pop("tool"), item
