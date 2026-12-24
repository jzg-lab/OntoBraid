"""A separate, prospective transfer study. Reuse the generator, never the earlier files or seeds."""

from __future__ import annotations
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
import argparse
import tempfile
import shutil
from graph import HERE
from trial import setup
from shift import rollout
from countertest import sample
from scope_replay import mapping, categories
import readback

PLAN = HERE / "retest.json"


def verify_private(work, out, datasets, arms):
    from src.tasks.database_exploration.task import DatabaseExploration
    import agent, anchored
    from agent import check, p

    for key in "p check sha base MiniLM scores scalar readonly".split():
        setattr(readback, key, getattr(agent, key))
    readback.plan, readback.enrich = anchored.plan, anchored.enrich
    env = {
        k: getattr(DatabaseExploration, k)
        for k in ("_execute_sql", "_evaluate_answer", "_format_results")
    }
    proof = {}
    for i, dataset in enumerate(datasets):
        dbs = [stage[0][0] for stage in dataset]
        truth = {q["question_id"]: q for stage in dataset for q in stage[1]}
        for arm in arms:
            key, stats = readback.replay((work, out, arm, i, dbs, env, truth))
            check(
                stats["matched"] == stats["replayed"]
                and not stats.get("unreproduced_submission")
                and not stats.get("no_table_read"),
                "readback",
            )
            rows = p.read(out / (key + ".json.gz"))["rows"]
            stats["scopes"] = [
                mapping(out / key, rows, step + 1, source[2])
                for step, source in enumerate(dataset)
            ]
            proof[key] = stats
    p.write(out / "readback.json", proof)
    p.write(
        out / "attributes.json", categories(out, datasets, [a["name"] for a in arms])
    )


def previous(work):
    """Use only the closed previous study, exclusively for post-score error attribution."""
    setup(work)
    from agent import p, check
    from scoreboard import seal

    folder = work / "counter"
    check(
        seal(folder) == (HERE / "counter/evidence.sha256").read_text(), "previous batch"
    )
    with tempfile.TemporaryDirectory() as tmp:
        sets, proofs = sample(Path(tmp), p.read(folder / "protocol.json")["seeds"], p)
        check(proofs == p.read(folder / "protocol.json")["fixtures"], "generator drift")
        report = categories(folder, sets, ["notes", "anchored"])
    dest = HERE / "previous_attributes.json"
    if not dest.exists():
        p.write(dest, report)
    check(report == p.read(dest), "previous attribution")
    print(
        "previous",
        sum(
            (
                Counter({k: v for k, v in entry.items() if k not in ("stage", "index")})
                for entry in report["anchored"]
                if entry["stage"]
            ),
            Counter(),
        ),
    )


def run(work, tag, smoke):
    setup(work)
    from agent import p, check
    from gateway import MODELS
    import launch

    check(tag.isalnum(), "new tag")
    out = work / tag
    out.mkdir()
    spec = p.read(PLAN)
    cfg = launch.protocol(work)
    cfg.pop("options")
    cfg["inputs"] = {
        k: v for k, v in cfg["inputs"].items() if not k.startswith("data/")
    }
    sources = {
        "retest.py",
        "retest.json",
        "countertest.py",
        "fixtures.py",
        "trial.py",
        "agent.py",
        "graph.py",
        "profiles.py",
        "gateway.py",
        "client.py",
        "shift.py",
        "readback.py",
        "economy.py",
    }
    arms = []
    for key in ("base", "method"):
        filename = spec[key]
        recipe = p.read(HERE / filename)
        arms.extend(recipe["arms"])
        sources.update([filename, *recipe["modules"]])
    earlier = {
        seed
        for name in ("shifted", "counter")
        for seed in p.read(HERE / name / "protocol.json")["seeds"]
    }
    seeds = [344] if smoke else [secrets.randbits(32) for _ in range(spec["seeds"])]
    check(
        len(seeds) == len(set(seeds)) and not earlier.intersection(seeds), "fresh seeds"
    )
    generated, proofs = sample(out, seeds, p)
    cfg.update(
        smoke=smoke,
        plan=spec,
        arms=arms,
        seeds=seeds,
        fixtures=proofs,
        models=MODELS,
        ascent={k: p.sha(HERE / k) for k in sorted(sources)},
        bridge=p.sha(work / "engine/examples/ascent.rs"),
        exe=p.sha(work / "engine/target/debug/examples/ascent"),
    )
    p.write(out / "protocol.json", cfg)
    if smoke:
        import checked
        from scope import describe

        def fake(agent, *args, **kwargs):
            table = next(iter(describe(agent.schema)[0]))
            return dict(
                action="scalar", content=f"SELECT count(*) AS answer FROM {table}"
            )

        checked.call = fake
    jobs = [
        (work, out, c, c["name"], index, [stage[0] for stage in pair], False)
        for index, pair in enumerate(generated)
        for c in arms
    ]
    with ThreadPoolExecutor(spec["workers"]) as pool:
        list(pool.map(lambda job: rollout(*job), jobs))
    verify_private(work, out, generated, arms)
    p.write(out / "finish.json", dict(runs=len(jobs), date=p.timestamp()))
    if smoke:
        audit(out, smoke=True)


