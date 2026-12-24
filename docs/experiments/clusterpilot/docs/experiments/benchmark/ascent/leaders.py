"""Post hoc checks only. Summarize upstream trajectories without exporting benchmark text or solutions."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from math import isclose, sqrt
from pathlib import Path
from statistics import mean, stdev
import sys
from urllib.request import urlopen

from graph import HERE, OLD

sys.path[:0] = [str(OLD), str(OLD.parent)]
from prepare import download, REMOTE
import protocol as p
from transfer.public import run as base

PLAN = p.read(HERE / "plan.json")
TASK = "database_exploration"
TARGET = HERE / "leaders.json"
check = p.check


def retrieve(work, frozen):
    check(work.is_dir() and (work.stat().st_mode & 0o077) == 0, "private directory")
    local = work / "leaderboard.json"
    if not local.exists():
        with urlopen(PLAN["public"], timeout=60) as res:
            local.write_bytes(res.read())
    items = []
    for row in frozen["systems"]:
        name = row["file"]
        items.append(
            (
                f"https://raw.githubusercontent.com/{REMOTE}/{PLAN['commit']}/{name}",
                work / name,
                row["sha256"],
            )
        )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda a: download(*a), items))


def measure(trace, index, truth, ref, web):
    history = trace["result"]["metrics"]["question_history"]
    outcomes = trace["instance_outcomes"]
    check(
        len(history) == len(outcomes) == len(ref) == 40
        and trace["status"] == "completed",
        "run length",
    )
    rows = []
    for h, o, r in zip(history, outcomes, ref):
        key = int(h["question_id"])
        check(
            key == int(o["instance_id"]) == r["qid"]
            and h["question"] == truth[key]["question"]
            and p.fingerprint(h["question"].strip()) == r["question"]
            and h["ground_truth"] == truth[key]["answer"],
            "question or order",
        )
        good = h["correct"]
        n = h["num_queries"]
        check(
            0 <= n <= 15
            and good == o["success"]
            and o["reward"] == (round(1 - n / 15, 4) if good else 0),
            "score",
        )
        rows.append([int(good), n])
    agg = metrics(rows)
    check(
        isclose(agg["trace"], trace["result"]["score"] * 40, abs_tol=1e-8)
        and isclose(agg["score"], web["reward"], abs_tol=1e-8),
        "run reward",
    )
    interaction = [a["response"]["metadata"] for a in trace["interactions"]]
    return dict(
        index=index,
        **agg,
        interactions=len(interaction),
        sessions=len(
            {m["conversation_id"] for m in interaction if m.get("conversation_id")}
        ),
        with_memory_files=sum(bool(m.get("memory_files")) for m in interaction),
        positions=rows,
    )


def metrics(rows):
    return dict(
        score=round(sum((15 - n) for good, n in rows if good) / 15, 10),
        trace=round(sum(round(1 - n / 15, 4) for good, n in rows if good), 4),
        correct=sum(good for good, n in rows),
        before=sum(good for good, n in rows[:20]),
        after=sum(good for good, n in rows[20:]),
        queries=sum(n for _, n in rows),
        successful_queries=sum(n for good, n in rows if good),
        warm_one=sum(n == 1 for i, (_, n) in enumerate(rows) if i % 20),
        warm_one_correct=sum(
            n == 1 and good for i, (good, n) in enumerate(rows) if i % 20
        ),
    )


def totals(runs):
    scores = [v["score"] for v in runs]
    return dict(
        n=len(scores),
        mean=round(mean(scores), 9),
        sem=round(stdev(scores) / sqrt(len(scores)), 9) if len(scores) > 1 else None,
        trace=round(mean(r["trace"] for r in runs), 6),
        **{
            k: sum(r[k] for r in runs)
            for k in (
                "correct",
                "before",
                "after",
                "queries",
                "successful_queries",
                "warm_one",
                "warm_one_correct",
            )
        },
    )


def compile_report(work):
    online = work / "leaderboard.json"
    board = json.loads(online.read_bytes())
    task = {e["run_name"]: e for e in board["task_summary"] if e["task"] == TASK}
    points = {
        (e["run_name"], e["run_index"]): e
        for e in board["run_points"]
        if e["task"] == TASK
    }
    expected = [p.read(OLD / f"official02/graph-{i}.json.gz")["rows"] for i in range(5)]
    _, _, questions = base.pinned(work)
    truth = {q["question_id"]: q for group in questions for q in group}
    paths = sorted((work / "final_results/runs").glob("*/tasks/" + TASK + ".json.gz"))
    check(
        {path.parents[1].name for path in paths} == set(task),
        "published systems changed",
    )
    records = []
    for path in paths:
        key = path.parents[1].name
        data = json.loads(gzip.decompress(path.read_bytes()))
        trials = data["run_traces"]
        check(
            [item["run_index"] for item in trials] == list(range(task[key]["n_runs"])),
            "order",
        )
        runs = [
            measure(t["trace"], i, truth, expected[i], points[key, i])
            for i, t in enumerate(trials)
        ]
        system = trials[0]["trace"]["system"]
        params = {
            k: v
            for k, v in system["params"].items()
            if k
            in (
                "model",
                "version",
                "embedding_model",
                "top_k",
                "always_continue",
                "reasoning_effort",
            )
        }
        report = totals(runs)
        check(
            isclose(report["mean"], task[key]["reward_mean"], abs_tol=1e-8)
            and isclose(report["sem"] or 0, task[key]["reward_se"], abs_tol=1e-8),
            "online score",
        )
        records.append(
            dict(
                name=key,
                file=str(path.relative_to(work)),
                sha256=p.sha(path),
                params=params,
                runs=runs,
                **report,
            )
        )
    return dict(
        commit=PLAN["commit"],
        board_url=PLAN["public"],
        updated=board["last_updated"],
        board_sha256=p.sha(online),
        columns=["correct", "query_count"],
        systems=sorted(records, key=lambda e: (e["n"], e["mean"]), reverse=True),
    )


def verify(report):
    for s in report["systems"]:
        check([r["index"] for r in s["runs"]] == list(range(s["n"])), "indices")
        for r in s["runs"]:
            rows = r["positions"]
            check(
                len(rows) == 40
                and all(good in (1, 0) and 0 <= n <= 15 for good, n in rows),
                "rows",
            )
            check(all(r[k] == v for k, v in metrics(rows).items()), "rollup")
        check(all(s[k] == v for k, v in totals(s["runs"]).items()), "published total")
    top = max((s for s in report["systems"] if s["n"] == 5), key=lambda s: s["mean"])
    check(
        isclose(top["mean"], PLAN["published_reward"])
        and top["correct"] == PLAN["published_correct"]
        and isclose(top["trace"], PLAN["published_rounded_trace"]),
        "target",
    )
    return top


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    if a.fetch:
        retrieve(a.work, p.read(TARGET))
    if a.save:
        doc = compile_report(a.work)
        verify(doc)
        p.write(TARGET, doc)
    result = p.read(TARGET)
    if a.work:
        check(compile_report(a.work) == result, "public data changed")
    verify(result)
    for s in result["systems"]:
        print(
            s["name"],
            s["n"],
            f"{s['mean']:.6f}",
            s["correct"],
            s["before"],
            s["after"],
            s["successful_queries"],
            s["warm_one"],
        )
