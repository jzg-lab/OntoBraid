"""Offline evidence checks. This program has no transport configuration."""

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter

import agent
import branching
import bundle_grade
import bundle_trial
import design
import diagnose
import direction_trial
import formats
import fresh
import front_grade
import front_trial
import grade_link
import keys_trial
import link_trial
import pivot_grade
import pivots
import purpose
import purpose_grade
import redirect
import replica_grade
import replicas
import roles
import staged
import switching
import timeline
import turning
from common import LOCAL, REMOTE, ROOT, SESSIONS, TRIAL, read, safe
from fixtures import generate, shape
from grade import saved_path, score
from graph import opened
from host import Host
from oracle import claims, reachable
from projection import latest

KERNEL = {
    "sweep": "sweep.py",
    "pairs": "pair_sweep.py",
    "paired-pages": "paired_pages.py",
    "ceiling": "ceiling.py",
    "lookup": "lookup.py",
    "routes": "route_sweep.py",
    "scan-budget": "scan_budget.py",
    "skew": "skew.py",
    "resolve": "resolve.py",
    "sharing": "sharing.py",
    "path-budget": "path_budget.py",
    "pivots": "pivot_sweep.py",
    "pivot-time": "pivot_time.py",
    "copy-order": "copy_order.py",
    "copy-pages": "copy_pages.py",
    "front-pages": "front_pages.py",
    "intersection": "intersection.py",
    "intersection-control": "intersection_control.py",
}
PROBES = (
    "local",
    "remote",
    "local-contrast",
    "remote-contrast",
    "local-names",
    "remote-names",
    "local-terms",
    "local-worlds",
    "remote-worlds",
    "local-clutter",
    "local-factor",
    "remote-factor",
    "local-endpoints",
    "remote-endpoints",
    "local-verdict",
    "remote-verdict",
    "local-omission",
    "remote-omission",
    "local-holdout",
    "remote-holdout",
    "local-signatures",
    "remote-signatures",
    "local-choices",
    "remote-choices",
    "local-progression",
    "local-timeline",
    "remote-timeline",
    "local-turning",
    "remote-turning",
    "local-redirect",
    "remote-redirect",
    "local-roles",
    "remote-roles",
)
TASKS = (
    "pressure",
    "walk",
    "extreme",
    "output",
    "drill",
    "edge",
    "latency",
    "expand",
    "explicit",
)
LINKS = (
    "remote-link",
    "local-link",
    "local-staged",
    "local-formats",
    "local-switching",
    "remote-switching",
    "local-branching",
    "remote-pivots",
)
BUNDLES = ("local-bundles", "local-keys", "remote-bundles")
FRONT = ("remote-front", "remote-direction", "remote-fresh")
COPIES = ("remote-replicas", "remote-purpose")
EVIDENCE = ROOT / "evidence"


def metering(r):
    turns = r["turns"]
    assert turns and r["job"]["model"] in (LOCAL, *REMOTE)
    for t in turns:
        if "action" in t:
            assert (
                safe(t["action"])
                and "error" not in t
                and t.get("finish") not in ("length", "content_filter")
            )
        if "usage" not in t:
            assert "error" in t
            continue
        bill = t["usage"]
        if t.get("error") != "model_mismatch":
            assert bill["served"] == r["job"]["model"]
        assert all(
            type(bill[k]) is int and bill[k] >= 0
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        )
        assert bill["total_tokens"] == bill["prompt_tokens"] + bill["completion_tokens"]
        assert t["ms"] >= 0


def raw(tag):
    return sorted(read(SESSIONS / (tag + ".jsonl")), key=lambda r: r["n"])


def verify_shared(row):
    """For short-link runs reproduce actions and grading with one shared index."""
    j = row["job"]
    g, root, ledgers = generate(shape(j["axis"], j["size"], j["seed"]))
    with opened(g) as k:
        host = Host(k, dict(j, shared_paths=True), root, ledgers)
        for turn in row["turns"]:
            if "reply" in turn:
                assert host.batch(turn["action"]["ask"]) == turn["reply"]
        record = host.record()
    saved = row["host"]
    if "starts" in record["paths"]:
        refs = record["paths"]
        assert {key: saved_path(refs, key) for key in refs["starts"]} == saved["paths"]
        assert {**record, "paths": saved["paths"]} == saved
    else:
        assert record == saved
    assert score(row) == score({**row, "host": record})


