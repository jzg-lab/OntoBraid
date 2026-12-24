"""Offline checks. Re-run recorded tool actions only, never generate or repair a report."""

import argparse
import hashlib
import json
import re
from collections import Counter

import replica_sites
from guided import VIEWS, finish, grouped, project_paths, timeline
from host import CAP, ROOT, compact, width, workspace
from judge import CONFIRMED, EVIDENCE, REPLICAS, ROUTES, check_key, evaluate, route
from routing import DISCOVERY
from sources import CASES
from trial import LOCAL, REMOTE, design, digest, group_of, parse
from wire import extend, initial, options


def read_fixture(name):
    # Independently compare what is available to each interface in one fixture.
    with workspace({"case": name, "method": "free"}, "verify") as t:
        target = t.target
        page = t.call({"page": target})["graph"]
        while page.get("next"):
            part = t.call({"more": page.pop("next")})["graph"]
            for k in ("objects", "links"):
                page[k].extend(part[k])
            if part.get("next"):
                page["next"] = part["next"]
            page["truncated"] = part["truncated"]
        assert not page["truncated"]
        joined = t.call({"bundle": target})
        assert page == joined["graph"]
        for store in ("log", "change"):
            assert t.call({store: target}) == {store: joined[store]}
        assert "error" in t.call({"log": "未选库"})
        if name == "restricted":
            assert "展厅预览" not in compact(joined)
        names = {i: title for i, kind, title in page["objects"]}
        for _, kind, title in page["objects"]:
            assert (title in REPLICAS) == (kind == "replica")
        assert ROUTES[name].keys() == {
            v for _, kind, v in page["objects"] if kind == "project"
        }
        edges = {(names[s], k, names[d]) for _, s, k, d in page["links"]}
        for project, middle in ROUTES[name].items():
            assert set(route([project, *middle, target])) <= edges
        # A restricted display must contain the same visible evidence.
        items = grouped(joined)["可见登记项目"]
        assert {item["project"] for item in items} == ROUTES[name].keys()
        for item in items:
            project = item["project"]
            labels = {ref: (names[s], k, names[d]) for ref, s, k, d in page["links"]}
            assert [labels[link] for link in item["via"]] == route(
                [project, *ROUTES[name][project], target]
            )
            for store in ("log", "change"):
                assert item[store] == [v for v in joined[store] if v[1] == project]
        return joined


def inputs():
    fixtures = {}
    for name in (*CASES, *replica_sites.CASES):
        check_key(name)
        fixtures[name] = read_fixture(name)
        check_views(name, fixtures[name])
        by_name = EVIDENCE[name]
        pending = {p for p, (state, _) in by_name.items() if state == "未知"}
        with workspace(
            {"case": name, "method": "targeted", "routing": True}, "verify"
        ) as t:
            returned = t.call({"check_gaps": t.base.target})
            subset = returned.pop("routes")
            assert returned == fixtures[name] and subset.keys() == pending
        with workspace(
            {"case": name, "method": "bulk", "routing": True}, "verify"
        ) as t:
            all_rows = t.call({"all_sources": t.base.target})["routes"]
            assert all_rows.keys() == by_name.keys()
            assert subset == {k: all_rows[k] for k in pending}
            current = {t.base.target: "在用", "新库": "已迁"}
            assert CONFIRMED.get(name, {}) == {
                key: (current[snapshot[3]], [snapshot[0]])
                for key, snapshot in subset.items()
                if snapshot and snapshot[1:3] == [30, "生效"]
            }
        if name in CASES:
            check_discovery(name, fixtures[name], all_rows, DISCOVERY)
        check_discovery(name, fixtures[name], all_rows, replica_sites.METHODS)
    assert fixtures["chain"]["graph"] == fixtures["revised"]["graph"]
    for k in ("log", "change"):
        assert fixtures["chain"][k] != fixtures["revised"][k]
        assert fixtures["chain"][k] == fixtures["crowd"][k]
    print(len(fixtures), "fixtures match their visible paths and ledgers")


def check_views(name, expected):
    jobs = [{"case": name, "method": m, "guided": True} for m in VIEWS]
    assert initial(jobs[0]) == initial(jobs[1]) == initial(jobs[2])
    plain, explained, ordered = [finish(j, expected) for j in jobs]
    assert plain[1] == explained[1]
    assert explained[0] == ordered[0] and explained[0] != plain[0]
    lines = timeline(expected).splitlines()[2:]
    for item in grouped(expected)["可见登记项目"]:
        assert lines.pop(0) == f"project {item['project']}，via {compact(item['via'])}"
        events = {
            f"  {k} 第{day}天 {event}，记录号 {ref}": day
            for k in ("log", "change")
            for ref, _, day, event in item[k]
        }
        days = [events.pop(lines.pop(0)) for _ in range(len(events))]
        assert not events and days == sorted(days, reverse=True)
    assert not lines


