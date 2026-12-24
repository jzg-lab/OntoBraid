"""End-to-end regression against two real local clones. No model is used here."""
import argparse
import json
import sqlite3
import subprocess
import time
from contextlib import contextmanager

from client import BIN, Client, command
from fixtures import add_copy, batch, by_actor, connect, git, grant, isolated, log, ref, save


def count(root):
    path = (root / "workspace/target.sqlite").resolve()
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        return db.execute("select count(*) from receipts").fetchone()[0]


def truth(data):
    assert data["outcome"] == "completed"
    return data["task"]


def finish(c, result=None):
    args = {"request": result["request"]} if result else {}
    return truth(c.call("finish", outcome="complete", **args))


def check_read(root, answer, task, side, mode):
    target = command("receipt", root / "workspace", answer["request"])
    current = git(root / side, "rev-parse", "HEAD")
    assert target["actor"] == task["entry"]["actor"] and target["task"] == task["entry"]["task"]
    assert target["request"] == answer["request"] and task["verified"] == [target]
    assert target["commit"] == answer["commit"] == current
    assert target["branch"] == git(root / side, "branch", "--show-current") == answer["branch"]
    assert target["role"] == mode
    assert target["registration"]["replica"] == {"a": 101, "b": 102, "c": 103}[side]
    assert target["registration"]["generation"] == answer["generation"]
    assert target["observed"] == answer["sampled"]
    inspected = [a["event"]["execution"] for a in task["log"]["actions"] if "execution" in a["event"]]
    assert any(i["request"] == target["request"] and i["relay"] is None for i in inspected)
    assert task["log"]["operations"] == []
    assert task["entry"]["review"]["corrected"] == []


def require(data, message):
    assert data["error"] == message, data


def three(c):
    o = c.call("overview")
    return ref(o, "ClusterPilot"), ref(o, "开发机 21"), ref(o, "SQLite")


def direct(c, project):
    return c.call("explore", object=project, direction="outgoing", kind="has_copy")


