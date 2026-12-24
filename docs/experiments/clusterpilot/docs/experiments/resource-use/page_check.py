"""Offline audit: derive the cited paths from the actual visible replies only."""

import json
import tempfile
from pathlib import Path

import online

# isort: split
from workspace import SCRATCH, compact, fixture

import pages

EXPECTED = {
    "small": {"春季画册": [], "展厅预览": [], "刊物排版": ["内审副本"]},
    "deep": {
        "印花目录": [],
        "展会图册": ["校样副本"],
        "录音索引": ["预处理", "转存"],
        "样张裁切": ["版式合成", "预处理", "转存"],
        "海报拼版": ["夜间副本", "版式合成", "预处理", "转存"],
    },
}


def citations(row):
    shape = row["job"]["shape"]
    paths = {} if shape == "empty" else EXPECTED["deep" if shape == "busy" else shape]
    names, edges = {}, {}
    first = None
    for t, turn in enumerate(row["turns"], 1):
        reply = turn.get("reply", {})
        for obj, kind, name in reply.get("objects", []):
            assert names.setdefault(obj, name) == name
        for link, s, kind, d in reply.get("links", []):
            assert kind in ("requires", "has_copy")
            edges[names[s], names[d]] = link
        expected = {}
        for project, mid in paths.items():
            chain = [project, *mid, "归档库"]
            refs = [edges.get(e) for e in zip(chain, chain[1:])]
            if all(refs):
                expected[project] = refs
        if paths and first is None and len(expected) == len(paths):
            first = t
    result = {
        "positive_at": first,
        "correct": False,
        "missing": [],
        "extra": [],
        "wrong": [],
    }
    if row["status"] != "answer":
        return result
    final = row["turns"][-1]["action"]
    entries = final.get("answer")
    valid = isinstance(entries, list) and all(isinstance(x, dict) for x in entries)
    given = {str(x.get("project")): x.get("via") for x in entries} if valid else {}
    result["missing"] = sorted(paths.keys() - given.keys())
    result["extra"] = sorted(given.keys() - paths.keys())
    result["wrong"] = sorted(
        n
        for n in given.keys() & paths.keys()
        if n not in expected or given[n] != expected[n]
    )
    result["correct"] = bool(
        valid
        and len(entries) == len(paths)
        and len(expected) == len(paths)
        and given == expected
        and (
            shape != "empty"
            or any(names.get(ref) == "归档库" for ref in row["complete"])
        )
        and all(
            isinstance(final.get(k), str) and final[k].strip()
            for k in ("unknown", "note")
        )
    )
    return result


def replay(row, path, case):
    from scope import ScopeReader

    reader = (
        ScopeReader if row["job"]["shape"] in ("busy", "empty") else pages.PageReader
    )
    with reader(path, row["task"], case, row["prefix"]) as g:
        for turn in row["turns"]:
            if "reply" in turn:
                assert g.call(turn["action"]) == turn["reply"], row["task"]
    now = json.loads(compact(g.close_record()))
    for name in now:
        assert now[name] == row[name]
    assert now["before"] == now["after"] == 1
    return now["scans"]


def verify_page(row):
    job = row["job"]
    assert row["model"] == job["model"] and row["case"] == job["case"]
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        path = Path(tmp) / "trial"
        pages.setup(path, job["shape"], job["seed"])
        assert replay(row, path, job["case"]) == row["scans"]
    return citations(row)


def archived():
    pairs = []
    source = online.ROOT.parent / "front-agent/evidence/followup"
    SCRATCH.mkdir(exist_ok=True)
    for p in sorted(source.glob("continuation-*.json")):
        row = json.loads(p.read_text())
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            path = Path(tmp) / "trial"
            fixture(path)
            costs = {}
            for case in ("continuation", "native"):
                with pages.Reader(
                    path, row["task"] + "-" + case, case, row["prefix"]
                ) as g:
                    for turn in row["turns"]:
                        if "reply" in turn:
                            assert g.call(turn["action"]) == turn["reply"]
                costs[case] = g.scans
            pairs.append(dict(source=p.name, tools=g.calls, **costs))
    assert len(pairs) == 3 and sum(x["continuation"] for x in pairs) == 62
    return pairs