def check_discovery(name, expected, routes, methods):
    jobs = [
        {"case": name, "method": m, "routing": True, "native": True} for m in methods
    ]
    if methods == replica_sites.METHODS:
        original, explanation, paths = jobs
        if name in CASES:
            menu = {**original, "method": "menu"}
            assert initial(menu) == initial(original) and options(menu) == options(
                original
            )
        assert initial(original) == initial(explanation) == initial(paths)
        baseline = options(original)
        assert baseline == options(paths)
        rule = options(explanation)
        graph = rule["tools"][0]["function"]
        original_text = baseline["tools"][0]["function"]["description"]
        assert (
            graph["description"].startswith(original_text)
            and graph["description"] != original_text
        )
        graph["description"] = original_text
        assert rule == baseline
    else:
        plain, linked, asked = jobs
        assert options(plain) == options(linked) == options(asked)
        assert initial(plain) == initial(linked)
        assert initial(plain)[0] == initial(asked)[0]
        assert initial(asked)[1]["content"].startswith(initial(plain)[1]["content"])
    for job in jobs:
        with workspace(job, "verify") as t:
            assert "error" in t.call({"snapshot": "未见项目"})
            rows = t.batch([{k: t.base.target} for k in ("graph", "log", "change")])
            raw = {k: v for data in rows for k, v in data.items()}
            if job["method"] == "paths":
                assert raw.pop("登记项目路径") == project_paths(expected["graph"])
            if job["method"] == "linked":
                assert raw.pop("可查资料") == {
                    t.base.target: ["log", "change"],
                    **{p: ["snapshot"] for p in routes},
                }
            assert raw == expected
            for p, record in routes.items():
                assert t.call({"snapshot": p}) == {"routes": {p: record}}


def verify(row):
    job = row["job"]
    history = initial(job)
    assert row["question"] == history[1]["content"]
    assert 0 < len(row["turns"]) <= CAP + 1
    assert re.fullmatch("[0-9]{4}", row["prefix"])
    if job["case"] == "restricted":
        assert all("展厅预览" not in compact(t.get("reply", [])) for t in row["turns"])
    with workspace(job, row["prefix"]) as host:
        for no, turn in enumerate(row["turns"], 1):
            assert turn["input_digest"] == digest(history)
            final = no == len(row["turns"])
            if "usage" in turn:
                u = turn["usage"]
                assert u["served"] == job["model"]
                assert u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"]
                assert (
                    u["total_tokens"] >= 0
                    and min(u["prompt_tokens"], u["completion_tokens"], u["elapsed_ms"])
                    >= 0
                )
            else:
                assert final and "action" not in turn
            obj = turn.get("action")
            if obj is not None:
                assert parse(compact(obj)) == obj
            if "reply" not in turn:
                assert final
                if row["status"] == "answer":
                    assert "answer" in turn["action"]
                    assert turn["format"] == (
                        "report" if job.get("native") else "object"
                    )
                elif row["status"] == "limit":
                    assert len(turn["action"]["ask"]) + host.called > CAP
                else:
                    assert row["status"] == "format" or "usage" not in turn
                continue
            assert obj is not None and set(obj) == {"ask"}
            assert 0 < len(obj["ask"]) <= width(job["method"])
            assert host.called + len(obj["ask"]) <= CAP
            assert turn["format"] == ("functions" if job.get("native") else "object")
            out = host.batch(obj["ask"])
            assert out == turn["reply"] and turn["tool_ms"] >= 0
            stop = (
                host.reader.stopped
                or any(x.get("error") == "budget" for x in out)
                or (job.get("guided") and "error" in out[0])
            )
            if stop:
                assert final and row["status"] == "stopped"
                break
            assert not final
            extend(history, job, obj, out)
    now = json.loads(compact(host.record()))
    assert now == row["host"]
    if not job.get("version"):
        assert now["before"] == now["after"] == 1
        assert len(now["graph_reads"]) <= 22
    metric = evaluate(row)
    assert metric["tools"] == now["tools"]
    assert not metric["correct"] or metric["rounds"] == metric["responses"]
    return metric


def scan(tag, partial=False):
    if not re.fullmatch("[a-z0-9-]{1,30}", tag):
        raise ValueError("invalid batch name")
    files = sorted((ROOT / "evidence" / tag).glob("*.json"))
    assert files
    first = json.loads(files[0].read_text())["job"]
    jobs = design((LOCAL,) if first["model"] == LOCAL else REMOTE, group_of(first))
    if not partial:
        assert [p.stem for p in files] == [f"{i:03}" for i in range(len(jobs))]
    prefixes = set()
    results = []
    for p in files:
        row = json.loads(p.read_text())
        assert row["job"] == jobs[int(p.stem)]
        assert row["prefix"] not in prefixes
        prefixes.add(row["prefix"])
        result = verify(row)
        results.append({"file": str(p.relative_to(ROOT)), **result})
    print(tag, len(results), Counter(r["reason"] for r in results))
    return results


def manifest(files):
    return "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}\n"
        for p in sorted(files)
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--batch", nargs="+")
    cli.add_argument("--partial", action="store_true")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    if not __debug__ or (args.write and (args.batch or args.partial)):
        cli.error("require full archived set and assertions for derived outputs")
    inputs()
    if args.batch:
        for tag in args.batch:
            scan(tag, args.partial)
    else:
        from tally import ARCHIVE, outputs

        results = []
        for tag in ARCHIVE:
            results.extend(scan(tag))
        files = [ROOT / m["file"] for m in results]
        expected = manifest(files)
        archive = ROOT / "evidence.sha256"
        if args.write and not archive.exists():
            archive.write_text(expected)
        assert archive.read_text() == expected
        for name, body in outputs(results).items():
            if args.write:
                (ROOT / name).write_text(body)
            assert (ROOT / name).read_text() == body
        print(len(results), "fresh conversations verified")
