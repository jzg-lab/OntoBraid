"""Exercise the real local MCP with deterministic callers. Only --pi uses a model.

Run after building cognition_world. Never reuse a batch name. The front-end in
this script is a protocol test and must not be scored as autonomous reasoning.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("pilot", "benchmark")]
from client import BIN, command
from fixtures import LOCAL, by_actor, connect, git, isolated, log, ref, save
from protocol import product
from resources import MODEL, SERVER, OPTIONS, local_server


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def start(tag, script, model):
    if not __debug__ or not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", tag):
        raise ValueError("use Python without -O and a new short batch name")
    path = HERE / tag
    path.mkdir()
    conditions = dict(product=product(), binary=digest(BIN), harness=digest(Path(script)),
                      helpers=digest(Path(__file__)), started=int(time.time()))
    if model:
        conditions["model"] = dict(name=LOCAL, weights=digest(MODEL), server=digest(SERVER),
                                   options=OPTIONS, temperature=0)
    save(path / "protocol.json", conditions)
    return path


def seal(path):
    files = sorted(path.glob("*.json"))
    with (path / "evidence.sha256").open("x") as stream:
        for file in files:
            stream.write(digest(file) + "  " + file.name + "\n")


def verify(path):
    lines = (path / "evidence.sha256").read_text().splitlines()
    assert lines and lines == [digest(file) + "  " + file.name for file in sorted(path.glob("*.json"))]


def replay(root, folder, port):
    ws = root / "workspace"
    outcomes = {}

    @contextmanager
    def session(label, scope):
        c = connect(root, label, scope)
        with c:
            yield c
        rows = by_actor(root, label)
        assert len(rows) == 1
        report = rows[0]
        save(folder / (label + ".json"), dict(scope=scope, tools=[t["name"] for t in c.tools],
                                            calls=c.trace, report=report))
        outcomes[label] = dict(state=report["entry"]["state"], calls=len(c.trace),
                               operations=len(report["log"]["operations"]), reads=len(report["verified"]))

    def write(c, *changes):
        return c.call("write_knowledge", evidence="本机合成样本，交接记录中的线索，待独立核实", changes=changes)

    def locate(c, name):
        return ref(c.call("search", term=name), name)

    def done(c, **kwargs):
        end = c.call("finish", outcome="complete", **kwargs)
        assert end["reviewed"] and end["outcome"] == "completed"
        return end["task"]

    with session("initial", "learn") as c:
        assert "read_copy" not in {t["name"] for t in c.tools}
        one = {"op": "entity", "id": "$a", "entity": "插画", "name": "晨雾", "aliases": ["雾中"]}
        bad = write(c, one, dict(op="concept", id="$x", name="演示", basis=["$a"]))
        assert bad["error"] == "distinct_entity_examples_required"
        assert c.call("search", term="晨雾")["objects"] == []
        assert c.call("finish", outcome="complete")["error"] == "missing_verified_result"
        first = write(c, one, dict(op="note", object="$a", text="授权截止日尚不清楚"))
        previous = first["refs"]["$a"]
        assert c.call("details", object=previous)["note"]["source"] == "agent"
        task = done(c)
    report = log(root, task)["entry"]["review"]
    assert report["knowledge"] == dict(batches=1, concepts={}, current=2, paired=True, superseded=[])

    with session("organize", "learn") as c:
        assert c.call("details", object=previous)["error"] == "denied"
        exact = c.call("resolve_name", name="雾中", entity="插画")
        assert exact["objects"][0]["matched_alias"] == "雾中"
        drawing = ref(exact, "晨雾")
        a, b = locate(c, "灯塔"), locate(c, "远帆")
        repo = locate(c, "版本库")
        assert write(c, dict(op="concept", id="$x", name="不应写入", basis=[a, a]))["error"]
        assert write(c, dict(op="concept", id="$x", name="不应写入", basis=[a, repo]))["error"]
        assert write(c, dict(op="relate", **{"from": a}, to=repo, predicate="跨网"))["error"]
        old_edge = c.call("explore", object=a, direction="outgoing", kind="concept_of")["links"][0]
        assert write(c, dict(op="unlink", link=old_edge["ref"]))["error"] == "denied"
        assert write(c, dict(op="note", object=drawing, text="会回滚"),
                     dict(op="member", group=a, object=b))["error"]
        assert c.call("details", object=drawing)["note"]["text"] == "授权截止日尚不清楚"
        assert write(c, dict(op="entity", id="$bad", name="缺类型", owner=True))["error"]
        assert write(c, dict(op="observe", object=a))["error"]
        assert c.call("read_copy", copy=a)["error"] == "Unknown tool"
        # Fixtures test the graph primitives. No model sees this sequence.
        result = write(c,
            dict(op="concept_of", object=b, concept="$k"),
            dict(op="concept", id="$k", name="复查出口", basis=[a, b]),
            dict(op="define", object="$k", field="已核", meaning="外印许可已核对", format="flag"),
            dict(op="attribute", object=b, field="已核", value=False),
            dict(op="group", id="$g", name="春季任务"),
            dict(op="member", group="$g", object=drawing),
            {"op":"relate","from":drawing,"to":b,"predicate":"收录位置"},
            {"op":"relate","from":drawing,"to":b,"predicate":"修订依据"},
            {"op":"relate","from":"$k","to":repo,"predicate":"对照"},
        )
        assert result["written"] and result["references_expired"]
        assert c.call("details", object=b)["error"] == "denied"
        current = result["refs"]
        assert c.call("explore", object=current["$k"], direction="outgoing", predicate="对照")["links"]
        assert len(c.call("explore", object=current[drawing], direction="outgoing", predicate="收录位置")["links"]) == 1
        assert write(c, dict(op="concept_of", object=current[b], concept=current["$k"]))["error"] == "relation_already_exists"
        assert write(c, dict(op="member", group=current["$g"], object=current["$g"]))["error"]
        added = write(c, dict(op="attribute", object=current[drawing], field="色号", value=[3, 9]),
                      dict(op="note", object=current[drawing], text="需另查原件"))
        assert added["revision"] == result["revision"] + 1
        assert c.call("details", object=added["refs"][current[drawing]])["fields"]["色号"]["value"] == [3, 9]
        organized = done(c)
    before = log(root, organized)
    report = before["entry"]["review"]
    assert report["knowledge"]["paired"] and report["knowledge"]["batches"] == 2
    assert report["knowledge"]["current"] == len(before["log"]["operations"]) == 11
    assert all(f["verdict"] == "missing_evidence" for f in report["review"]["findings"])
    [(concept, examples)] = report["knowledge"]["concepts"].items()
    assert len(examples) == 2
    if port:
        start_time = time.monotonic()
        args = ("explain", ws, organized, port, LOCAL)
        untouched = command(*args, 41)
        note = command(*args, concept)
        elapsed = round((time.monotonic() - start_time) * 1000)
        repeat = command(*args, concept)
        after = log(root, organized)
        save(folder / "pi.json", dict(other=untouched, note=note, ms=elapsed, repeat=repeat, after=after))
        assert (untouched["calls"], note["calls"], repeat["calls"]) == (0, 1, 0)
        assert note["note"] == repeat["note"] == after["concept_notes"][concept]
        assert not note["changed_by_model"] and after["log"] == before["log"] and after["entry"] == before["entry"]
        assert sorted(s["linked"] for s in note["brief"]["knowledge_check"]["examples"]) == [False, True]

    with session("successor", "recall+copy-102") as c:
        assert "write_knowledge" not in {t["name"] for t in c.tools}
        abstract = locate(c, "复查出口")
        members = c.call("explore", object=abstract, direction="incoming", kind="concept_of")
        assert len(members["links"]) == 1 and members["links"][0]["source"] == "agent"
        b = ref(members, "远帆")
        fields = c.call("details", object=b)["fields"]
        assert fields["已核"]["value"] is False and not fields["已核"]["unknown"]
        assert fields["已核"]["definitions"][0]["object"] == abstract
        assert c.call("read_copy", copy=locate(c, "灯塔"))["error"] == "denied"
        proof = c.call("read_copy", copy=b)
        assert proof["verified"] and proof["commit"] == git(root / "b", "rev-parse", "HEAD")
        read = done(c, request=proof["request"])
    [receipt] = log(root, read)["verified"]
    assert receipt["request"] == proof["request"] and receipt["registration"]["replica"] == 102
    with session("view", "view") as c:
        item = locate(c, "晨雾")
        assert c.call("details", object=item)["error"] == "Unknown tool"
        assert write(c, dict(op="note", object=item, text="旧读者"))["error"] == "Unknown tool"
        done(c, lookup_only=True)
    with session("correct", "learn") as c:
        b, a = locate(c, "远帆"), locate(c, "灯塔")
        item, k = locate(c, "晨雾"), locate(c, "复查出口")
        [edge] = c.call("explore", object=k, direction="incoming", kind="concept_of")["links"]
        r = write(c, dict(op="unlink", link=edge["ref"]),
                  dict(op="concept_of", object=a, concept=k),
                  dict(op="attribute", object=a, field="已核", value="记不清"),
                  dict(op="clear_attribute", object=b, field="已核"),
                  dict(op="clear_note", object=item))
        field = c.call("details", object=r["refs"][a])["fields"]["已核"]
        assert field["conflict"] and field["unknown"]
        assert write(c, dict(op="attribute", object=r["refs"][a], field="已核", value=True))["written"]
        done(c)
    previous = command("review", ws, organized)
    save(folder / "recheck.json", previous)
    assert len(previous["knowledge"]["superseded"]) == 3
    assert sum(f["verdict"] == "superseded" for f in previous["review"]["findings"]) == 3
    with session("fresh", "recall+release") as c:
        k = locate(c, "复查出口")
        members = c.call("explore", object=k, direction="incoming", kind="concept_of")
        assert len(members["links"]) == 1
        field = c.call("details", object=ref(members, "灯塔"))["fields"]["已核"]
        assert field["value"] is True and not field["unknown"]
        assert c.call("details", object=locate(c, "晨雾"))["note"] is None
        assert c.call("details", object=locate(c, "远帆"))["fields"] == {}
        release = c.call("read_release", project=locate(c, "海风画册"))
        assert release["replica"] == "远帆" and release["commit"] == git(root / "b", "rev-parse", "HEAD")
        done(c, request=release["request"])

    with session("revoked", "learn") as c:
        obj = locate(c, "灯塔")
        command("revoke", ws, "revoked")
        assert write(c, dict(op="note", object=obj, text="无权限"))["code"] == -32001
    assert outcomes["revoked"]["operations"] == 0
    with session("old", "learn") as old:
        obj = locate(old, "灯塔")
        with session("interrupted", "learn") as c:
            fresh = locate(c, "灯塔")
            assert write(c, dict(op="note", object=fresh, text="等待新材料"))["written"]
        assert write(old, dict(op="note", object=obj, text="过期改动"))["error"] == "stale"
    assert outcomes["interrupted"]["state"] == "interrupted" and outcomes["old"]["operations"] == 0
    with session("restart", "recall") as c:
        assert c.call("details", object=locate(c, "灯塔"))["note"]["text"] == "等待新材料"
        assert c.call("read_release", project=locate(c, "海风画册"))["error"] == "Unknown tool"
        done(c, lookup_only=True)
    return outcomes


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("tag")
    args.add_argument("--pi", action="store_true")
    options = args.parse_args()
    folder = start(options.tag, __file__, options.pi)
    with local_server(options.pi) as port, isolated(real=False) as root:
        outcomes = replay(root, folder, port)
    save(folder / "summary.json", outcomes)
    seal(folder)
    verify(folder)
    print(json.dumps(outcomes, ensure_ascii=False))
