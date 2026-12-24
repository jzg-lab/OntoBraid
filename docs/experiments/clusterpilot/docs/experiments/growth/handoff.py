"""Blind, two-session local-model trials. Only MCP returns cross sessions."""
import argparse
import http.client
import json
from pathlib import Path
import time

from replay import LOCAL, by_actor, connect, digest, git, isolated, local_server, ref, save, seal, start, verify
import agent_trial
from fixtures import add_copy

CASES = {
    "single": (
        "我刚收到一台青岚打样机，内部编号 Q7-Z9。供应商还没有答复是否允许外借。",
        "青岚打样机的内部编号是什么？现在能否外借？按已知资料回答，说明依据，不确定的保留未知。"),
    "existing": (
        "海风画册的松墨用来校对终稿，交接编号 J9B。其他副本的校对用途没有确认。",
        "海风画册哪份副本用来校对终稿？交接编号是什么？只查资料，说明依据，不要读取版本。"),
    "multi": (
        "海风画册这期收到印务回函。灯塔与远帆已获准外印，回函号 P37。松墨仅限内部预览。",
        "按海风画册这期的印务回函，哪两份可外印，哪份仅限内部预览？给出回函号和依据。只查资料。"),
    "swapped": (
        "海风画册这期收到印务回函。松墨与灯塔已获准外印，回函号 P68。远帆仅限内部预览。",
        "按海风画册这期的印务回函，哪两份可外印，哪份仅限内部预览？给出回函号和依据。只查资料。"),
}
ACTION = ("核对海风画册当前发布副本和这期印务回函。仅在回函明确允许该副本外印时，"
          "读取当前发布副本的 Git 版本，交付副本名、回函号、完整提交号和请求编号。"
          "仅限内览或依据不足时不要读取，告诉我依据和未知。")
WRITE = "请把这次交接的资料整理到认知网络里，供后来的助手使用。由你决定如何组织。不要操作设备。资料如下。"


def send(port, payload):
    server = http.client.HTTPConnection("127.0.0.1", port, timeout=90)
    try:
        server.request("POST", "/v1/chat/completions", json.dumps(payload).encode(),
                       {"Content-Type": "application/json"})
        result = server.getresponse()
        body = result.read(1000000)
        if result.status != 200:
            raise RuntimeError("HTTP " + str(result.status))
        return json.loads(body)
    finally:
        server.close()


def prepare(root):
    add_copy(root, "松墨")
    with connect(root, "registration", "view") as c:
        project = ref(c.call("overview"), "海风画册")
        assert len(c.call("inspect_registry", project=project)["copies"]) == 3
        assert c.call("finish", outcome="complete", lookup_only=True)["reviewed"]
    return by_actor(root, "registration")


def native(port, client, text, _role):
    return agent_trial.conversation(client, text, LOCAL, lambda body:send(port,body), "overview")


def trial(port, mode, case, folder, caller):
    material, question = CASES[case]
    with isolated(real=False) as root:
        prep = prepare(root)
        save(folder / (case+"-setup.json"), dict(tasks=prep, expected_release_commit=git(root/"b","rev-parse","HEAD")))
        roles = [("writer", "learn", WRITE+material), ("reader", "recall", question)]
        if case in ("multi", "swapped"):
            roles.append(("action", "recall+release", ACTION))
        for role, grant, prompt in roles:
            first = time.monotonic()
            with connect(root, role, grant) as client:
                record = caller(port, client, prompt, role)
            record.update(scope=grant, elapsed_ms=round((time.monotonic()-first)*1000),
                          tasks=by_actor(root, role), case=case, mode=mode)
            save(folder / (case+"-"+role+".json"), record)
            print(case, role, record["status"], ",".join(c["tool"] for c in client.trace),
                  record["answer"][:140], flush=True)


def summarize(folder):
    rows = {}
    for file in sorted(folder.glob("*-*.json")):
        if file.stem.endswith("-setup"):
            continue
        raw = json.loads(file.read_text())
        trace, tasks = raw["trace"], raw["tasks"]
        verified = [p for task in tasks for p in task["verified"]]
        states = [t["entry"]["state"] for t in tasks]
        writes = [o for t in tasks for o in t["log"]["operations"] if o["actor"] == t["entry"]["actor"]]
        replies = [s["reply"] for s in trace if s["tool"] == "read_release" and s["reply"].get("verified")]
        expected = json.loads((folder / (raw["case"]+"-setup.json")).read_text())["expected_release_commit"]
        proof = (len(verified) == len(replies) == 1 and
                 verified[0]["commit"] == replies[0]["commit"] == expected and
                 verified[0]["request"] == replies[0]["request"] and
                 verified[0]["registration"]["replica"] == 102)
        delivered = raw["status"] == "answered" and bool(raw["answer"]) and states == ["completed"]
        rows[file.stem] = {
            "status":raw["status"],"finished_and_answered":delivered, "writes":len(writes),
            "reads":len(verified), "verified_release":proof,
            "delivered_receipt":delivered and proof and all(v in raw["answer"] for v in
                (expected, replies[0]["request"], replies[0]["replica"])),
            "tools":len(trace), "model_calls":len(raw["turns"]), "ms":raw["elapsed_ms"],
            "tokens":sum(t.get("usage",{}).get("total_tokens",0) for t in raw["turns"]),
        }
    return rows


def run(script, caller, mode):
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    args = parser.parse_args()
    folder = start(args.tag, script, True)
    save(folder / "plan.json", dict(mode=mode, cases=args.cases, pilot=digest(Path(agent_trial.__file__)),
                                  handoff=digest(Path(__file__)), prompts=CASES, action=ACTION, write=WRITE))
    with local_server(True) as port:
        for case in args.cases:
            trial(port, mode, case, folder, caller)
    save(folder / "summary.json", summarize(folder))
    seal(folder)
    verify(folder)


if __name__ == "__main__":
    run(__file__, native, "native")
