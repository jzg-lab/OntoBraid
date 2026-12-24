"""New paired transfer study. No edits to either solver or the original shift study."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import argparse
import json
import secrets
import sqlite3
import tempfile
import shutil

from fixtures import generate
from graph import HERE
from trial import setup
from shift import rollout

SPEC = HERE / "countertest.json"


def make(seed, stage, dest):
    path, file, cases, rows, assignment = generate(seed, stage, dest)
    # Only add a lower level, leaving all data needed by the requested counts unchanged.
    if stage:
        labels = list(assignment)
        if seed % 2:
            labels = labels[:2]
        with closing(sqlite3.connect(path)) as db:
            for i, key in enumerate(labels):
                family = assignment[key]["family"]
                tier = assignment[key]["root_level"]
                other = labels[(i + 1) % len(labels)]
                table = "paths_" + family
                db.execute(
                    f"""INSERT INTO {table}(rowid,ref_id,cat_lvl,cat_nm)
                    SELECT -rowid,ref_id,?,? FROM {table} WHERE cat_lvl=? AND rowid>0""",
                    (tier + 2, other, tier),
                )
                assert (
                    db.execute(
                        f"SELECT cat_nm FROM {table} ORDER BY rowid LIMIT 1"
                    ).fetchone()[0]
                    == other
                )
            db.commit()
            rows = list(db.iterdump())
    return (path, file), cases, rows, assignment


def sample(dest, seeds, p):
    generated = []
    proofs = []
    for i, seed in enumerate(seeds):
        tmp = dest / f"generated-{i}"
        tmp.mkdir()
        stages = []
        for n in range(2):
            pair, cases, rows, mapping = make(seed, n, tmp)
            stages.append((pair, cases, mapping))
            proofs.append(
                dict(
                    index=i,
                    stage=n,
                    rows=p.fingerprint(rows),
                    cases=p.fingerprint(cases),
                    assignment=p.fingerprint(mapping),
                )
            )
        generated.append(stages)
    return generated, proofs


def inspect(work, out, conf, datasets):
    from src.tasks.database_exploration.task import DatabaseExploration
    import agent, readback, calibrate, anchored
    from scope import describe, infer, names
    from brief import BRIEF

    for k in "p check sha base MiniLM scores scalar readonly".split():
        setattr(readback, k, getattr(agent, k))
    env = {
        k: getattr(DatabaseExploration, k)
        for k in ("_execute_sql", "_evaluate_answer", "_format_results")
    }
    proof = {}
    for index, dataset in enumerate(datasets):
        dbs = [stage[0][0] for stage in dataset]
        items = {q["question_id"]: q for stage in dataset for q in stage[1]}
        for spec in conf["arms"]:
            name = spec["name"]
            module = anchored if name == "anchored" else calibrate
            readback.plan, readback.enrich = module.plan, module.enrich
            key, stats = readback.replay((work, out, spec, index, dbs, env, items))
            agent.check(
                stats["matched"] == stats["replayed"]
                and not stats.get("unreproduced_submission")
                and not stats.get("no_table_read"),
                "verification",
            )
            stats["mappings"] = []
            rows = agent.p.read(out / (key + ".json.gz"))["rows"]
            for stage, (_, _, truth) in enumerate(dataset):
                path = out / key / str(stage + 1) / "kernel.sqlite"
                with closing(
                    sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
                ) as conn:
                    facts = [
                        json.loads(r[0])["fact"]
                        for r in conn.execute("select body from cognition_fact")
                    ]
                schema = json.loads(
                    next(
                        f["text"]
                        for f in facts
                        if f["type"] == "wiki" and f["object"] == 2
                    )
                )
                raw, extra = calibrate.split(schema)
                tables, obs, _ = describe(raw)
                labels = names(BRIEF)
                mapping = (
                    infer(tables, obs, labels)
                    if name == "notes"
                    else anchored.match(raw, extra, labels)
                )
                if name == "anchored":
                    agent.check(
                        all(
                            row["scope_hash"] == agent.sha(mapping)
                            for row in rows[20 * stage : 20 * (stage + 1)]
                        ),
                        "live scope",
                    )
                good = sum(
                    bool(mapping.get(k.lower()))
                    and all(t.endswith("_" + v["family"]) for t in mapping[k.lower()])
                    for k, v in truth.items()
                )
                stats["mappings"].append(
                    dict(supported=len(mapping), correct=good, scope=agent.sha(mapping))
                )
            proof[key] = stats
    agent.p.write(out / "readback.json", proof)


def start(opts):
    root = opts.work.resolve()
    setup(root)
    import launch
    from agent import p, check
    from gateway import MODELS

    cfg = p.read(SPEC)
    check(opts.tag.isalnum(), "new label")
    out = root / opts.tag
    out.mkdir()
    info = launch.protocol(root)
    info.pop("options")
    info["inputs"] = {
        k: v for k, v in info["inputs"].items() if not k.startswith("data/")
    }
    sources = {
        "countertest.py",
        "countertest.json",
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
    for label, k in [("notes", "baseline"), ("anchored", "updated")]:
        key = cfg[k]
        recipe = p.read(HERE / key)
        arms.append(dict(recipe["arms"][0], name=label))
        sources.update([key, *recipe["modules"]])
    seeds = [663] if opts.smoke else [secrets.randbits(32) for _ in range(cfg["seeds"])]
    check(len(set(seeds)) == len(seeds), "seeds")
    generated, proofs = sample(out, seeds, p)
    info.update(
        smoke=opts.smoke,
        arms=arms,
        seeds=seeds,
        models=MODELS,
        plan=cfg,
        fixtures=proofs,
        ascent={f: p.sha(HERE / f) for f in sorted(sources)},
        bridge=p.sha(root / "engine/examples/ascent.rs"),
        exe=p.sha(root / "engine/target/debug/examples/ascent"),
    )
    p.write(out / "protocol.json", info)
    if opts.smoke:
        import checked
        from scope import describe

        def fake(agent, *args, **kwargs):
            t = next(iter(describe(agent.schema)[0]))
            return dict(action="scalar", content=f"SELECT count(*) AS answer FROM {t}")

        checked.call = fake
    jobs = [
        (root, out, arm, arm["name"], index, [t[0] for t in stages], False)
        for index, stages in enumerate(generated)
        for arm in arms
    ]
    with ThreadPoolExecutor(cfg["workers"]) as pool:
        list(pool.map(lambda job: rollout(*job), jobs))
    inspect(root, out, info, generated)
    p.write(out / "finish.json", dict(runs=len(jobs), date=p.timestamp()))


def audit(out, smoke=False, publish=False):
    from scoreboard import p, check, check_run, seal

    info = p.read(out / "protocol.json")
    cfg = p.read(SPEC)
    check(info["smoke"] == smoke and info["plan"] == cfg, "test spec")
    for file, h in info["ascent"].items():
        check(p.sha(HERE / file) == h, "changed " + file)
    seeds = info["seeds"]
    check(
        len(set(seeds)) == len(seeds) == (1 if smoke else cfg["seeds"]), "trial count"
    )
    check(p.read(out / "finish.json")["runs"] == 2 * len(seeds), "complete")
    with tempfile.TemporaryDirectory() as tmp:
        generated, proofs = sample(Path(tmp), seeds, p)
    check(proofs == info["fixtures"], "regeneration")
    logs = p.read(out / "readback.json")
    arms = {}
    allrows = {}
    for c in info["arms"]:
        name = c["name"]
        rows = []
        measures = [Counter(), Counter()]
        for i, stages in enumerate(generated):
            key = f"{name}-{i}"
            proof = logs[key]
            run = p.read(out / (key + ".json.gz"))
            check(
                proof["matched"] == run["queries"]
                and not proof.get("unreproduced_submission")
                and not proof.get("no_table_read"),
                "private readback",
            )
            ref = [
                dict(qid=v["question_id"], question=p.fingerprint(v["question"]))
                for stage in stages
                for v in stage[1]
            ]
            rows += check_run(run, c, i, ref, proof, {}, simulation=smoke)
            for stage, m in enumerate(proof["mappings"]):
                check(0 <= m["correct"] <= m["supported"] <= 3, "scope count")
                if name == "anchored":
                    check(
                        all(
                            r["scope_hash"] == m["scope"]
                            for r in run["rows"][stage * 20 : stage * 20 + 20]
                        ),
                        "scope record",
                    )
                measures[stage].update(
                    labels=3,
                    identified=m["correct"],
                    wrong=m["supported"] - m["correct"],
                    unresolved=3 - m["supported"],
                )
        allrows[name] = rows

        def measure(rs):
            return dict(
                n=len(rs),
                correct=sum(r["correct"] for r in rs),
                queries=sum(len(r["queries"]) for r in rs),
                empty=sum(not r["automatic"] for r in rs),
            )

        turns = [t for r in rows for t in r["turns"]]
        arms[name] = dict(
            **measure(rows),
            scope=[dict(m) for m in measures],
            model_calls=len(turns),
            total_tokens=sum(t.get("total_tokens", 0) for t in turns),
            missing_usage=sum("total_tokens" not in t for t in turns),
            errors=dict(Counter(t["error"] for t in turns if "error" in t)),
            parts=[
                measure([r for r in rows if (r["n"] > 20) == stage]) for stage in (0, 1)
            ],
            runs=[measure(rows[i : i + 40]) for i in range(0, len(rows), 40)],
        )
    paired = []
    for stage in (0, 1):
        matches = [
            (x["correct"], y["correct"])
            for x, y in zip(allrows["anchored"], allrows["notes"])
            if (x["n"] > 20) == stage
        ]
        paired.append(
            dict(
                positions=len(matches),
                improved=matches.count((True, False)),
                regressed=matches.count((False, True)),
            )
        )
    result = dict(arms=arms, paired=paired)
    if smoke:
        print("simulated mappings", *[a["scope"] for a in arms.values()])
        return
    if publish:
        p.write(out / "results.json", result)
        with (out / "evidence.sha256").open("x") as f:
            f.write(seal(out))
        expected = {"protocol.json", "readback.json", "results.json", "finish.json"} | {
            f"{k}-{i}.json.gz" for i in range(len(seeds)) for k in arms
        }
        check(expected == {f.name for f in out.glob("*.json*")}, "unknown files")
        dst = HERE / "counter"
        dst.mkdir()
        for k in expected | {"evidence.sha256"}:
            shutil.copyfile(out / k, dst / k)
        return audit(dst)
    check(
        p.read(out / "results.json") == result
        and (out / "evidence.sha256").read_text() == seal(out),
        "countertest evidence",
    )
    for k, v in arms.items():
        print(k, v["correct"], v["parts"], v["scope"])
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path)
    ap.add_argument("--tag", default="counter")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--archive", type=Path, default=HERE / "counter")
    ap.add_argument("--publish", action="store_true")
    opt = ap.parse_args()
    if opt.work:
        start(opt)
        if opt.smoke:
            audit(opt.work.resolve() / opt.tag, True)
    else:
        audit(opt.archive, opt.smoke, opt.publish)
