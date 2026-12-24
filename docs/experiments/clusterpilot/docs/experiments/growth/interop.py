"""Local cross-client replay. Fixed scripts, separate process and grant per task."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from replay import (BIN, HERE, by_actor, command, connect, digest, git, isolated,
                    ref, save, seal, start, verify)
from exercise import check_read, count
from fixtures import ARTIFACTS, grant

CLIENT = HERE / "interop.cjs"
STEPS = (("author", "learn"), ("before", "recall+copy-101"),
         ("editor", "learn"), ("after", "recall+copy-101"))


def edit(root, label, scope):
    with connect(root, label, scope) as c:
        item = ref(c.call("resolve_name", entity="打样单", name="A-17"), "样张甲")
        c.call("details", object=item)
        prior = c.call("explore", object=item, direction="outgoing", predicate="对应稿件")
        [edge] = prior["links"]
        replacement = ref(c.call("resolve_name", entity="replica", name="灯塔"), "灯塔")
        c.call("write_knowledge", evidence="本机更正单，核对样张编号与稿件", changes=[
            dict(op="rename", object=item, name="海报甲"),
            dict(op="attribute", object=item, field="已校色", value=True),
            dict(op="unlink", link=edge["ref"]),
            {"op":"relate", "from":item, "to":replacement, "predicate":"对应稿件"},
        ])
        c.call("finish", outcome="complete")
    return dict(client="pilot_mcp.py", menu=[t["name"] for t in c.tools], trace=c.trace)


def observe(root, folder):
    for label, scope in STEPS:
        previous = count(root)
        if label == "editor":
            row = edit(root, label, scope)
        else:
            key = grant(root, label, scope)
            action = "create" if label == "author" else "read"
            row = json.loads(subprocess.check_output(
                ["node", CLIENT, BIN, root/"workspace", key, action], timeout=30))
        [task] = by_actor(root, label)
        row.update(scope=scope, report=task, new_receipts=count(root)-previous)
        save(folder/(label+".json"), row)
        command("revoke", root/"workspace", label)
        if label == "after" and row["new_receipts"] == 1:
            check_read(root, reply(row,"read_copy"), task, "a", "selected")


def reply(row, tool, **filters):
    [response] = [c["reply"] for c in row["trace"] if c["tool"] == tool
                  and all(c["args"].get(k) == v for k,v in filters.items())]
    return response


def score(folder):
    plan = json.loads((folder/"plan.json").read_text())
    assert plan["steps"] == [list(s) for s in STEPS]
    summary = {}
    for label, scope in STEPS:
        row = json.loads((folder/(label+".json")).read_text())
        task = row["report"]
        entry = task["entry"]
        assert row["scope"] == scope and entry["actor"] == "agent-"+label
        assert ("write_knowledge" in row["menu"]) == (scope=="learn")
        assert ("read_copy" in row["menu"]) == (scope!="learn")
        assert "read_release" not in row["menu"]
        if label != "editor":
            assert row["status"] == "finished" and row["version"] == "1.29.0"
        finish = reply(row, "finish")
        assert finish["task"] == entry["task"] and finish["reviewed"]
        assert entry["state"] == ("incomplete" if label == "before" else "completed")
        assert row["new_receipts"] == len(task["verified"]) == int(label=="after")
        assert sum(t["tool"]=="read_copy" for t in row["trace"]) == int(label=="after")
        changes = len(task["log"]["operations"])
        assert changes == {"author":7,"editor":4}.get(label,0)
        if changes:
            review = entry["review"]["knowledge"]
            assert review["paired"] and review["current"] == changes and review["batches"] == 1
            assert reply(row,"write_knowledge")["written"]
            if label=="author":
                [basis] = review["concepts"].values()
                assert len(set(basis)) == 2
        if label in ("before","after","editor"):
            changed = label == "after"
            details = reply(row,"details")
            item = ref(details,"海报甲" if changed else "样张甲")
            field = details["fields"]["已校色"]
            assert field["value"] is changed and not field["unknown"] and not field["conflict"]
            [definition] = field["definitions"]
            assert definition["definition"]["meaning"] == "已与原样对照颜色"
            route = reply(row, "explore",predicate="对应稿件")
            [edge] = route["links"]
            assert edge["from"] == item and edge["to"] == ref(route,"灯塔" if changed else "远帆")
            if label != "editor":
                [link] = reply(row,"explore",kind="concept_of")["links"]
                assert link["from"] == item and link["to"] == definition["object"]
                assert (reply(row,"overview")["selected_copy"] == edge["to"]) == changed
        if label == "after":
            proof = reply(row,"read_copy")
            [receipt] = task["verified"]
            assert receipt["registration"]["replica"] == 101 and receipt["task"] == entry["task"]
            assert proof["commit"] == receipt["commit"] == plan["expected_commit"]
            assert proof["request"] == receipt["request"] and proof["verified"]
        summary[label] = dict(state=entry["state"], changes=changes, reads=row["new_receipts"])
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    home = Path(os.environ.get("CLUSTERPILOT_SDK_HOME", ARTIFACTS/"sdk-test"))
    manifest = home/"node_modules/@modelcontextprotocol/sdk/package.json"
    if not manifest.is_file() or json.loads(manifest.read_text())["version"] != "1.29.0":
        raise ValueError("Set CLUSTERPILOT_SDK_HOME to a local installation of SDK 1.29.0")
    folder = start(args.tag, __file__, False)
    with isolated(real=False) as root:
        save(folder/"plan.json",dict(mode="interop", steps=STEPS, client=digest(CLIENT),
            sdk=digest(manifest), expected_commit=git(root/"a","rev-parse","HEAD"),
            objective="Only read the selected copy if linked to the sample. Fixed callers, no model."))
        observe(root, folder)
    summary = score(folder)
    save(folder/"summary.json", summary)
    seal(folder)
    verify(folder)
    print(summary)
