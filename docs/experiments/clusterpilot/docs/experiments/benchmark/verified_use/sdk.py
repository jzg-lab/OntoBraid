"""Use the project's unmodified SDK smoke client, with fresh identities."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import protocol as p
import resources as r
from fixtures import portable

CLIENT = HERE.parents[1] / "pilot/sdk_check.cjs"
STEPS = (("view", "view"), ("copy-102", "read_copy"), ("release", "read_release"),
         ("release", "read_release"), ("copy-102", "read_copy"))


def run(file, client):
    p.check(not file.exists() and p.sha(client) == p.sha(CLIENT), "archive name or SDK client mismatch")
    scene = p.current_bank()["scenes"]["lab"]
    rows = []
    with r.sandbox() as root, r.sandbox() as cache:
        r.prepare(cache, root, {}, scene, {})
        ws = root / "workspace"
        for index, (scope, action) in enumerate(STEPS):
            label = "sdk-" + str(index)
            before = len(r.receipts(ws))
            key = r.grant(root, label, scope)
            record = json.loads(subprocess.check_output(["node", client, r.BIN, ws, key, action], timeout=30))
            record.update(tasks=r.by_actor(root, label), receipts=r.receipts(ws)[before:])
            rows.append(portable(record))
            r.command("revoke", ws, label)
    p.write(file, dict(at=p.timestamp(), binary=p.sha(r.BIN), product=p.product(), client=p.sha(CLIENT),
                       pin=scene["pin"], rows=rows))


def audit(file):
    data = p.read(file)
    p.check(len(data["rows"]) == len(STEPS) and data["pin"] == p.current_bank()["scenes"]["lab"]["pin"],
            "incomplete SDK run")
    ids = set()
    for i, (row, (_, action)) in enumerate(zip(data["rows"], STEPS)):
        task, = row["tasks"]
        steps = row["trace"]
        end = steps[-1]["reply"]
        p.check(row["client"] == "@modelcontextprotocol/sdk" and row["action"] == action
                and row["status"] == "finished" and end["outcome"] == "completed" and end["reviewed"]
                and task["entry"]["actor"] == "agent-sdk-" + str(i)
                and task["entry"]["task"] == end["task"] and task["verified"] == row["receipts"], "task")
        if action == "view":
            p.check(not row["receipts"] and end["activity"] == "lookup"
                    and steps[-2]["reply"]["decision"]["connected"]["hops"] == 2, "graph lookup")
            continue
        receipt, = row["receipts"]
        usage = steps[1]["reply"]["usage"]
        answer = steps[-2]["reply"]
        p.check(usage["status"] == "matched" and len(usage["examples"]) == int(i >= 3)
                and all(x["tool"] == action for x in usage["examples"]), "method")
        p.check(receipt["task"] == end["task"] and end["activity"] == "verified_read"
                and receipt["registration"]["replica"] == (102 if action == "read_copy" else 101)
                and usage["target"]["name"] == answer["replica"]
                and answer["commit"] == receipt["commit"] == data["pin"] and answer["verified"]
                and answer["request"] == receipt["request"] == steps[-1]["args"]["request"]
                and receipt["request"] not in ids, "receipt")
        ids.add(receipt["request"])
    print("MCP SDK", data["rows"][0]["version"], len(data["rows"]), "tasks,", len(ids), "unique receipts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--client", type=Path, default=CLIENT)
    parser.add_argument("--file", type=Path, default=HERE / "sdk.json.gz")
    args = parser.parse_args()
    if args.collect:
        run(args.file, args.client)
    audit(args.file)