def tasks(tag, partial=False, replay=False):
    data = raw(tag)
    jobs = design.jobs(tag)
    assert partial or len(data) == len(jobs), (tag, len(data), len(jobs))
    seen = set()
    paired_inputs = {}
    scores = []
    for r in data:
        n = r["n"]
        assert 0 <= n < len(jobs) and n not in seen
        seen.add(n)
        j = jobs[n]
        assert r["job"] == j
        metering(r)
        if tag == "latency":
            pair = j["model"], j["size"], j["method"]
            fingerprint = r["turns"][0]["input"]
            assert paired_inputs.setdefault(pair, fingerprint) == fingerprint
        if replay:
            agent.run(j, saved=r)
            if any(
                op == "short"
                for t in r["turns"]
                if "reply" in t
                for op, _ in t["action"]["ask"]
            ):
                verify_shared(r)
        item = score(r)
        assert item["tools"] <= j["cap"]
        assert not item["success"] or (
            item["content"] and item["coverage"] and item["status"] == "answer"
        )
        scores.append(item)
    return scores


def source_for(tag):
    if tag in TASKS:
        return agent
    if tag in PROBES:
        return diagnose.probe_source(tag)
    if tag in BUNDLES:
        return bundle_trial
    return {
        "staged": staged,
        "formats": formats,
        "switching": switching,
        "link": link_trial,
        "branching": branching,
        "pivots": pivots,
        "front": front_trial,
        "direction": direction_trial,
        "fresh": fresh,
        "purpose": purpose,
        "replicas": replicas,
    }[tag.split("-")[-1]]


def check_links(tag, partial=False, replay=False):
    rows = raw(tag)
    source = source_for(tag)
    jobs = source.jobs(tag.startswith("local"))
    assert partial or len(rows) == len(jobs)
    result = []
    seen = set()
    for r in rows:
        n = r["n"]
        assert 0 <= n < len(jobs) and n not in seen
        seen.add(n)
        assert jobs[n] == r["job"]
        metering(r)
        if replay:
            source.run(r["job"], saved=r)
        item = pivot_grade.score(r) if source is pivots else grade_link.score(r)
        assert (
            item["reads"] <= link_trial.CAP
            and item["scans"] <= item["reads"] * link_trial.SCANS
        )
        result.append(item)
    return result


def check_bundles(tag, partial=False, replay=False):
    rows = raw(tag)
    jobs = (
        keys_trial.jobs()
        if tag == "local-keys"
        else bundle_trial.jobs(tag.startswith("local"))
    )
    assert partial or len(rows) == len(jobs)
    assert len({r["n"] for r in rows}) == len(rows)
    result = []
    for r in rows:
        assert 0 <= r["n"] < len(jobs) and r["job"] == jobs[r["n"]]
        metering(r)
        if replay:
            bundle_grade.replay(r)
        item = bundle_grade.score(r)
        assert item["tools"] <= item["cap"]
        result.append(item)
    return result


def verify_bindings(tags):
    # The same per-project evidence has to underlie every answer format.
    bindings = {}
    for tag in BUNDLES:
        if tag not in tags:
            continue
        for row in raw(tag):
            j = row["job"]
            k = j["axis"], j["size"], j["seed"], j["change"]
            h = row["host"]
            if h["coverage"]:
                refs = (h["mapping"], h["projection"], h["page_hash"])
                assert bindings.setdefault(k, refs) == refs


