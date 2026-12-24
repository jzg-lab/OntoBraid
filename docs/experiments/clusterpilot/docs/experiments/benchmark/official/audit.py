"""Recompute the sealed five-arm study without a network call or any model key."""

from collections import Counter
import argparse
from math import sqrt, isclose
from pathlib import Path
from statistics import mean, median, stdev
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import protocol as p  # noqa: E402

check = p.check

PLAN = p.read(HERE / "plan.json")
ARMS = PLAN["arms"]
PREVIOUS = HERE.parent / "transfer/public/public-01"


def seal(folder):
    return "".join(f"{p.sha(f)}  {f.name}\n" for f in sorted(folder.glob("*.json*")))


def check_run(r, arm, i, schemas):
    rows = r["rows"]
    check((arm, i, len(rows)) == (r["arm"], r["index"], 40), "rollout identity")
    check(len({x["qid"] for x in rows}) == 40, "duplicate questions")
    check(
        r["queries"] == sum(len(x["queries"]) for x in rows) == r["steps"] - 40,
        "tool accounting",
    )
    check(r["correct"] == sum(x["correct"] for x in rows), "correct count")
    check(
        isclose(r["score"], mean(x["reward"] for x in rows), abs_tol=1e-10),
        "runner score",
    )
    for n, x in enumerate(rows, 1):
        previous = p.read(PREVIOUS / f"fresh-{i}-{n:02}.json.gz")
        phase = int(n > 20)
        check(x["n"] == n and x["qid"] == previous["qid"], "item order")
        check(x["notice"] == (n == 21), "notification")
        cold = arm == "reset" or n in (1, 21)
        check(
            x["cold"] == cold and x["epoch"] == (n if arm == "reset" else phase + 1),
            "stage reset",
        )
        check(
            schemas.setdefault(phase, x["schema"]) == x["schema"],
            "schema changed inside stage",
        )
        qs = x["queries"]
        check(0 <= len(qs) <= 15 and 1 <= len(x["turns"]) <= 16, "query budget")
        check(
            [q["kind"] for q in qs if q["kind"] in ("ddl", "probe")]
            == (["ddl", "probe"] if cold else []),
            "discovery",
        )
        if cold:
            for a, b in zip(qs[:2], previous["queries"][:2]):
                check(
                    a["sql"] == b["sql_sha"]
                    and a["result"] == b["observation_sha"]
                    and not a["error"],
                    "metadata",
                )
        if x["submitted"] == p.fingerprint("") or x["timeout"] or x["exceeded"]:
            check(not x["correct"], "empty answer credited")
        check(
            x["reward"] == (round(1 - len(qs) / 15, 4) if x["correct"] else 0), "reward"
        )
        history = rows[phase * 20 : n - 1]
        ok = [v["n"] for v in history if v["automatic"] and v["correct"]]
        bad = [v["n"] for v in history if v["automatic"] and not v["correct"]]
        if arm == "history":
            check(x["hits"] == ok, "incomplete history")
        else:
            check(len(x["hits"]) <= 3 and set(x["hits"]) <= set(ok), "invalid success")
        check(
            len(x["warnings"]) <= 1 and set(x["warnings"]) <= set(bad),
            "invalid warning",
        )
        check(not x["warnings"] or arm == "review", "unexpected warning")
        check(not cold or not (x["hits"] or x["warnings"]), "leaked memory")
        if arm in ("graph", "review"):
            g = x["graph"]
            check(g["actions"] >= 1 and g["reviewed"] == (arm == "review"), "review")
            check(
                g["marked"]
                == (arm == "review" and x["automatic"] and not x["correct"]),
                "warning source",
            )
            check(
                x["candidates"] >= len(x["hits"]) + len(x["warnings"]),
                "missing concept",
            )
    return rows


