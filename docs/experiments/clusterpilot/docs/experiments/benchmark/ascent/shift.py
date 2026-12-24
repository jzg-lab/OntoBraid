"""Held-out exercise, outside all official scores. Generate Python truth privately and test fixed solvers."""

from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import argparse
import importlib
import json
from pathlib import Path
import secrets
import time
from types import SimpleNamespace
from trial import setup
from graph import HERE
from fixtures import generate


def wide(agent):
    from guide import instructions
    from scope import describe
    from calibrate import split
    from profiles import ddl_tables

    plain, extra = split(agent.schema)
    tables, observations, _ = describe(plain)
    usage = instructions(ddl_tables("\n".join(tables.values())), observations, extra)
    return (
        plain
        + "\nField guide derived from this database (check applicability):\n"
        + usage
    )


def variant(name, selected, simulation):
    import checked
    from scope import describe
    from economy import POLICY
    from first import SYSTEM
    from calibrate import calibrate

    def dummy(agent):
        pending = calibrate(agent)
        if pending:
            return pending
        table = next(iter(describe(agent.schema)[0]))
        query = f'SELECT count(*) AS demo FROM "{table}"'
        from agent import sha

        agent.row.setdefault("checks", []).append(dict(reason="ok", sql=sha(query)))
        return dict(action="scalar", content=query)

    def without_scope(agent):
        return checked.run(
            agent,
            model=int(selected["solver"] == "pro"),
            system=SYSTEM if selected["solver"] == "checked" else POLICY,
            body=wide,
        )

    if simulation:
        return SimpleNamespace(decide=dummy)
    if name == "wide":
        return SimpleNamespace(decide=without_scope)
    return importlib.import_module(selected["solver"])


def rollout(work, out, selected, name, index, fixtures, smoke):
    from agent import Pilot, p, check, sha
    from src.tasks.database_exploration.task import DatabaseExploration

    dest = out / f"{name}-{index}"
    dest.mkdir()
    before = time.monotonic()
    pilot = Pilot(selected["memory"], variant(name, selected, smoke), work, dest)
    outcomes = []
    # Separate generated snapshots; the coordinator only announces the change.
    for stage, (db, qfile) in enumerate(fixtures):
        task = DatabaseExploration(
            db_path=str(db), questions_path=str(qfile), num_questions=20
        )
        q = task.reset()
        calls = 0
        while q is not None:
            notice = (
                stage == 1 and q.instance_index == 0 and q.metadata["queries_used"] == 0
            )
            brief = (
                "NOTICE: The database has been replaced. Check current evidence again.\n\n"
                if notice
                else ""
            ) + q.prompt
            query = replace(
                q,
                prompt=brief,
                instance_index=q.instance_index + stage * 20,
                feedback=None,
                metadata={k: q.metadata[k] for k in ("queries_used", "query_budget")},
            )
            answer = pilot.respond(query)
            result = task.step(answer)
            pilot.observe(result.observation)
            calls += 1
            q = result.next_query
        result = task.evaluate()
        check(
            len(result.instance_outcomes) == 20
            and calls == 20 + result.metrics["total_queries"],
            "generated phase length",
        )
        outcomes.extend(
            zip(result.metrics["question_history"], result.instance_outcomes)
        )
    rows = [json.loads(r) for r in (dest / "live.jsonl").read_text().splitlines()]
    check(len(rows) == len(outcomes) == 40, "generated trial")
    for r, (h, o) in zip(rows, outcomes):
        check(
            r["qid"] == h["question_id"]
            and r["question"] == sha(h["question"])
            and r["correct"] == h["correct"] == o.success
            and r["submitted"] == sha(h["submitted_answer"])
            and len(r["queries"]) == h["num_queries"],
            "generated scoring",
        )
        r.update(timeout=h["timed_out"], exceeded=h["budget_exceeded"], reward=o.reward)
    correct = sum(r["correct"] for r in rows)
    queries = sum(len(r["queries"]) for r in rows)
    p.write(
        out / f"{name}-{index}.json.gz",
        dict(
            arm=name,
            index=index,
            rows=rows,
            score=sum(r["reward"] for r in rows) / 40,
            steps=40 + queries,
            correct=correct,
            queries=queries,
            elapsed_ms=round(1000 * (time.monotonic() - before)),
        ),
    )
    print("completed", name, index, 40, flush=True)


