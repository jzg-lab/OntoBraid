"""Independent final verification using the upstream five-run orchestration, immutable local outputs."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
from graph import HERE
from trial import setup, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("tag")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    w = args.work.resolve()
    recipe = args.recipe.resolve()
    setup(w)
    from src.runs.benchmark import run_benchmark_runs
    from src.tasks.database_exploration.task import DatabaseExploration
    from independent import Independent
    from agent import p, check
    from gateway import MODELS
    import launch

    spec = p.read(recipe)
    check(args.tag.isalnum() and len(spec["arms"]) == 1, "one independent method")
    c = spec["arms"][0]
    check(not c.get("reset"), "use sequential trial.py for reset control")
    arm = c["name"]
    out = w / args.tag
    out.mkdir()
    sources = set(spec["modules"]) | {
        "replicate.py",
        "independent.py",
        "trial.py",
        "agent.py",
        "client.py",
        "profiles.py",
        "plan.json",
        "gateway.py",
        "graph.py",
    }
    params = launch.protocol(w)
    params.pop("options")
    for f in ["src/runs/benchmark.py", "src/runs/common.py", "src/trace_storage.py"]:
        params["inputs"][f] = p.sha(w / "meta" / f)
    params.update(
        entry="src.runs.benchmark.run_benchmark_runs",
        smoke=args.smoke,
        plan=spec,
        plan_sha=p.sha(recipe),
        ascent={f: p.sha(HERE / f) for f in sorted(sources)},
        models=MODELS,
        bridge=p.sha(w / "engine/examples/ascent.rs"),
        exe=p.sha(w / "engine/target/debug/examples/ascent"),
    )
    p.write(out / "protocol.json", params)
    batch, traces = run_benchmark_runs(
        task_class=DatabaseExploration,
        task_params=dict(schedule="default"),
        system_class=Independent,
        system_params=dict(configuration=c, tag=args.tag, simulation=args.smoke),
        runs=5,
        max_workers=spec["workers"],
        system_name="clusterpilot_ascent",
        task_name="database_exploration",
        run_group_id="ascent-" + arm,
    )
    check(
        len(batch.results) == len(batch.execution_summaries) == len(traces) == 5,
        "runner output",
    )
    raw = {}
    for folder in out.glob("pending-*"):
        rows = [
            json.loads(line)
            for line in (folder / "live.jsonl").read_text().splitlines()
        ]
        k = tuple(r["qid"] for r in rows)
        check(k not in raw, "each worker needs a distinct permutation")
        raw[k] = (folder, rows)
    for i, (r, summary, trace) in enumerate(
        zip(batch.results, batch.execution_summaries, traces)
    ):
        key = tuple(int(o.instance_id) for o in r.instance_outcomes)
        folder, rows = raw.pop(key)
        check(
            trace["execution"]["run_index"] == i
            and trace["status"] == "completed"
            and len(trace["interactions"]) == summary["total_interactions"],
            "upstream run index/interactions",
        )
        run = validate(rows, r, summary)
        run.update(arm=arm, index=i, elapsed_ms=sum(row["elapsed_ms"] for row in rows))
        folder.rename(out / f"{arm}-{i}")
        p.write(out / f"{arm}-{i}.json.gz", run)
        print(
            "verified",
            i,
            run["correct"],
            round(run["score"] * 40, 6),
            run["queries"],
            flush=True,
        )
    check(not raw, "unmatched worker")
    p.write(out / "finish.json", dict(date=p.timestamp(), runs=5))


if __name__ == "__main__":
    main()
