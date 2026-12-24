"""Run a local front assistant independently of the governance worker. No credentials."""

import argparse
import http.client
import json
import random
import re

from online import ROOT

# isort: split

from provider import RemoteError
from workspace import write

import copies
import pages

MODEL = "qwen2.5-1.5b-local"


def guided(payload):
    """Only syntactically valid tool choices using references visible so far.

    Do not choose the project or role here. Even a preview alias remains a
    possible model choice. The host separately enforces the user request.
    """
    messages = payload["messages"]
    entry = json.loads(messages[1]["content"].split("\n", 1)[1])
    projects = [n[0] for n in entry["站点"]]
    concepts = [entry["可选分类"][0]] if "可选分类" in entry else []
    refs = []
    indexed = "by_use" in messages[0]["content"]
    for m in messages[2:]:
        if m["role"] == "assistant":
            command = json.loads(m["content"])
            for key, choices in [
                ("inspect", projects),
                ("members", concepts),
                ("read", refs),
            ]:
                if command.get(key) in choices:
                    choices.remove(command[key])
            if "by_use" in command:
                indexed = False
        elif m["content"].startswith("{"):
            reply = json.loads(m["content"])
            if "verified" in reply or reply.get("error") in (
                "offline",
                "denied",
                "conflict",
            ):
                return payload
            refs.extend(row[0] for row in reply.get("副本", []))
    options = []
    for tool, values in [
        ("members", concepts),
        ("inspect", projects),
        ("by_use", None),
        ("read", refs),
    ]:
        if (values is None and not indexed) or values == []:
            continue
        field = {"type": "string"} if values is None else {"enum": values}
        options.append(
            {
                "type": "object",
                "properties": {tool: field},
                "required": [tool],
                "additionalProperties": False,
            }
        )
    if not options:
        return payload
    return dict(
        payload,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "visible_choices",
                "strict": True,
                "schema": {"oneOf": options},
            },
        },
    )


def loopback(port, payload):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=90)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        body = response.read(500_000)
        if response.status != 200:
            raise RemoteError("HTTP " + str(response.status))
        return json.loads(body)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise RemoteError(type(e).__name__) from None
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--port", type=int, default=49573)
    parser.add_argument(
        "--group",
        choices=("copies", "pages", "intent", "holdout", "menu", "entry", "gate"),
        default="copies",
    )
    parser.add_argument("--guide", action="store_true")
    args = parser.parse_args()
    if not __debug__ or not re.fullmatch("[a-z0-9-]{1,30}", args.tag):
        parser.error("require a new run name and enabled assertions")
    if args.guide and args.group != "copies":
        parser.error("guide applies to copies")
    folder = ROOT / "evidence" / args.tag
    module = copies if args.group == "copies" else pages
    if args.group in ("entry", "gate"):
        import entry

        module = entry
        jobs = entry.jobs(MODEL, gate=args.group == "gate")
    elif args.group in ("intent", "holdout", "menu"):
        import intent

        module = intent
        jobs = intent.jobs(MODEL, args.group)
    else:
        jobs = module.jobs([MODEL] if args.group == "copies" else [MODEL, "json"])
    rng = random.Random(5539)
    rng.shuffle(jobs)
    folder.mkdir(parents=True, exist_ok=False)
    for index, job in enumerate(jobs):
        if args.guide:
            job["guided"] = True
        row = module.run(
            lambda payload: loopback(
                args.port, guided(payload) if args.guide else payload
            ),
            job,
            str(4000 + index),
        )
        row.update(
            job=job,
            experiment="entry" if args.group == "gate" else args.group,
            index=index,
            local=True,
        )
        write(folder / f"{index:03}.json", row)
        print(index, job["case"], row["status"], row["tools"], flush=True)
        if row["status"].startswith("HTTP "):
            break


if __name__ == "__main__":
    main()