def check_report(out, shape, target="归档库"):
    if out["status"] in {"no_match", "no_action"}:
        return
    assert out["status"] in {"complete", "partial"} and out["tools"] <= 8
    complete = out["status"] == "complete"
    result = out["result"]
    assert result["complete_in_scope"] == complete
    assert result["note"] and result["unknown"]
    assert complete or "未完成" in result["note"]
    expected = (
        {} if shape == "empty" else EXPECTED["deep" if shape == "busy" else shape]
    )
    if target == "库存库":
        expected = {"门店盘点": []}
    elif target == "账目库":
        expected = {"原料批次": [], "外卖结算": ["对账"]}
    names = {ref: name for ref, _, name in result["objects"]}
    edges = {ref: (names[s], kind, names[d]) for ref, s, kind, d in result["links"]}
    assert len(edges) == sum(out["page_sizes"])
    listed = set()
    for item in result["answer"]:
        project = item["project"]
        assert project not in listed
        listed.add(project)
        chain = [project, *expected[project], target]
        assert [edges[e] for e in item["via"]] == [
            (s, "has_copy" if d.endswith("副本") else "requires", d)
            for s, d in zip(chain, chain[1:])
        ]
    if complete:
        assert listed == expected.keys()
    out["paths"] = result["answer"]
    del out["result"]


def check_entry(row, full=True):
    from entry import execute, messages

    job = row["job"]
    assert messages(job)[1]["content"] == row["question"]
    wanted = [
        "归档库",
        "库存库",
        "账目库",
        "归档库",
        "归档库",
        "归档库",
        "库存库",
        "归档库",
        "账目库",
        "归档库",
        "账目库",
        "归档库",
    ] + [None] * 8
    wanted += [
        "归档库",
        None,
        "库存库",
        "账目库",
        None,
        "归档库",
        None,
        "归档库",
        "账目库",
        None,
        "账目库",
        None,
        "归档库",
        "库存库",
        None,
        "归档库",
        "归档库",
        None,
        "账目库",
        None,
    ]
    target = wanted[job["seed"] - 1]
    action = row["turns"][0].get("action", {}) if row["turns"] else {}
    if job["case"] == "gate":
        if set(action) == {"run"} and type(action["run"]) is bool:
            if action["run"]:
                action = (
                    row["turns"][1].get("action", {}) if len(row["turns"]) > 1 else {}
                )
            else:
                assert len(row["turns"]) == 1
                action = {"skip": True}
        else:
            action = {}
    correct = action == ({"name": target} if target else {"skip": True})
    plan = row.get("plan")
    if full:
        assert execute(job, row["prefix"], action) == plan
    assert bool(plan) == bool(correct and target)
    if plan:
        assert row["tools"] == plan["tools"] and row["status"] == plan["status"]
        check_report(dict(plan), job["shape"], target)
        correct = plan["status"] == "complete"
    else:
        assert row["tools"] == 0
    return {"correct": correct, "clear": bool(target), "direct": bool(plan)}


def followups(metrics):
    from follow import follow
    from scope import ScopeReader

    records = []
    SCRATCH.mkdir(exist_ok=True)
    for m in metrics:
        if m["group"] != "pages":
            continue
        r = json.loads((online.ROOT / m["file"]).read_text())
        shape = m["shape"]
        reader = ScopeReader if shape in ("empty", "busy") else pages.PageReader
        mode = "native" if m["case"] == "paged" else m["case"]
        pair = {"source": m["file"], "model_passed": m["correct"]}
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            root = Path(tmp)
            path = root / "trial"
            pages.setup(path, shape, m["seed"])
            for strategy in ("fixed", "grow"):
                with reader(path, r["task"] + "-" + strategy, mode, r["prefix"]) as g:
                    record = follow(
                        g,
                        r["turns"],
                        "归档库",
                        root / (strategy + ".json"),
                        strategy == "grow",
                    )
                assert g.at == g.after
                check_report(record, shape)
                pair[strategy] = record
        records.append(pair)
    return records


if __name__ == "__main__":
    print(archived())
    for p in sorted((online.ROOT / "evidence").glob("page*/*.json")):
        r = json.loads(p.read_text())
        print(p.parent.name, p.stem, r["model"], r["case"], r["status"], verify_page(r))