def check_front(tag, partial=False, replay=False):
    data = raw(tag)
    source = source_for(tag)
    jobs = source.jobs()
    assert partial or len(data) == len(jobs)
    assert len({r["n"] for r in data}) == len(data)
    scores = []
    same_input = {}
    if source is direction_trial:
        base_inputs = {
            (v["job"]["case"], v["job"]["model"]): v["turns"][0]["input"]
            for v in read(EVIDENCE / "remote-front.jsonl")
            if v["job"]["method"] == "bare"
        }
    for r in data:
        assert 0 <= r["n"] < len(jobs) and r["job"] == jobs[r["n"]]
        metering(r)
        if r["job"]["method"] in front_trial.FILTERED:
            key = r["job"]["model"], r["job"]["case"]
            fingerprint = r["turns"][0]["input"]
            assert same_input.setdefault(key, fingerprint) == fingerprint
        if tag == "remote-direction":
            key = (r["job"]["case"], r["job"]["method"])
            fp = r["turns"][0]["input"]
            assert same_input.setdefault(key, fp) == fp
            if r["job"]["method"] == "bare":
                assert base_inputs[key[0], r["job"]["model"]] == fp
        if replay:
            source.run(r["job"], saved=r)
        s = (
            front_grade.score(r, fresh.materials, ("both_yes", "both_no"))
            if source is fresh
            else front_grade.score(r)
        )
        assert s["reads"] <= front_trial.CAP and s["tools"] <= front_trial.CAP
        scores.append(s)
    return scores


def verify_directions():
    for case in direction_trial.CASES:
        with front_trial.session(case) as (host, selection, term):
            src = selection["objects"][0][0]
            first, _ = front_trial.call(host, "bare", ["search", {"term": term}])
            target = next(r[0] for r in first["objects"] if r[2] == term)
            assert (
                "error"
                in direction_trial.invoke(
                    host, "pinned", ["other_end", {"query": "u3"}]
                )[0]
            )
            args = {"from": src, "to": target, "reverse": case == "crowd_in"}
            q, _ = direction_trial.invoke(host, "pinned", ["dependency_route", args])
            assert q["decision"] == "unknown"
            action = ["other_end", {"query": q["other_end"]}]
            other, req = direction_trial.invoke(host, "pinned", action)
            assert req[0][0] == {**args, "reverse": not args["reverse"]}
            assert other["decision"] == (
                "unknown" if case == "crowd_both" else "connected"
            )
            assert "error" in direction_trial.invoke(host, "pinned", action)[0]
            assert host.calls == 4
    for j in direction_trial.jobs():
        old, details = front_trial.question(dict(j, method="bare"), "nf1", "东京21")
        new, options = direction_trial.prompt(j, "nf1", "东京21")
        assert new == old
        if j["method"] == "pinned":
            assert options["tools"].pop(-2)["function"]["name"] == "other_end"
        dst = options["tools"][-2]["function"]
        expected = details["tools"][-2]["function"]["description"]
        assert dst["description"].startswith(expected)
        dst["description"] = expected
        assert options == details
    print("verified 3 direction cases and 7 menus")


def verify_explicit():
    """Prove the two tools convey the same rows before measuring how they are used."""
    seen = set()
    for job in design.cells("explicit"):
        key = job["seed"], job["axis"], job["size"]
        if key in seen:
            continue
        seen.add(key)
        g, root, ledgers = generate(shape(job["axis"], job["size"], job["seed"]))
        nodes, _, _ = reachable(g, root)
        expected = claims(nodes, ledgers)
        with opened(g) as k:
            a, b = (
                Host(k, dict(job, method=m), root, ledgers) for m in ("recent", "many")
            )
            rows = a.batch([["recent", {"database": a.root}]])[0]["rows"]
            short = b.batch([["short", {"database": b.root}]])[0]["rows"]
            assert a.pages == b.pages and len(rows) == len(short) == len(expected)
            assert {r[0] for r in rows} == set(expected)
            refs = [r[2] for r in short]
            paths = {}
            for offset in range(0, len(refs), 32):
                items = b.batch(
                    [["inspect_many", {"paths": refs[offset : offset + 32]}]]
                )[0]["paths"]
                paths.update({(p, key): edges for p, key, edges in items})
            assert len(paths) == len(short)
            for row, (project, title, ref, hops, records) in zip(rows, short):
                edges = paths[project, ref]
                assert row == [project, title, edges, records] and len(edges) == hops
                assert all(r[1] == project for r in records)
                assert sorted(r[0] for r in records) == expected[project][1]
            assert not (a.fail or b.fail) and b.calls <= job["cap"]
    assert len(seen) == 16
    print("verified equivalent full and expandable evidence on 16 workspaces")


