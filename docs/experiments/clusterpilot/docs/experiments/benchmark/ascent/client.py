"""Model I/O for the experiment. No answer file, credential, tool or DB in this module."""

from __future__ import annotations
from pathlib import Path
import json
import re
import sys
import time
import socket
from gateway import send, MODELS, RemoteError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import protocol as p
from src.usage import UsageEvent


def shape(spec):
    fields = {
        k: dict(type="string", **({"enum": v} if v else {})) for k, v in spec.items()
    }
    return dict(
        type="json_schema",
        json_schema={
            "name": "decision",
            "strict": True,
            "schema": dict(
                type="object",
                additionalProperties=False,
                properties=fields,
                required=list(fields),
            ),
        },
    )


def call(
    agent, messages, spec, role="sql", limit=1300, model=0, temp=0, thinking=False
):
    payload = dict(
        model=MODELS[model],
        temperature=temp,
        max_tokens=limit,
        messages=messages,
        thinking={"type": "enabled" if thinking else "disabled"},
        response_format=shape(spec),
    )
    turn = dict(role=role, model=model, request=p.fingerprint(payload))
    agent.row["turns"].append(turn)
    start = time.monotonic()
    try:
        resp = send(payload)
        if resp.get("model") != MODELS[model]:
            turn["error"] = "model"
            return None
        usage = resp.get("usage") or {}
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            if type(usage.get(k)) == int:
                turn[k] = usage[k]
        choice = resp["choices"][0]
        if choice["finish_reason"] != "stop":
            turn["error"] = "incomplete"
            return None
        raw = choice["message"]["content"].strip()
        ans = json.loads(raw, object_pairs_hook=p._unique)
        if (
            not isinstance(ans, dict)
            or set(ans) != set(spec)
            or not all(
                isinstance(ans[k], str)
                and (not v or ans[k] in v)
                and len(ans[k]) <= 6400
                for k, v in spec.items()
            )
        ):
            raise ValueError("invalid")
        turn["response"] = p.fingerprint(ans)
        return ans
    except RemoteError as e:
        msg = str(e)
        turn["error"] = (
            msg if re.fullmatch(r"HTTP [0-9]{3}|[A-Za-z]{1,35}", msg) else "remote"
        )
    except (
        OSError,
        socket.timeout,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
    ) as e:
        turn["error"] = type(e).__name__
    finally:
        turn["ms"] = round(1000 * (time.monotonic() - start))
        agent.record_usage_event(
            UsageEvent(
                call_type=role,
                model=MODELS[model],
                input_tokens=turn.get("prompt_tokens"),
                output_tokens=turn.get("completion_tokens"),
                total_tokens=turn.get("total_tokens"),
            )
        )
    return None


SQL = {"action": ["scalar", "inspect"], "content": None}


def query(agent, instructions, prior, errors, **kwargs):
    messages = [
        dict(role="system", content=instructions),
        dict(role="user", content=prior),
    ] + errors
    result = call(agent, messages, SQL, **kwargs)
    if not result and agent.remaining() > 24:
        result = call(agent, messages, SQL, **kwargs)
    return result