def summary(rows):
    turns = [t for x in rows for t in x["turns"]]
    correct = [x for x in rows if x["correct"]]
    graph = [x["graph"] for x in rows if "graph" in x]
    qs = [q for x in rows for q in x["queries"]]
    all_hits = [x for x in rows if x["hits"]]
    warned = [x for x in rows if x["warnings"]]
    return dict(
        count=len(rows),
        correct=len(correct),
        queries=len(qs),
        mean_reward=round(sum(x["reward"] for x in rows) / 5, 5),
        queries_correct=sum(len(x["queries"]) for x in correct),
        api_calls=len(turns),
        tokens=sum(t.get("tokens") or 0 for t in turns),
        unmetered=sum(t.get("tokens") is None for t in turns),
        errors=dict(Counter(t["error"] for t in turns if t.get("error"))),
        errors_total=sum("error" in t for t in turns),
        timeout=sum(x["timeout"] for x in rows),
        sql_errors=sum(q["error"] for q in qs),
        exhausted=sum(len(x["queries"]) == 15 for x in rows),
        stops=dict(Counter(x["stopped"] for x in rows if "stopped" in x)),
        answered=sum(x["submitted"] != p.fingerprint("") for x in rows),
        automatic=sum(x["automatic"] for x in rows),
        automatic_correct=sum(x["automatic"] for x in correct),
        cold=sum(x["cold"] for x in rows),
        hit_tasks=len(all_hits),
        hit_correct=sum(x["correct"] for x in all_hits),
        examples=sum(len(x["hits"]) for x in rows),
        warnings=len(warned),
        warning_correct=sum(x["correct"] for x in warned),
        graph={
            k: sum(g[k] for g in graph)
            for k in ("operations", "actions", "reviewed", "marked")
        }
        if graph
        else None,
        median_ms=median(x["elapsed_ms"] for x in rows),
        api_ms=sum(t["ms"] for t in turns),
    )


def paired(a, b):
    pairs = list(zip(a, b))
    check(
        all(
            (x["n"], x["qid"], x["question"]) == (y["n"], y["qid"], y["question"])
            for x, y in pairs
        ),
        "different questions",
    )

    def count(items):
        return dict(
            n=len(items),
            better=sum(x["correct"] and not y["correct"] for x, y in items),
            worse=sum(not x["correct"] and y["correct"] for x, y in items),
        )

    clean = [
        (x, y)
        for x, y in pairs
        if not any("error" in t for t in x["turns"] + y["turns"])
    ]
    same_prompt = [
        (x, y) for x, y in pairs if x["turns"][0]["request"] == y["turns"][0]["request"]
    ]
    deltas = [
        round(sum(x["reward"] - y["reward"] for x, y in pairs[i : i + 40]), 4)
        for i in range(0, 200, 40)
    ]
    common = [(x, y) for x, y in pairs if x["correct"] and y["correct"]]
    only_a = sum(x["reward"] for x, y in pairs if x["correct"] and not y["correct"])
    only_b = sum(y["reward"] for x, y in pairs if y["correct"] and not x["correct"])
    efficiency = sum(x["reward"] - y["reward"] for x, y in common)
    check(
        isclose(sum(deltas), only_a - only_b + efficiency, abs_tol=1e-8),
        "decomposition",
    )
    return dict(
        **count(pairs),
        both_correct=len(common),
        saved_queries_on_common=sum(
            len(y["queries"]) - len(x["queries"]) for x, y in common
        ),
        net_reward_exclusive=round((only_a - only_b) / 5, 5),
        net_reward_common=round(efficiency / 5, 5),
        before=count([(x, y) for x, y in pairs if x["n"] <= 20]),
        after=count([(x, y) for x, y in pairs if x["n"] > 20]),
        without_model_errors=count(clean),
        same_initial_prompt=count(same_prompt),
        deltas=deltas,
        gain=round(mean(deltas), 5),
        sem=round(stdev(deltas) / sqrt(5), 6),
    )


