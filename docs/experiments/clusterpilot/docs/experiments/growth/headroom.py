"""Pair first generations with identical tool menus, prompts and references.
Only the 1,536-token arm can call MCP. Readers use the original 450-token setup.
"""
import hashlib
import time

from handoff import CASES, LOCAL, WRITE, agent_trial, native, run, send

SHORT, LONG = 450, 1536


def signature(payload):
    return hashlib.sha256(agent_trial.compact(payload).encode()).hexdigest()


def agent(port, client, question, role):
    if role != "writer":
        return native(port, client, question, role)

    slot = [WRITE + text for text, _ in CASES.values()].index(question)
    order = [SHORT, LONG] if slot % 2 == 0 else [LONG, SHORT]
    control, turns = {}, []

    def request(payload):
        assert payload["max_tokens"] == SHORT
        first = not turns
        if first:
            # The two calls share the exact same input other than max_tokens.
            control.update(order=order, messages=list(payload["messages"]), dispatched=False)
        for limit in order if first else [LONG]:
            data = dict(payload, max_tokens=limit)
            stamp = time.monotonic()
            result = send(port, data)
            took = round((time.monotonic()-stamp)*1000)
            choice = result["choices"][0]
            meta = dict(input_sha256=signature(data), max_tokens=limit, ms=took)
            if limit == SHORT:
                control.update(**meta, finish_reason=choice["finish_reason"],
                    usage={k:v for k,v in result["usage"].items() if k.endswith("_tokens")},
                    proposals=[t["function"] for t in choice["message"].get("tool_calls",[])])
            else:
                turns.append(meta)
                output = result
        return output

    row = agent_trial.conversation(client, question, LOCAL, request, "overview")
    for measured, meta in zip(row["turns"], turns):
        measured.update(meta)
    row["first_only_control"] = control
    return row


def check(row):
    control = row["first_only_control"]
    assert not control["dispatched"] and sorted(control["order"]) == [SHORT,LONG]
    assert control["messages"][-1] == {"role":"user","content":row["question"]}
    base = dict(model=LOCAL,temperature=0,messages=control["messages"],**agent_trial.native(row["tools"]))
    for limit, turn in ((SHORT,control),(LONG,row["turns"][0])):
        assert limit == turn["max_tokens"]
        assert turn["input_sha256"] == signature(dict(base, max_tokens=limit))
        assert turn["usage"]["completion_tokens"] <= limit
    assert all(t["max_tokens"] == LONG for t in row["turns"])
    assert not any(t["verified"] for t in row["tasks"])
    return control["finish_reason"], row["turns"][0]["finish_reason"]


if __name__ == "__main__":
    run(__file__, agent, "headroom")