def verify_fresh():
    # A correct agent cannot infer the hidden middle from these two replies.
    indistinguishable = {}
    for case in fresh.CASES:
        term, src, dst, truth, path = front_grade.facts(case, fresh.materials)
        results = []
        baseline = None
        for method in fresh.METHODS:
            with fresh.session(case) as (host, selection, query):
                p = selection["objects"][0][0]
                assert host.selected_project == host.objects[src] == p and term == query
                msg, menu = fresh.prompt({"method": method}, p, query)
                assert (
                    term in msg[-1]["content"] and fresh.PROJECT in msg[-1]["content"]
                )
                desc = menu["tools"][1]["function"]["description"]
                if method == "clarified":
                    assert desc.endswith(fresh.CANDIDATE["dependency_route"])
                if method == "focus":
                    assert (
                        "reverse" not in desc
                        and "from" not in desc
                        and "database" in desc
                    )
                if method == "previous":
                    baseline = (msg, menu)
                    assert desc.endswith(front_trial.TEXT["dependency_route"])
                if method == "clarified":
                    other = menu["tools"][1]["function"]
                    other["description"] = desc.replace(
                        fresh.CANDIDATE["dependency_route"],
                        front_trial.TEXT["dependency_route"],
                    )
                    assert (msg, menu) == baseline
                    other["description"] = desc
                answer, _ = fresh.invoke(host, method, ["resolve_name", {"term": term}])
                assert not answer["truncated"]
                if dst is None:
                    assert len(answer["objects"]) == (2 if truth == "同名" else 0)
                    continue
                d = host.objects[dst]
                assert answer["objects"] == [[d, "database", term]]
                pair = []
                for rev in (False, True):
                    args = {"from": p, "to": d, "reverse": rev}
                    action = (
                        [
                            "project_route",
                            {"database": d, "start": "库" if rev else "项目"},
                        ]
                        if method == "focus"
                        else ["dependency_route", args]
                    )
                    reply, reads = fresh.invoke(host, method, action)
                    assert reads[0][0] == args
                    busy = case.startswith(("both_", "in_" if rev else "out_"))
                    expected = (
                        "unknown"
                        if busy
                        else "connected"
                        if truth == "依赖"
                        else "no_path_in_scope"
                    )
                    assert reply["decision"] == expected, (case, rev, reply)
                    if expected == "connected":
                        assert reply["hops"] == len(path) and reply["omitted"] == max(
                            0, len(path) - 2
                        )
                    pair.append(reply)
                if case == "opposite" or "_" in case:
                    assert host.call({"from": d, "to": p})["decision"] == "connected"
                if case.startswith("both_"):
                    assert (truth == "依赖") == case.endswith("_yes")
                    observation = (msg, menu, answer, pair)
                    assert (
                        indistinguishable.setdefault(method, observation) == observation
                    )
                results.append(pair)
        assert (
            not results or len(results) == 3 and results[0] == results[1] == results[2]
        )
    assert set(indistinguishable) == set(fresh.METHODS)
    print("verified 12 new workspaces, equivalent reads and reverse-direction controls")


def check_copies(tag, partial=False, replay=False):
    data = raw(tag)
    runner = source_for(tag)
    grader = purpose_grade if runner is purpose else replica_grade
    jobs = runner.jobs()
    assert partial or len(data) == len(jobs)
    assert len({r["n"] for r in data}) == len(data)
    scores = []
    for r in data:
        assert 0 <= r["n"] < len(jobs) and r["job"] == jobs[r["n"]]
        metering(r)
        if replay:
            runner.run(r["job"], saved=r)
        s = grader.score(r)
        assert s["tools"] <= 2
        scores.append(s)
    return scores


