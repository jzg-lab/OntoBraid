"""Execute pinned CL-Bench Python runner, with immutable per-run redacted evidence."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.metadata as versions
import json, platform, time
from src.tasks.database_exploration.task import DatabaseExploration
from src.runs.single import run_single
from system import Analyst, base, PLAN, HERE, check, sha

p = base.p


def inputs(w):
    upstream = w / "meta"
    files = {}
    for name, digest in base.PLAN["files"].items():
        target = upstream / (
            name.removeprefix("meta/")
            if name.startswith("meta/")
            else "data/database_exploration/" + name
        )
        check(p.sha(target) == digest, "benchmark file changed")
        files[str(target.relative_to(upstream))] = digest
    for name in ["tokenizer.json", "model.onnx"]:
        check(p.sha(w / name) == PLAN["embedding"][name], "embedding changed")
    for name in [
        "src/runs/single.py",
        "src/runtime/runner.py",
        "src/interface.py",
        "src/usage.py",
        "src/tasks/database_exploration/schedules/default.json",
        "src/tasks/database_exploration/variants/schema_drift.json",
        "uv.lock",
    ]:
        files[name] = p.sha(upstream / name)
    return files


def protocol(w):
    sources = [
        "plan.json",
        "launch.py",
        "system.py",
        "recall.py",
        "graph.rs",
        "../transfer/public/run.py",
        "../protocol.py",
        "../../cognition/provider.py",
    ]
    engine = w / "engine"
    kernel = {
        str(f.relative_to(engine)): p.sha(f)
        for f in sorted((engine / "src/cognition").rglob("*"))
        if f.is_file()
    }
    check(
        p.sha(engine / "examples/graph.rs") == p.sha(HERE / "graph.rs"),
        "different build",
    )
    return dict(
        date=p.timestamp(),
        inputs=inputs(w),
        sources={f: p.sha(HERE / f) for f in sources},
        kernel=kernel,
        binary=p.sha(engine / "target/debug/examples/graph"),
        python=platform.python_version(),
        packages={
            name: versions.version(name)
            for name in [
                "cl-benchmark",
                "mem0ai",
                "qdrant-client",
                "onnxruntime",
                "tokenizers",
                "numpy",
                "pydantic",
            ]
        },
        options=base.OPTIONS,
        canary=base.CANARY,
    )


def simulate(payload):
    return dict(
        model=base.MODEL,
        usage=dict(total_tokens=0),
        choices=[
            dict(
                finish_reason="stop",
                message=dict(
                    content=json.dumps(
                        dict(action="scalar", content="SELECT -99999999 AS v")
                    )
                ),
            )
        ],
    )


def one(w, out, send, arm, i):
    start = time.monotonic()
    folder = out / f"{arm}-{i}"
    folder.mkdir()
    rows = []

    def save(row):
        rows.append(row)
        with (folder / "live.jsonl").open("a") as f:
            print(json.dumps(row), file=f)

    class Isolated(Analyst):
        def __init__(self, arm):
            super().__init__(arm)
            self.send, self.emit, self.folder, self.root = send, save, folder, w

    _, result, trace, summary = run_single(
        task_class=DatabaseExploration,
        task_params=dict(schedule="default", run_index=i),
        system_class=Isolated,
        system_params=dict(arm=arm),
        run_index=i,
        run_group_id="local-" + arm,
        system_name="clusterpilot_local",
        task_name=PLAN["task"],
        reset_between_instances=arm == "reset",
    )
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
        row.update(
            reward=o.reward, timeout=h["timed_out"], exceeded=h["budget_exceeded"]
        )
    run = dict(
        arm=arm,
        index=i,
        rows=rows,
        elapsed_ms=round(1000 * (time.monotonic() - start)),
        score=result.score,
        queries=result.metrics["total_queries"],
        correct=result.metrics["correct"],
        steps=summary["total_interactions"],
    )
    p.write(out / f"{arm}-{i}.json.gz", run)
    print("done", arm, i, run["correct"], round(run["score"] * 40, 4), flush=True)


def start(send, w, kind, tag, workers="10"):
    check(tag.isalnum() and kind in ("smoke", "full"), "mode")
    smoke = kind == "smoke"
    out = w / tag
    out.mkdir()
    p.write(out / "protocol.json", dict(protocol(w), workers=int(workers), smoke=smoke))
    todo = [(a, i) for i in range(1 if smoke else 5) for a in PLAN["arms"]]
    print("ready", tag, len(todo), flush=True)
    with ThreadPoolExecutor(max_workers=int(workers)) as pool:
        futures = [
            pool.submit(one, w, out, simulate if smoke else send, a, i) for a, i in todo
        ]
        for f in as_completed(futures):
            f.result()
    p.write(out / "finish.json", dict(date=p.timestamp(), runs=len(todo)))
    print("finished", tag, flush=True)