def audit(folder, smoke=False, publish=False):
    from scoreboard import p, check, check_run, seal

    protocol = p.read(folder / "protocol.json")
    check(
        protocol["smoke"] == smoke and protocol["plan"] == p.read(PLAN), "configuration"
    )
    for filename, digest in protocol["ascent"].items():
        check(p.sha(HERE / filename) == digest, "frozen module " + filename)
    seeds = protocol["seeds"]
    check(
        len(seeds) == len(set(seeds)) == (1 if smoke else protocol["plan"]["seeds"]),
        "seeds",
    )
    check(
        not set(seeds).intersection(
            {
                s
                for d in ("counter", "shifted")
                for s in p.read(HERE / d / "protocol.json")["seeds"]
            }
        ),
        "old sample",
    )
    check(p.read(folder / "finish.json")["runs"] == 2 * len(seeds), "complete")
    with tempfile.TemporaryDirectory() as tmp:
        generated, meta = sample(Path(tmp), seeds, p)
    check(meta == protocol["fixtures"], "data drift")
    attrs = p.read(folder / "attributes.json")
    logs = p.read(folder / "readback.json")
    results = {}
    joined = {}
    for c in protocol["arms"]:
        name = c["name"]
        seen = []
        parts = [Counter(), Counter()]
        trials = []
        for i, dataset in enumerate(generated):
            key = f"{name}-{i}"
            proof = logs[key]
            ref = [
                dict(qid=q["question_id"], question=p.fingerprint(q["question"]))
                for s in dataset
                for q in s[1]
            ]
            run = p.read(folder / (key + ".json.gz"))
            check(
                proof["matched"] == run["queries"]
                and not proof.get("unreproduced_submission")
                and not proof.get("no_table_read"),
                "full replay",
            )
            rows = check_run(run, c, i, ref, proof, {}, simulation=smoke)
            seen.extend(rows)
            trial = []
            for stage in [0, 1]:
                metrics = attrs[name][i * 2 + stage]
                sample_rows = rows[stage * 20 : stage * 20 + 20]
                check(
                    (metrics["index"], metrics["stage"], metrics["total"])
                    == (i, stage, 20),
                    "location",
                )
                explicit = {
                    q["question_id"]
                    for q in dataset[stage][1]
                    if q["difficulty"] == "scope"
                }
                check(
                    metrics["correct"] == sum(r["correct"] for r in sample_rows)
                    and metrics["empty"] == sum(not r["automatic"] for r in sample_rows)
                    and metrics["explicit"] == len(explicit)
                    and metrics["explicit_correct"]
                    == sum(r["correct"] for r in sample_rows if r["qid"] in explicit)
                    and 0
                    <= metrics.get("wrong_unrequested", 0)
                    <= metrics.get("unrequested", 0)
                    <= 20 - len(explicit),
                    "attribute audit",
                )
                sc = proof["scopes"][stage]
                check(
                    sc["supported"] == sample_rows[0]["supported"]
                    and sc["agreement"] == sample_rows[0]["sample_agreement"]
                    and sc["identified"] <= sc["supported"] <= sc["expected"],
                    "labels",
                )
                parts[stage].update(
                    {k: v for k, v in metrics.items() if k not in ("index", "stage")}
                )
                parts[stage].update(
                    queries=sum(len(r["queries"]) for r in sample_rows),
                    identified=sc["identified"],
                    labels=sc["expected"],
                )
                trial.append(metrics["correct"])
            trials.append(trial)
        joined[name] = seen
        turns = [t for r in seen for t in r["turns"]]
        results[name] = dict(
            parts=[dict(s) for s in parts],
            runs=trials,
            model_calls=len(turns),
            total_tokens=sum(t.get("total_tokens", 0) for t in turns),
            missing_usage=sum("total_tokens" not in t for t in turns),
            errors=dict(Counter(t["error"] for t in turns if "error" in t)),
            **{
                k: sum(s[k] for s in parts)
                for k in ("total", "correct", "empty", "queries")
            },
        )
    matches = list(zip(joined["consistent"], joined["anchored"]))
    pairs = []
    for phase in (0, 1):
        selected = [(x, y) for x, y in matches if (x["n"] > 20) == phase]
        check(
            all(
                x["schema"] == y["schema"] and x["scope_hash"] == y["scope_hash"]
                for x, y in selected
            ),
            "unequal scope evidence",
        )
        pairs.append(
            dict(
                n=len(selected),
                improved=sum(x["correct"] and not y["correct"] for x, y in selected),
                regressed=sum(y["correct"] and not x["correct"] for x, y in selected),
            )
        )
    doc = dict(arms=results, paired=pairs)
    if smoke:
        print("smoke verified")
        return
    if publish:
        p.write(folder / "results.json", doc)
        with (folder / "evidence.sha256").open("x") as f:
            f.write(seal(folder))
        expected = {
            "protocol.json",
            "readback.json",
            "attributes.json",
            "finish.json",
            "results.json",
        } | {f"{arm}-{i}.json.gz" for arm in results for i in range(len(seeds))}
        check(expected == {f.name for f in folder.glob("*.json*")}, "unexpected files")
        dst = HERE / "retest"
        dst.mkdir()
        for f in expected | {"evidence.sha256"}:
            shutil.copyfile(folder / f, dst / f)
        return audit(dst)
    check(
        p.read(folder / "results.json") == doc
        and (folder / "evidence.sha256").read_text() == seal(folder),
        "changed retest",
    )
    for name, v in results.items():
        print(name, v["correct"], v["parts"])
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path)
    ap.add_argument("--tag", default="retest")
    ap.add_argument("--check-earlier", type=Path)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--archive", type=Path, default=HERE / "retest")
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    if args.check_earlier:
        previous(args.check_earlier.resolve())
    elif args.work:
        run(args.work.resolve(), args.tag, args.smoke)
    else:
        audit(args.archive.resolve(), args.smoke, args.publish)
