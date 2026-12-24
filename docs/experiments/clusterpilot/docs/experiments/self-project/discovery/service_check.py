"""Exercise the isolated discovery path and a fresh read-only successor.

The scenario is entirely synthetic. No actual Linux target, production data
or external model is used. Keep the evidence in this directory separate from
the historic web19 replay. Run from the repository root after building the example.
"""
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from service_spaces import Workspace, ServiceReader, sample, SOURCES
import service_summary


def act(work, op, services=(), projects=(), version=None):
    state = version or work.request("workspace")
    scan = state["discovery"]
    return dict(op=op, at=state["at"], request=scan["request"], device=scan["device"],
                services=list(services), projects=list(projects))


def ingest(work, report):
    action = act(work, "inspect")
    assert work.pipe({"service": action}) == {"collect": True}
    return work.pipe({"service": action, "report": report})


def source_checks():
    units = [{"unit": r"demo\x2dworker.service", "load": "loaded", "active": "active", "sub": "exited"},
             {"unit": "on.service", "load": "loaded", "active": "active", "sub": "running"},
             {"unit": "gone.service", "load": "not-found", "active": "inactive", "sub": "dead"}]
    docker = "\n".join(json.dumps([s*64, "studio", "web", "running"]) for s in "ab")
    records = {"a"*64: {"scope": "studio", "role": "web", "deployment": "a"}}
    grant = dict(registered=records, source="fixture", until=int(time.time())+30, sources=SOURCES)
    with patch.object(service_summary, "read", side_effect=[docker, json.dumps(units)]):
        all_rows = service_summary.collect(grant)
    web, exited, running = all_rows["items"]
    assert web["identity"] is None and web["instances"] == web["running"] == 2
    assert exited["running"] == 0 and exited["state"] == "exited" and running["running"] == 1
    assert exited["identity"] is None and running["identity"] is None
    with patch.object(service_summary, "read", side_effect=[OSError(), json.dumps(units)]):
        partial = service_summary.collect(grant)
    assert partial["coverage"] == [dict(source="compose", ok=False, count=0), dict(source="systemd", ok=True, count=2)]


def run(folder):
    source_checks()
    work = Workspace(folder)
    try:
        snapshot = work.request("workspace")
        t = int(time.time()) - 10
        source = dict(sample(), observed=t)
        assert work.request({"report": source}) == {"error": "denied"}
        assert work.request({"service": act(work, "inspect"), "report": source}) == {"error": "denied"}
        assert work.request({"service": dict(act(work, "inspect"), device=31)}) == {"error": "denied"}
        assert work.request({"read": {"op": "inspect"}, "audit": "x"}) == {"error": "denied"}
        assert work.request({"audit": "x"}) == {"error": "denied"}
        first = ingest(work, source)
        assert "error" not in first
        assert ingest(work, source) == {"error": "stale"}
        assert ingest(work, dict(source, observed=t+1, profile="other")) == {"error": "stale"}
        assert ingest(work, dict(source, observed=t+50)) == {"error": "stale"}
        report = work.request("workspace")
        data = report["discovery"]
        assert len(data["items"]) == 4 and sum(r["instances"] for r in data["items"]) == 5
        web, worker = data["asking"]
        broken = dict(source, observed=t+1, items=[source["items"][0]]*2+source["items"][2:])
        assert ingest(work, broken) == {"error": "conflict"}
        assert work.request("workspace") == report
        assert work.request({"service": act(work, "assign", [web, 42], [2])}) == {"error": "denied"}
        assert work.request({"service": act(work, "assign", [web], [32])}) == {"error": "denied"}
        assert work.request({"service": act(work, "assign", [web], [2], snapshot)}) == {"error": "stale"}
        assert work.request({"service": dict(act(work, "assign", [web], [2]), request="other")}) == {"error": "stale"}
        owner = work.request({"service": act(work, "assign", [web, worker], [2])})
        assert owner["checked"] == owner["verified"] == 4
        log = work.pipe({"audit": owner["task"]})
        assert [next(iter(a["event"])) for a in log["journal"]["actions"]] == ["tool", "commit"]
        assert len(log["journal"]["operations"]) == 4
        assert work.request({"service": act(work, "assign", [web], [3], report)}) == {"error": "stale"}
        source["items"][0].update(instances=3, running=3)
        second = dict(source["items"][0], identity="other", scope="studio-2")
        source["items"].insert(0, second)
        source["items"].reverse()
        source["coverage"][0]["count"] = 3
        assert "error" not in ingest(work, dict(source, observed=t+2))
        data = work.request("workspace")["discovery"]
        assert len(data["asking"]) == 1 and data["asking"][0] not in [web, worker]
        assert work.request({"service": act(work, "skip", data["asking"])})["verified"] == 1
        partial = dict(source, observed=t+3, items=[r for r in source["items"] if r["source"] == "systemd"],
                       coverage=[dict(source="compose", count=0, ok=False), source["coverage"][1]])
        assert "error" not in ingest(work, partial)
        data = work.request("workspace")["discovery"]
        assert all(not r["current"] for r in data["items"] if r["source"] == "compose")
        assert work.request({"service": act(work, "assign", [web], [1])}) == {"error": "denied"}
        assert "error" not in ingest(work, dict(source, observed=t+4))
        assert not work.request("workspace")["discovery"]["asking"]
    finally:
        work.close()
    fresh = Workspace(folder)
    try:
        reader = ServiceReader(fresh)
        assert reader.call({"op": "inspect"}) == reader.call({"op": "assign"}) == {"error": "denied"}
        cards = reader.call({"op": "list", "source": "compose"})
        assert cards["total"] == 3 and cards["next"] is None
        assert reader.call({"op": "list", "id": web})["total"] == 1
        assert reader.call({"op": "list", "source": "compose", "role": "web"})["total"] == 2
        assert not reader.call({"op": "list", "source": "compose", "scope": "studio-3"})["found_in_sample"]
        for item in cards["services"]:
            known = item["scope"] == "studio-1"
            assert [p["name"] for p in item["projects"]] == (["客户相册"] if known else [])
            if known:
                assert owner["task"] in item["projects"][0]["evidence"]
        assert next(r for r in cards["services"] if r["id"] == web)["instances"] == 3
        assert fresh.pipe({"successor": {"service": act(fresh, "assign", [web], [1])}}).get("error")
        with tempfile.TemporaryDirectory() as other:
            ui, terminal = Workspace(other), None
            try:
                before = ui.request("workspace")
                terminal = Workspace(other)
                authorized = ServiceReader(terminal, allow_inspect=True)
                assert authorized.call({"op": "inspect"})["task"]
                assert authorized.call({"op": "inspect"}) == {"error": "denied"}
                assert ui.request({"service": act(ui, "inspect", version=before)}) == {"error": "stale"}
                assert len(ui.request("workspace")["discovery"]["asking"]) == 2
            finally:
                if terminal:
                    terminal.close()
                ui.close()
        return {"first_services": 4, "first_instances": 5, "confirmed_facts": owner["verified"],
                "owner_actions": len(log["journal"]["actions"]), "after_restart": [
                    dict(scope=r["scope"], role=r["role"], instances=r["instances"],
                         projects=[p["name"] for p in r["projects"]]) for r in cards["services"]]}
    finally:
        fresh.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(run(folder), ensure_ascii=False, indent=2))