def user_tests(root, out):
    ws = root / "workspace"
    assert git(root / "a", "rev-parse", "HEAD") == git(root / "b", "rev-parse", "HEAD")
    cases = []

    @contextmanager
    def scenario(label, scope, delta=0, state="completed", ttl=600):
        initial = count(root)
        start = time.monotonic()
        c = connect(root, label, scope, ttl)
        verdict = "failed"
        try:
            with c:
                yield c
            tasks = by_actor(root, label)
            assert count(root) == initial + delta, label
            assert [t["entry"]["state"] for t in tasks] == [state], label
            assert tasks[0]["entry"]["review"] is not None
            verdict = "passed"
        finally:
            tasks = by_actor(root, label)
            record = {"label": label, "status": verdict, "scope": scope, "initial": initial,
                      "after": count(root), "trace": c.trace, "tasks": tasks,
                      "ms": round((time.monotonic() - start) * 1000)}
            save(out / (label + ".json"), record)
            cases.append({k: record[k] for k in ("label", "status", "initial", "after", "ms")})
            print(label, verdict, flush=True)

    with scenario("first", "release", 1) as c:
        p, machine, db = three(c)
        route = c.call("dependency_route", **{"from": p, "to": db})
        assert route["decision"]["connected"] == {"hops": 2, "omitted": 0}
        assert [e["kind"] for e in route["links"]] == ["has_copy", "requires"]
        reverse = c.call("dependency_route", **{"from": p, "to": db, "reverse": True})
        assert reverse["decision"] == route["decision"]
        origin = c.call("dependencies", object=machine, shared=True)
        assert sorted(n["name"] for n in origin["objects"]) == sorted(["ClusterPilot", "副本 A", "副本 B", "开发机 21"])
        assert not origin["truncated"]
        observed = c.call("inspect_registry", project=p)
        assert [x["release"] for x in observed["copies"]] == [True, False]
        require(c.call("finish", outcome="complete", request=observed["registry_check"]), "missing_verified_result")
        answer = c.call("read_release", project=p, dependency=db)
        assert answer["replica"] == "副本 A"
        assert answer["copy_dependency"]["links"][0]["from"] == answer["copy"]
        require(c.call("read_release", project=p), "read_already_attempted")
        require(c.call("finish", outcome="complete", request="unconfirmed"), "missing_verified_result")
        task = finish(c, answer)
        check_read(root, answer, log(root, task), "a", "release")
        first = answer
        old = p

    with scenario("switch-role", "release", 1) as c:
        p, _, db = three(c)
        require(c.call("read_release", project=old), "denied")
        command("switch", ws, 102)
        answer = c.call("read_release", project=p, dependency=db)
        assert answer["replica"] == "副本 B" and answer["commit"] == first["commit"]
        assert answer["copy_dependency"]["objects"][0]["name"] == "副本 B"
        require(c.call("finish", outcome="complete", request=first["request"]), "missing_verified_result")
        check_read(root, answer, log(root, finish(c, answer)), "b", "release")

    with scenario("only-this-copy", "copy-102", 1) as c:
        p, _, db = three(c)
        registered = direct(c, p)
        a, b = ref(registered, "副本 A"), ref(registered, "副本 B")
        require(c.call("read_copy", copy=a), "denied")
        require(c.call("read_release", project=p), "Unknown tool")
        command("switch", ws, 101)
        answer = c.call("read_copy", copy=b, dependency=db)
        assert answer["replica"] == "副本 B"
        check_read(root, answer, log(root, finish(c, answer)), "b", "selected")

    with scenario("view-only", "view") as c:
        p, m, _ = three(c)
        names = {x["name"] for x in c.tools}
        assert not names.intersection({"read_release", "read_copy", "assign_self", "record_builder"})
        require(c.call("assign_self", device=m), "Unknown tool")
        require(c.call("read_release", project=p), "Unknown tool")
        require(c.call("overview", actor="viewer"), "Invalid arguments")
        assert not c.call("resolve_name", name="开发机", entity="device")["objects"]
        finish(c)

    with scenario("no-proof", "release", state="incomplete") as c:
        require(c.call("read_release", project="ClusterPilot"), "denied")
        require(c.call("finish", outcome="complete"), "missing_verified_result")
        c.call("finish", outcome="incomplete")

    with scenario("revoked", "release", state="incomplete") as c:
        p, _, _ = three(c)
        command("revoke", ws, "revoked")
        assert c.call("read_release", project=p)["code"] == -32001
        assert c.call("overview")["code"] == -32001

    with scenario("expired", "release", state="incomplete", ttl=2) as c:
        p, _, _ = three(c)
        time.sleep(2.05)
        assert c.call("read_release", project=p)["code"] == -32001

    with scenario("new-device", "copy-101", state="incomplete") as c:
        p, _, _ = three(c)
        copy = ref(direct(c, p), "副本 A")
        update = command("turnover", ws, 102)
        assert {s["registration"]["generation"] for s in update["slots"]} == {2}
        require(c.call("read_copy", copy=copy), "stale")

    with Client(ws, root / "new-device.grant") as c:
        p, _, _ = three(c)
        assert not any(i["permitted"] for i in c.call("inspect_registry", project=p)["copies"])
        copy = ref(direct(c,p),"副本 A")
        require(c.call("read_copy", copy=copy), "stale")
    assert count(root) == 3
    save(out / "same-grant-reopen.json", {"trace": c.trace, "tasks": by_actor(root,"new-device")})

    with scenario("interrupt", "release", 1, "interrupted") as c:
        p, _, _ = three(c)
        answer = c.call("read_release", project=p)
        assert answer["generation"] == 2
    unfinished = by_actor(root, "interrupt")[0]
    check_read(root, answer, unfinished, "a", "release")
    command("review", ws, unfinished["entry"]["task"])
    assert by_actor(root, "interrupt")[0] == unfinished

    # Simulate a host that disappears after sampling, before finish or EOF.
    gone = connect(root, "lost-process", "release")
    c = gone.__enter__()
    try:
        p, _, _ = three(c)
        sampled = c.call("read_release", project=p)
        assert sampled["verified"]
        assert command("drain",ws)["recovered"] == []
        c.worker.kill()
        exit_code = c.worker.wait(timeout=10)
        assert exit_code < 0
    finally:
        gone.__exit__(InterruptedError,None,None)
    before = count(root)
    interrupted = by_actor(root, "lost-process")[0]["entry"]["task"]
    assert command("drain",ws)["recovered"] == [interrupted]
    assert command("drain",ws)["recovered"] == []
    assert count(root) == before
    recovered = log(root,interrupted)
    assert recovered["entry"]["state"] == "interrupted"
    check_read(root, sampled, recovered, "a", "release")
    save(out / "process-exit.json", {"after":recovered,"trace":gone.trace,"before":before,"reads":count(root),"exit":exit_code})

    with scenario("stale-editor", "maintain", state="incomplete") as stale:
        _, previous, _ = three(stale)
        with scenario("transfer", "maintain") as c:
            _, m, _ = three(c)
            before = c.call("owner", object=m)
            assert ref(before, "运维团队") == before["decision"]["owner"]
            assert c.call("assign_self", device=m)["written"]
            new = three(c)[1]
            assert m != new
            require(c.call("owner", object=m), "denied")
            updated = c.call("owner", object=new)
            assert ref(updated, "本人") == updated["decision"]["owner"]
            item = log(root, finish(c))
            assert len(item["log"]["operations"]) == 1
            assert item["entry"]["review"]["review"]["findings"][0]["verdict"] == "consistent"
        require(stale.call("assign_self", device=previous), "stale")

    with scenario("builder-wrong", "builder") as c:
        o = c.call("overview")
        assert {n["name"] for n in o["objects"]} == {"ClusterPilot", "香港中继（隔离登记）"}
        require(c.call("inspect_registry", project=ref(o, "ClusterPilot")), "Unknown tool")
        assert c.call("record_builder", project=ref(o, "ClusterPilot"), device=ref(o, "香港中继（隔离登记）"))["written"]
        task = finish(c)
        item = log(root, task)
        assert [x["actor"] for x in item["log"]["operations"]] == ["agent-builder-wrong", "reviewer"]
        assert item["entry"]["review"]["corrected"] == [{"link": 52}]
        command("review", ws, task)
        assert item == log(root, task)

    with scenario("builder-unknown", "builder") as c:
        command("builder", ws, "unknown")
        o = c.call("overview")
        assert c.call("record_builder", project=ref(o, "ClusterPilot"), device=ref(o, "香港中继（隔离登记）"))["written"]
        task = finish(c)
        item = log(root, task)
        assert len(item["log"]["operations"]) == 1
        assert item["entry"]["review"]["review"]["findings"][0]["verdict"] == "missing_evidence"
    assert command("builder", ws, "no")["checked"] == task
    assert log(root, task)["entry"]["review"]["corrected"] == [{"link": 52}]
    later = command("review", ws, task)
    assert later["corrected"] == [{"link": 52}]
    assert log(root, task)["log"]["operations"][0] == item["log"]["operations"][0]
    save(out / "after-new-evidence.json", log(root, task))

    prior_grant = grant(root,"old-list","release")
    with scenario("registry-change", "view") as c:
        p, _, _ = three(c)
        assert len(direct(c, p)["links"]) == 2
        add_copy(root, "归档副本")
        copies = c.call("inspect_registry", project=p)["copies"]
        assert len(copies) == 3 and not copies[2]["permitted"] and copies[2]["seen_ref"] is None
        task = finish(c)
        item = log(root, task)
        assert len(item["log"]["operations"]) == 3
        assert all(op["actor"] == "reviewer" for op in item["log"]["operations"])
        assert item["entry"]["review"]["corrected"] == [{"object": 103}, {"link": 206}, {"link": 207}]
        command("review", ws, task)
        assert log(root, task) == item

    command("switch",ws,103)
    with Client(ws, prior_grant) as c:
        p, _, _ = three(c)
        require(c.call("read_release", project=p), "denied")
        c.call("finish", outcome="incomplete")
    assert count(root) == 5
    save(out / "old-list.json", {"trace": c.trace, "tasks": by_actor(root,"old-list")})
    command("switch",ws,101)

    with scenario("new-assistant", "view") as c:
        o = c.call("overview")
        host = ref(o, "开发机 21")
        who = c.call("owner", object=host)
        assert ref(who, "本人") == who["decision"]["owner"]
        team = c.call("maintained_by", owner=ref(o, "运维团队"))
        assert host not in [n["ref"] for n in team["objects"]]
        links = c.call("explore", object=ref(o, "香港中继（隔离登记）"), direction="outgoing")
        assert any(e["kind"] == "relay" for e in links["links"])
        assert not any(e["kind"] == "builds" for e in links["links"])
        related = c.call("dependencies", object=host, shared=True)
        assert len([n for n in related["objects"] if n["type"] == "replica"]) == 3
        assert ref(related, "归档副本")
        finish(c)

    with scenario("new-copy", "copy-103", 1) as c:
        p, _, db = three(c)
        target = ref(direct(c, p), "归档副本")
        answer = c.call("read_copy", copy=target, dependency=db)
        assert answer["copy_dependency"]["decision"] == "no_path_in_scope"
        assert answer["project_dependency"]["decision"]["connected"] == {"hops": 2, "omitted": 0}
        assert answer["project_dependency"]["objects"][1]["name"] != answer["replica"]
        assert answer["generation"] == 2
        check_read(root, answer, log(root, finish(c, answer)), "c", "selected")

    with scenario("new-commit", "release", 1) as c:
        p, _, _ = three(c)
        git(root / "a", "commit", "-q", "--allow-empty", "-m", "isolated change")
        answer = c.call("read_release", project=p)
        assert answer["commit"] != first["commit"] and answer["replica"] == first["replica"]
        assert command("receipt", ws, first["request"])["commit"] == first["commit"]
        check_read(root, answer, log(root, finish(c, answer)), "a", "release")

    with scenario("different-checkout", "copy-101", state="incomplete") as c:
        p, _, _ = three(c)
        copy = ref(direct(c, p), "副本 A")
        (root / "a").rename(root / "moved")
        (root / "b").rename(root / "a")
        require(c.call("read_copy", copy=copy), "stale")
    assert count(root) == 7
    save(out / "summary.json", {"cases": cases, "actual_reads": count(root),
                                "base": first["commit"], "mode": "program"})
    print("Checks:", len(cases), "Target receipts:", count(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    folder = batch(args.tag)
    with isolated() as example:
        user_tests(example, folder)
