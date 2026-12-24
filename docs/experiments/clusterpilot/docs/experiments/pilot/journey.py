"""Role switches mid-conversation, writer corrections and new copies in one changing project."""
import argparse
import time

from agent_trial import conversation, local, questions
from client import command
from exercise import count
from fixtures import LOCAL, add_copy, batch, by_actor, connect, git, isolated, log, ref, save


def run(folder):
    with isolated() as root:
        ws = root / "workspace"
        prompts = {name: text for name, _, text in questions(True)}
        relay = "请沿登记核对「香港中继（隔离登记）」的中继关系，有没有长期构建职责？"

        def ask(name, scope, question, change_after_check=None):
            initial = count(root)
            start = time.monotonic()
            switched = []
            with connect(root, name, scope) as c:
                rpc = c.call
                def call(method, **args):
                    result = rpc(method, **args)
                    if method == "inspect_registry" and change_after_check and not switched:
                        before = next(r["name"] for r in result["copies"] if r["release"])
                        updated = command("switch", ws, change_after_check)
                        switched.append({"from": before, "to": updated["release"]})
                    return result
                c.call = call
                record = conversation(c, question, LOCAL, local, "cards")
            tasks = by_actor(root, name)
            receipts = [s for task in tasks for s in task["verified"]]
            for s in receipts:
                assert s == command("receipt", ws, s["request"])
            catalog = command("list", ws)["catalog"]
            expected = {s["name"]: git(root / side, "rev-parse", "HEAD")
                        for s, side in zip(catalog["slots"], ["a", "b", "c"])}
            record.update(name=name, data="isolated-project", scope=scope, tasks=tasks, changes=switched,
                          expected=expected, release_id=catalog["release"], actual=count(root)-initial,
                          elapsed_ms=round((time.monotonic()-start)*1000))
            save(folder / (name+".json"), record)
            print(name, record["status"], [a["tool"] for a in c.trace], record["actual"], flush=True)
            return record

        # Only these private clones change. No remote or user-facing repository receives a commit.
        git(root/"b", "commit", "-q", "--allow-empty", "-m", "isolated branch diverges")
        assert git(root/"a", "rev-parse", "HEAD") != git(root/"b", "rev-parse", "HEAD")
        ask("switch-at-read", "release", prompts["release"], 102)
        ask("pinned-at-read", "copy-102", prompts["specific"], 101)
        ask("transfer", "maintain", prompts["assign"])
        ask("successor", "view", prompts["owner"])
        command("builder", ws, "unknown")
        with connect(root, "relay-editor", "builder") as c:
            o = c.call("overview")
            c.call("record_builder", device=ref(o, "香港中继（隔离登记）"), project=ref(o, "ClusterPilot"))
            task = c.call("finish", outcome="complete")["task"]
        before = log(root, task)
        save(folder / "edit.json", {"before": before, "trace": c.trace})
        ask("unclear", "view", relay)
        update = command("builder", ws, "no")
        after = log(root, task)
        save(folder / "fix.json", {"checked":update["checked"], "after":after})
        ask("after-fix", "view", relay)
        add_copy(root, "归档副本")
        ask("new-registration", "view", prompts["find"])
        ask("from-host", "view", prompts["handoff"])
        command("switch", ws, 103)
        ask("new-release", "release", prompts["release"])
        print("Real target reads:", count(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    run(batch(parser.parse_args().tag))
