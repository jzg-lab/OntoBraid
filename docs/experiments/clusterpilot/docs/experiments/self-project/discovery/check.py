"""Replay synthetic services through a private registry and two independent MCP clients.

Run after building clusterpilot-cognition and the cognition_world example.
No live collection, model, credentials from outside the fixture or application calls.
"""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "pilot"))
from fixtures import by_actor, connect, isolated, ref
from client import BIN


def asset(row):
    # This stand-in for a registered service key is visible to the authorized test client.
    prop = dict(field="服务标识", definition=dict(format="text", meaning="本次隔离登记的服务身份",
                                               required=True, unit=None), value=row["key"])
    return dict(id=9000+row["id"], kind="service", name=row["name"], properties=[prop])


def register(root, services):
    # Allocate local IDs in this workspace. The IDs in the release belong to another graph.
    host = 3100
    observed = int(time.time()) - 10
    assets = [dict(id=host, kind="device", name="东京 C")]
    links = []
    for row in services:
        item = asset(row)
        assets.append(item)
        links.append(dict(type="link", id=20000+row["id"], source=item["id"], kind="hosted_on", target=host))
    payload = dict(source="fixture-C", sequence=1, observed=observed, until=observed+3600,
                   assets=assets, links=links)

    def submit(expect=None, **changes):
        result = subprocess.run([BIN, "ingest", root / "workspace"], timeout=15, text=True,
                                input=json.dumps({**payload, **changes}), capture_output=True)
        if expect:
            assert result.returncode and expect in result.stderr, result
            return
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    initial = submit()
    assert initial["applied"] > 0 and not initial["retained"]
    duplicate = submit()
    assert duplicate["duplicate"] and duplicate["applied"] == 0
    submit("Conflict", links=[])
    submit("Conflict", source="other-source")
    submit('Invalid("inventory")', sequence=2, until=observed+1)
    # Even an otherwise valid registry delta cannot assert arbitrary business relations.
    submit('Invalid("registry link")', sequence=2,
           assets=assets+[dict(id=3500, kind="project", name="客户相册")],
           links=[dict(type="link", id=4400, source=3500, target=assets[2]["id"], kind=dict(related="使用"))])
    partial = submit(sequence=2, observed=observed+1, assets=assets[:2], links=links[:1])
    assert partial["applied"] == 0 and initial["at"] == partial["at"]
    submit("Stale")
    return submit, dict(duplicateEdits=duplicate["applied"], partialEdits=partial["applied"],
                        rejected=["conflicting replay", "source collision", "expired",
                                  "business relation from registry", "late sequence"])


def locate(client, device):
    result = client.call("resolve_name", name=device, entity="device")
    assert not result["truncated"]
    host = ref(result, device)
    found = client.call("explore", object=host, direction="incoming", kind="hosted_on")
    assert not found["truncated"]
    sources = {edge["from"] for edge in found["links"] if edge["to"] == host}
    services = {}
    for obj in found["objects"]:
        if obj["ref"] in sources:
            field = client.call("details", object=obj["ref"])["fields"]["服务标识"]
            assert not field["unknown"] and not field["conflict"] and field.get("source") != "agent"
            services[field["value"]] = obj["ref"]
    assert len(services) == len(sources) == len(found["links"])
    return services


def trial(root, case):
    submit, registry = register(root, case["pending"]["registration"])
    reply = case["confirmed"]
    with connect(root, "first", "learn") as client:
        services = locate(client, "东京 C")
        assert sorted(services) == sorted(row["key"] for row in case["pending"]["registration"])
        existing = client.call("resolve_name", name=reply["simulatedAnswer"], entity="project")
        assert existing["objects"] == [] and not existing["truncated"]
        changes = [dict(op="entity", id="$project", entity="project", name=reply["simulatedAnswer"])]
        for key in reply["keys"]:
            changes.append({"op":"relate", "from":"$project", "predicate":"使用", "to":services[key]})
        saved = client.call("write_knowledge", evidence="隔离回放中模拟的用户回答", changes=changes)
        assert saved["written"]
        assert client.call("finish", outcome="complete")["reviewed"]
    writer, = by_actor(root, "first")
    knowledge = writer["entry"]["review"]["knowledge"]
    assert knowledge["paired"] and knowledge["current"] == len(writer["log"]["operations"]) == 3

    # Re-ingest after the answer, then start a separate read-only process.
    refreshed = submit(sequence=3, observed=int(time.time())-1)
    assert not refreshed["duplicate"] and refreshed["applied"] == 0
    new = reply["newWeb"]
    submit(sequence=4, observed=int(time.time()), assets=[asset(new)],
           links=[dict(type="link", id=20000+new["id"], source=asset(new)["id"], kind="hosted_on", target=3100)])
    with connect(root, "next", "recall") as client:
        assert not {"write_knowledge", "read_copy"}.intersection(t["name"] for t in client.tools)
        services = locate(client, "东京 C")
        attached = {}
        for key, service in sorted(services.items()):
            seen = client.call("explore", object=service, direction="incoming", predicate="使用")
            assert not seen["truncated"]
            names = {o["ref"]:o["name"] for o in seen["objects"] if o["type"] == "project"}
            _, _, deployment, slot = json.loads(key)
            attached[deployment+"/"+slot] = [names[e["from"]] for e in seen["links"] if e["to"] == service]
        assert client.call("finish", outcome="complete")["reviewed"]
    reader, = by_actor(root, "next")
    assert not reader["log"]["operations"] and not writer["verified"] and not reader["verified"]
    assert attached == {"studio-1/web":["客户相册"], "studio-1/worker":["客户相册"], "studio-2/web":[],
                        "cache-1/Redis":[], "node-1/东京节点服务":[]}
    findings = sorted(r["verdict"] for r in writer["entry"]["review"]["review"]["findings"])
    assert findings == ["missing_evidence"] * 3
    return dict(registry=registry, paired=knowledge["paired"], writes=knowledge["current"],
                findings=findings, refreshEdits=refreshed["applied"], newLinksByService=attached,
                successorWrites=len(reader["log"]["operations"]))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the replay assertions are enabled")
    case = json.loads(subprocess.check_output(["node", HERE / "replay.mjs"], timeout=60))
    with isolated(real=False) as root:
        case["handoff"] = trial(root, case)
    print(json.dumps(case, indent=2, ensure_ascii=False))