def verify_timeline():
    seen = 0
    for j in timeline.jobs(True):
        if j["repeat"] or j["variant"] != "raw":
            continue
        events = latest(timeline.events(j["index"], j["swapped"]))
        actions = {row[-1] for row in events}
        states = {"已迁" if action == "完成切走" else "在用" for action in actions}
        state = next(iter(states)) if len(states) == 1 else "未知"
        assert {"proof": sorted(r[0] for r in events), "state": state} == diagnose.gold(
            j
        )
        seen += 1
    assert seen == 24
    return seen


def verify_roles():
    """All 16 phrasings per scene must preserve the directed question."""
    seen = set()
    for j in roles.jobs(False):
        msg, opts = roles.request(j)
        assert len(msg) == 2 and opts["response_format"]
        seen.add(msg[0]["content"] + msg[1]["content"])
        case, first = turning.FIRST[j["index"]]
        base = diagnose.gold(dict(j, kind="turning"))
        rev = first if j["target"] % 2 else not first
        expected = {**base, "reverse": rev}
        assert roles.canonical(j["variant"], diagnose.gold(j)) == expected
        args = msg[1]["content"].split("上次调用参数 ")[1].split("，返回 ")[0]
        assert roles.canonical(j["variant"], json.loads(args)) == {
            **base,
            "reverse": first,
        }
        suffix = msg[1]["content"].split("请")[-1]
        if j["target"] >= 2:
            assert suffix.startswith("从库端" if rev else "从项目端")
        else:
            assert suffix.startswith("仍从原来一端" if rev == first else "改从另一端")
    assert len(seen) == 192
    for i, (case, first) in enumerate(turning.FIRST):
        g, s, t = link_trial.workspace(case)
        with opened(g) as k:
            for rev in (False, True):
                h = link_trial.Tools(k, s, t, "route")
                a = h.call(
                    [
                        "dependency_route",
                        {"from": f"n{s}", "to": f"n{t}", "reverse": rev},
                    ]
                )
                if rev == first:
                    assert a == turning.observed(i)
                else:
                    assert (a["decision"] == "unknown") == (case == "crowd_both")
    print("verified parameters, explicit and relative starts for 192 conditions")


