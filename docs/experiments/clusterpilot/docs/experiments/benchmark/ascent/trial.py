"""Run a frozen experiment recipe with unmodified CL-Bench task and scoring."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import json
import sys
import os
import time
import importlib
import statistics
from graph import HERE, OLD


def setup(w):
    os.umask(0o077)
    os.chdir(w / "meta")
    os.environ.update(
        HOME=str(w / "home"),
        TMPDIR=str(w / "tmp"),
        MEM0_TELEMETRY="False",
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        TOKENIZERS_PARALLELISM="false",
    )
    sys.path[:0] = [str(w / "meta"), str(OLD), str(OLD.parent)]


def validate(rows, result, summary):
    from agent import check, sha

    history = result.metrics["question_history"]
    check(
        summary["status"] == "completed"
        and len(rows) == len(result.instance_outcomes) == len(history) == 40,
        "incomplete",
    )
    for j, (row, h, o) in enumerate(zip(rows, history, result.instance_outcomes)):
        check(
            row["qid"] == int(o.instance_id) == int(h["question_id"])
            and row["n"] == o.instance_index + 1 == j + 1
            and row["correct"] == o.success == h["correct"]
            and row["question"] == sha(h["question"].strip())
            and len(row["queries"]) == h["num_queries"]
            and row["submitted"] == sha(h["submitted_answer"]),
            "trace mismatch",
        )
        check(
            o.reward
            == (round(1 - len(row["queries"]) / 15, 4) if row["correct"] else 0),
            "reward",
        )
        row.update(
            reward=o.reward, timeout=h["timed_out"], exceeded=h["budget_exceeded"]
        )
    return dict(
        rows=rows,
        score=result.score,
        queries=result.metrics["total_queries"],
        correct=result.metrics["correct"],
        steps=summary["total_interactions"],
    )


def one(w, out, conf, index, smoke):
    from src.runs.single import run_single
    from src.tasks.database_exploration.task import DatabaseExploration
    from agent import Pilot, p

    start = time.monotonic()
    mode = conf["memory"]
    name = conf["name"]
    folder = out / f"{name}-{index}"
    folder.mkdir()
    solver = importlib.import_module(conf["solver"])

    class Local(Pilot):
        def __init__(self, mode):
            super().__init__(mode, solver, w, folder, simulate=smoke)

    _, result, _, summary = run_single(
        task_class=DatabaseExploration,
        task_params=dict(schedule="default", run_index=index),
        system_class=Local,
        system_params=dict(mode=mode),
        run_index=index,
        run_group_id=f"ascent-{name}",
        system_name="clusterpilot_ascent",
        task_name="database_exploration",
        reset_between_instances=conf.get("reset", False),
    )
    rows = [
        json.loads(line) for line in (folder / "live.jsonl").read_text().splitlines()
    ]
    run = validate(rows, result, summary)
    run.update(
        arm=name, index=index, elapsed_ms=round(1000 * (time.monotonic() - start))
    )
    p.write(out / f"{name}-{index}.json.gz", run)
    print(
        "done",
        name,
        index,
        run["correct"],
        round(run["score"] * 40, 4),
        run["queries"],
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("tag")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    recipe = args.recipe.resolve()
    w = args.work.resolve()
    setup(w)
    import launch
    from agent import p, check
    from gateway import MODELS

    spec = p.read(recipe)
    check(args.tag.isalnum() and not (w / args.tag).exists(), "new tag")
    out = w / args.tag
    out.mkdir()
    workers = spec["workers"]
    source_names = [
        "plan.json",
        "trial.py",
        "gateway.py",
        "profiles.py",
        "agent.py",
        "client.py",
        "graph.py",
    ]
    source_names += spec["modules"]
    sources = {name: p.sha(HERE / name) for name in sorted(set(source_names))}
    params = launch.protocol(w)
    params.pop("options")
    params.update(
        smoke=args.smoke,
        plan=spec,
        plan_sha=p.sha(recipe),
        ascent=sources,
        models=MODELS,
        bridge=p.sha(w / "engine/examples/ascent.rs"),
        exe=p.sha(w / "engine/target/debug/examples/ascent"),
    )
    p.write(out / "protocol.json", params)
    jobs = [(c, i) for i in ([0] if args.smoke else range(5)) for c in spec["arms"]]
    print("start", args.tag, len(jobs), flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, w, out, c, i, args.smoke) for c, i in jobs]
        for f in as_completed(futures):
            f.result()
    p.write(out / "finish.json", dict(date=p.timestamp(), runs=len(jobs)))
    for c in spec["arms"]:
        runs = [p.read(f) for f in out.glob(c["name"] + "-*.json.gz")]
        print(
            c["name"],
            sum(r["correct"] for r in runs),
            round(statistics.mean(r["score"] for r in runs) * 40, 5),
        )


if __name__ == "__main__":
    main()