def compute(folder, upstream=None, strict=False):
    cfg = p.read(folder / "protocol.json")
    check(
        not cfg["smoke"] and p.read(folder / "finish.json")["runs"] == 25,
        "incomplete batch",
    )
    check(cfg["options"]["model"] == PLAN["model"], "model")
    if strict:
        for f, d in cfg["sources"].items():
            check(p.sha(HERE / f) == d, "adapter changed " + f)
        for f, d in cfg["kernel"].items():
            check(p.sha(HERE.parents[3] / "node-rs" / f) == d, "kernel changed " + f)
    if upstream:
        for f, d in cfg["inputs"].items():
            check(p.sha(upstream / f) == d, "input changed " + f)
        questions = {
            q["question_id"]: q
            for name in ["questions", "questions_post_drift"]
            for q in p.read(upstream / "data/database_exploration" / f"{name}.json")
        }
    rows = {}
    report = {}
    schemas = {}
    proof = p.read(folder / "readback.json")
    for arm in ARMS:
        runs = [p.read(folder / f"{arm}-{i}.json.gz") for i in range(5)]
        sets = [check_run(run, arm, i, schemas) for i, run in enumerate(runs)]
        if arm in ("graph", "review"):
            for i, batch in enumerate(sets):
                entry = proof[f"{arm}-{i}"]
                for key in ["operations", "actions", "marked"]:
                    check(
                        entry[key] == sum(x["graph"][key] for x in batch),
                        "journal totals",
                    )
                check(
                    entry["tasks"] == 40
                    and entry["reviews"] == (40 if arm == "review" else 0),
                    "review totals",
                )
                check(
                    entry["recalls"]
                    == sum(len(x["hits"]) + len(x["warnings"]) for x in batch),
                    "recall totals",
                )
                check(
                    sum(x["automatic"] for x in batch)
                    == entry.get("automatic", 0)
                    == entry.get("matched", 0) + entry.get("different_observation", 0),
                    "replay coverage",
                )
        all_rows = rows[arm] = sum(sets, [])
        if upstream:
            check(
                all(
                    p.fingerprint(questions[x["qid"]]["question"].strip())
                    == x["question"]
                    for x in all_rows
                ),
                "question",
            )
        scores = [round(40 * r["score"], 4) for r in runs]
        report[arm] = dict(
            rewards=scores,
            mean=round(mean(scores), 5),
            sd=round(stdev(scores), 6),
            sem=round(stdev(scores) / sqrt(5), 6),
            correct_by_run=[r["correct"] for r in runs],
            seconds_by_run=[round(r["elapsed_ms"] / 1000, 1) for r in runs],
            before=summary([x for x in all_rows if x["n"] <= 20]),
            after=summary([x for x in all_rows if x["n"] > 20]),
            total=summary(all_rows),
        )
        check(
            report[arm]["mean"] == report[arm]["total"]["mean_reward"],
            "score conversion",
        )
    check(schemas[0] != schemas[1], "migration missing")
    for pos in range(0, 200, 20):
        check(
            len({rows[a][pos]["turns"][0]["request"] for a in ARMS}) == 1,
            "different cold-start prompts",
        )
    pairs = {
        a + " vs " + b: paired(rows[a], rows[b])
        for a in ARMS
        for b in ARMS[: ARMS.index(a)]
    }
    by_id = {
        str(q): {a: sum(x["correct"] for x in rows[a] if x["qid"] == q) for a in ARMS}
        for q in sorted({x["qid"] for x in rows["reset"]})
    }
    check(len(by_id) == 40, "item count")
    return dict(arms=report, paired=pairs, correct_by_id=by_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, nargs="?", default=HERE / "official02")
    parser.add_argument("--upstream", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--seal", action="store_true")
    opts = parser.parse_args()
    folder = opts.folder
    if opts.seal:
        check(not (folder / "evidence.sha256").exists(), "sealed")
        p.write(folder / "results.json", compute(folder, opts.upstream, True))
        with (folder / "evidence.sha256").open("x") as out:
            out.write(seal(folder))
    check(seal(folder) == (folder / "evidence.sha256").read_text(), "evidence hashes")
    report = compute(folder, opts.upstream, opts.strict)
    check(report == p.read(folder / "results.json"), "results differ")
    for arm, d in report["arms"].items():
        print(
            f"{arm:8s} {d['mean']:.3f} ± {d['sem']:.3f}",
            d["total"]["correct"],
            d["total"]["queries"],
            d["total"]["errors"],
        )