def verify_private(w, out, conf, datasets):
    import readback
    import agent
    from src.tasks.database_exploration.task import DatabaseExploration

    for key in "p check sha base MiniLM scores scalar readonly".split():
        setattr(readback, key, getattr(agent, key))
    env = {
        k: getattr(DatabaseExploration, k)
        for k in ("_execute_sql", "_evaluate_answer", "_format_results")
    }
    proof = {}
    for index, snapshots in enumerate(datasets):
        dbs = [f[0] for f in snapshots]
        items = {
            q["question_id"]: q for f in snapshots for q in json.loads(f[1].read_text())
        }
        for name in ("wide", "selected"):
            key, stats = readback.replay(
                (w, out, dict(conf, name=name), index, dbs, env, items)
            )
            agent.check(
                stats["matched"] == stats["replayed"]
                and not stats.get("unreproduced_submission")
                and not stats.get("no_table_read"),
                "generated replay",
            )
            proof[key] = stats
    agent.p.write(out / "readback.json", proof)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("recipe", type=Path)
    ap.add_argument("tag")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument(
        "--repeat", type=Path, help="existing transfer protocol to reuse seeds"
    )
    args = ap.parse_args()
    w = args.work.resolve()
    recipe = args.recipe.resolve()
    previous = args.repeat.resolve() if args.repeat else None
    setup(w)
    from agent import p, check, sha
    from gateway import MODELS
    import launch

    spec = p.read(HERE / "transfer.json")
    selected = p.read(recipe)["arms"][0]
    check(
        args.tag.isalnum() and selected["solver"] in ("checked", "pro", "economy"),
        "selected solver",
    )
    out = w / args.tag
    out.mkdir()
    seeds = (
        [871]
        if args.smoke
        else p.read(previous)["seeds"]
        if previous
        else [secrets.randbits(32) for _ in range(spec["seeds"])]
    )
    check(len(set(seeds)) == len(seeds), "distinct seeds")
    info = launch.protocol(w)
    info.pop("options")
    # The controller uses the package's SQLite task API on new files, never its original questions or rows.
    info["inputs"] = {
        k: v for k, v in info["inputs"].items() if not k.startswith("data/")
    }
    sources = set(p.read(recipe)["modules"]) | {
        "trial.py",
        "agent.py",
        "graph.py",
        "profiles.py",
        "gateway.py",
        "client.py",
        "shift.py",
        "fixtures.py",
        "transfer.json",
        "economy.py",
        "readback.py",
    }
    info.update(
        smoke=args.smoke,
        plan=spec,
        seeds=seeds,
        models=MODELS,
        selected=selected,
        recipe=p.sha(recipe),
        ascent={k: p.sha(HERE / k) for k in sorted(sources)},
        bridge=p.sha(w / "engine/examples/ascent.rs"),
        exe=p.sha(w / "engine/target/debug/examples/ascent"),
    )
    datasets = []
    fingerprints = []
    for index, seed in enumerate(seeds):
        private = out / f"generated-{index}"
        private.mkdir()
        pair = []
        for stage in range(2):
            db, qfile, tasks, rows, env = generate(seed, stage, private)
            pair.append((db, qfile))
            fingerprints.append(
                dict(
                    trial=index,
                    stage=stage,
                    rows=sha(rows),
                    cases=sha(tasks),
                    assignment=sha(env),
                )
            )
        datasets.append(pair)
    info["fixtures"] = fingerprints
    p.write(out / "protocol.json", info)
    jobs = [
        (w, out, selected, name, index, pair, args.smoke)
        for index, pair in enumerate(datasets)
        for name in ("wide", "selected")
    ]
    with ThreadPoolExecutor(spec["workers"]) as pool:
        list(pool.map(lambda job: rollout(*job), jobs))
    verify_private(w, out, selected, datasets)
    p.write(out / "finish.json", dict(date=p.timestamp(), runs=len(jobs)))


if __name__ == "__main__":
    main()
