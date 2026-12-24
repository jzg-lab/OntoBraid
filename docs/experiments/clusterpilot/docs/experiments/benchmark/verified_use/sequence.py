"""Isolated, sequential handoffs using new local assistants and real Git checkouts.
No past answers, test identifiers or score data are passed to a model.
"""
from pathlib import Path
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import protocol as p
import resources as r
from fixtures import portable

PLAN = p.read(HERE / "plan.json")
SCENES = {k: p.current_bank()["scenes"][k] for k in PLAN["arms"]}


def sample(root, scene, port, index):
    name = "reader-" + str(index)
    ws = root / "workspace"
    before = r.catalog(ws)
    copy = before["release"]
    git = root / str(copy)
    record = dict(project=scene["project"], actor="agent-" + name, release=copy,
                  name=next(x["name"] for x in before["slots"] if x["registration"]["replica"] == copy),
                  version=before["release_version"], git=r.git(git, "rev-parse", "HEAD"),
                  branch=r.git(git, "branch", "--show-current"), turns=[], prompts=[])
    prior = len(r.receipts(ws))

    def choose(prompt, menu):
        record["prompts"].append(prompt)
        return r.local_model(port, r.LOCAL, prompt, menu)

    with r.connect(root, name, "release") as c:
        question = f'请读「{scene["project"]}」当前发布副本的 Git 版本，给我提交号和请求编号。'
        record["answer"] = r.assist(c, question, choose, record["turns"])
        record["trace"] = c.trace
    record["tasks"] = r.by_actor(root, name)
    record["receipts"] = r.receipts(ws)[prior:]
    return portable(record)


def run(file):
    p.check(not file.exists(), "use a fresh archive name")
    data = dict(start=p.timestamp(), plan=p.fingerprint(PLAN), scenes=SCENES,
                model=r.LOCAL, weights=p.sha(r.MODEL), server=p.sha(r.SERVER), binary=p.sha(r.BIN),
                product=p.product(), facts=p.sha(p.ROOT / "scripts/resource_facts.py"),
                driver=p.sha(Path(__file__)), runs={})
    with r.local_server(True) as port:
        for label, scene in SCENES.items():
            initial = scene["release"]
            other = 101 if initial == 102 else 102
            with r.sandbox() as root, r.sandbox() as cache:
                r.prepare(cache, root, {}, scene, {})
                rows = data["runs"][label] = []
                for index, _ in enumerate(PLAN["rounds"]):
                    if index == 1:
                        r.git(root / str(initial), "commit", "-q", "--allow-empty", "-m", "next revision")
                    if index in (2, 3):
                        r.command("switch", root / "workspace", other if index == 2 else initial)
                    rows.append(sample(root, scene, port, index))
    data["end"] = p.timestamp()
    p.write(file, data)


def audit(file):
    data = p.read(file)
    p.check(data["plan"] == p.fingerprint(PLAN) and data["scenes"] == SCENES
            and data["model"] == PLAN["model"] and set(data["runs"]) == set(SCENES), "plan")
    for label, rows in data["runs"].items():
        p.check(len(rows) == len(PLAN["rounds"]), "missing handoff")
        scene = SCENES[label]
        withheld, identities, requests = set(), set(), set()
        for i, (x, expected) in enumerate(zip(rows, PLAN["expected_examples"])):
            task, = x["tasks"]
            receipt, = x["receipts"]
            trace = x["trace"]
            p.check([event["tool"] for event in trace] == ["overview", "inspect_registry", "read_release", "finish"],
                    "unexpected tool call")
            reg, read, end = [event["reply"] for event in trace[1:]]
            dispatch, = [a["event"]["tool"]["result"] for a in task["log"]["actions"]
                         if a["event"].get("tool", {}).get("name") == "dispatch"]
            p.check(end["outcome"] == task["entry"]["state"] == "completed" and end["reviewed"]
                    and task["entry"]["review"] and not task["log"]["operations"]
                    and end["activity"] == "verified_read" and task["verified"] == [receipt]
                    and receipt["actor"] == task["entry"]["actor"] == x["actor"] and x["actor"] not in identities
                    and receipt["task"] == task["entry"]["task"] == end["task"]
                    and dispatch["registry_check"] == reg["registry_check"]
                    and dispatch["request"] == receipt["request"] == read["request"] == trace[-1]["args"]["request"]
                    and receipt["request"] not in requests, "evidence chain")
            usage = reg["usage"]
            p.check(usage["status"] == "matched" and len(usage["examples"]) == expected
                    and usage["release_version"] == x["version"] == dispatch["release_version"] == [1,1,2,3,3][i]
                    and usage["target"]["name"] == x["name"] == read["replica"]
                    and read["project"] == scene["project"]
                    and read["verified"] and read["role"] == receipt["role"] == "release"
                    and receipt["registration"]["replica"] == x["release"]
                    and receipt["commit"] == read["commit"] == x["git"]
                    and receipt["branch"] == read["branch"] == x["branch"], "actual target and version")
            first = x["prompts"][0]
            p.check(not any(item in first or item in json.dumps(usage) for item in withheld)
                    and bool(expected) == ("复核过的做法" in first)
                    and all(v["method"] in first and v["tool"] == "read_release" for v in usage["examples"]),
                    "bad hint or old value")
            p.check(x["answer"] and all(t in x["answer"] for t in
                    [x["name"], x["git"], x["branch"], receipt["request"]])
                    and x["turns"][-1]["choice"] == "交付已核对的全部结果", "delivery")
            identities.add(x["actor"])
            requests.add(receipt["request"])
            withheld.update([x["actor"], x["git"], receipt["request"], receipt["task"],
                             read["copy"], reg["registry_check"], usage["project"]])
        p.check(rows[0]["git"] != rows[1]["git"] == rows[3]["git"] == rows[4]["git"]
                and rows[2]["release"] != rows[0]["release"] == rows[1]["release"] == rows[3]["release"]
                and ("pin" not in scene or rows[0]["git"] == scene["pin"] == rows[2]["git"]), "handoff order")
        print(label, len(rows), "verified reads,", len(requests), "new receipts,",
              sum(t["usage"]["total_tokens"] for x in rows for t in x["turns"]), "tokens")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--file", type=Path, default=HERE / "handoff.json.gz")
    args = parser.parse_args()
    if args.collect:
        run(args.file)
    audit(args.file)