def verify_small(tags):
    probes = {}
    for tag in tags:
        rows = diagnose.check(tag)
        for q in raw(tag):
            metering(q)
        if tag.startswith("local"):
            diagnose.repeated(rows)
        probes[tag] = rows
        print(tag, len(rows), Counter(q["status"] for q in rows), flush=True)
    for tag, rows in probes.items():
        if tag.endswith(("-turning", "-redirect")):
            paired = tag.endswith("-redirect")
            assert len({q["input"] for q in rows}) == (96 if paired else 72)
            for i, (case, initial) in enumerate(turning.FIRST):
                if paired:
                    g, pairs = redirect.workspace(i)
                    s, t, rev = pairs[0]
                    assert rev == initial
                else:
                    g, s, t = link_trial.workspace(case)
                nodes, _, dist = reachable(g, t)
                with opened(g) as k:
                    host = link_trial.Tools(k, s, t, "route")
                    result = host.call(
                        [
                            "dependency_route",
                            {"from": f"n{s}", "to": f"n{t}", "reverse": not initial},
                        ]
                    )
                    expected = (
                        "unknown"
                        if case == "crowd_both"
                        else "no_path_in_scope"
                        if s not in nodes
                        else {"connected": {"hops": dist[s], "omitted": 0}}
                    )
                    assert result["decision"] == expected
            if paired:
                for q in rows:
                    prior = redirect.records(q)
                    target = prior[q["target"] // 2]
                    assert diagnose.gold(dict(q, variant="args")) == {
                        **target["args"],
                        "reverse": not target["args"]["reverse"],
                    }
                    assert diagnose.gold(dict(q, variant="query")) == {
                        "query": target["query"]
                    }
                    assert (
                        redirect.request(dict(q, variant="query"))[0][1]
                        == redirect.request(dict(q, variant="args"))[0][1]
                    )
        if tag.endswith("-timeline"):
            verify_timeline()
            prior = tag.split("-")[0]
            if prior in probes:
                anchor = {
                    v["input"]
                    for v in probes[prior]
                    if v["kind"] == "event"
                    and v["index"] == 7
                    and not v["swapped"]
                    and v["fmt"] == "constrained"
                    and v["variant"] == "proof-state"
                }
                assert len(anchor) == 1 and anchor == {
                    r["input"] for r in rows if r["variant"] == "anchor"
                }
        if tag.startswith("remote"):
            local = tag.replace("remote", "local", 1)
            if local in probes:
                x = Counter(r["input"] for r in probes[local] if r["repeat"] == 0)
                for label in REMOTE:
                    assert x == Counter(r["input"] for r in rows if r["model"] == label)
        if tag.endswith("-factor"):
            for key, suffix, variant in (
                ("000", "worlds", "chain"),
                ("111", "clutter", "clean"),
            ):
                prior = tag.replace("factor", suffix)
                if prior not in probes:
                    continue
                v = Counter(q["input"] for q in rows if q["variant"] == key)
                assert v == Counter(
                    q["input"] for q in probes[prior] if q["variant"] == variant
                )
    return probes


def checksum(tags):
    lines = []
    for tag in sorted(tags):
        path = EVIDENCE / (tag + ".jsonl")
        lines.append(
            hashlib.sha256(path.read_bytes()).hexdigest()
            + "  "
            + str(path.relative_to(ROOT))
        )
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--kernel",
        action="store_true",
        help="also rebuild all deterministic stress cases",
    )
    cli.add_argument(
        "--seal",
        action="store_true",
        help="write a new hash list only if it does not yet exist",
    )
    cli.add_argument(
        "--only", nargs="+", help="verify completed batches from the experiment"
    )
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    all_tags = (*PROBES, *TASKS, *LINKS, *BUNDLES, *FRONT, *COPIES, *KERNEL)
    tags = args.only or all_tags
    if TRIAL:
        if args.seal or args.kernel:
            raise SystemExit(
                "Use the original evidence directory to verify or seal kernel sweeps."
            )
        tags = args.only or sorted(p.stem for p in SESSIONS.glob("*.jsonl"))
        if not tags or set(tags) & set(KERNEL):
            raise SystemExit("Select a folder with completed session batches.")
    assert set(tags) <= set(all_tags)
    if not args.only and not TRIAL:
        assert {p.stem for p in EVIDENCE.glob("*.jsonl")} == set(all_tags)
    path = ROOT / "evidence.sha256"
    if not args.only and not args.seal and not TRIAL:
        assert checksum(tags) == path.read_text()
    verify_small([tag for tag in PROBES if tag in tags])
    for tag in LINKS:
        if tag in tags:
            items = check_links(tag, replay=True)
            print(tag, len(items), Counter(r["status"] for r in items), flush=True)
    for tag in TASKS:
        if tag in tags:
            items = tasks(tag, replay=True)
            print(tag, len(items), Counter(r["status"] for r in items), flush=True)
    verify_bindings(tags)
    for tag in COPIES:
        if tag in tags:
            items = check_copies(tag, replay=True)
            print(tag, len(items), Counter(r["status"] for r in items), flush=True)
    for tag in FRONT:
        if tag in tags:
            items = check_front(tag, replay=True)
            print(tag, len(items), Counter(r["status"] for r in items), flush=True)
    for tag in BUNDLES:
        if tag in tags:
            items = check_bundles(tag, replay=True)
            print(tag, len(items), Counter(r["status"] for r in items), flush=True)
    if args.kernel and not args.only:
        bundle_grade.verify_inputs()
        front_grade.preflight()
        replica_grade.preflight()
        purpose_grade.preflight()
        pivot_grade.preflight()
        verify_directions()
        verify_explicit()
        verify_roles()
        verify_fresh()
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "adapter_check.py")], check=True, cwd=ROOT
        )
    for tag, script in KERNEL.items():
        if tag in tags and args.kernel:
            subprocess.run(
                [sys.executable, "-B", str(ROOT / script), "--replay"],
                check=True,
                cwd=ROOT,
            )
    if args.seal:
        assert not args.only and args.kernel
        with path.open("x") as output:
            output.write(checksum(all_tags))
    print("verified", len(tags), "batches", flush=True)


if __name__ == "__main__":
    main()
