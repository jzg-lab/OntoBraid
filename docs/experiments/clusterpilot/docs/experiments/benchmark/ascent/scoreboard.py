"""Verify and seal only redacted data. No model, network, Rust or SQL needed to rescore."""

from __future__ import annotations
import argparse
from collections import Counter
from itertools import combinations
from math import isclose, sqrt
from pathlib import Path
import re
from statistics import mean, stdev, median
import shutil
from leaders import p, check, HERE, OLD, PLAN, TARGET, verify, metrics, totals

MODEL_BY_SOLVER = {"pro": 1, "pro0813": 1, "flash1017": 2, "flash0731": 3}


def seal(folder):
    return "".join(
        f"{p.sha(f)}  {f.name}\n" for f in sorted(folder.glob("*.json*")) if f.is_file()
    )


def digest(v):
    return isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)


def check_run(run, c, i, original, proof, schemas, simulation=False):
    rows = run["rows"]
    mode = c["memory"]
    check((run["arm"], run["index"], len(rows)) == (c["name"], i, 40), "identity")
    check(
        run["correct"] == sum(r["correct"] for r in rows)
        and run["steps"] - 40 == run["queries"] == sum(len(r["queries"]) for r in rows),
        "rollout accounting",
    )
    check(
        isclose(run["score"], mean(r["reward"] for r in rows), abs_tol=1e-9),
        "runner score",
    )
    reset = c.get("reset", False)
    for j, (r, expected) in enumerate(zip(rows, original)):
        stage = j // 20
        cold = reset or j % 20 == 0
        check(
            (r["n"], r["qid"], r["question"])
            == (j + 1, expected["qid"], expected["question"]),
            "official order",
        )
        check(
            r["notice"] == (j == 20)
            and r["cold"] == cold
            and r["epoch"] == (j + 1 if reset else stage + 1),
            "stage",
        )
        check(
            digest(r["schema"])
            and schemas.setdefault((c["name"], stage), r["schema"]) == r["schema"],
            "unstable schema",
        )
        queries = r["queries"]
        turns = r["turns"]
        if c["solver"] in (
            "checked",
            "economy",
            "pro",
            "field_notes",
            "lean",
            "pro0813",
            "flash1017",
            "flash0731",
            "anchored",
            "consistent",
        ):
            approved = [d["sql"] for d in r.get("checks", []) if d["reason"] == "ok"]
            sent = [
                q["sql"]
                for q in queries[
                    (3 if r.get("calibration") in ("measured", "unavailable") else 2)
                    if cold
                    else 0 :
                ]
            ]
            check(
                approved[: len(sent)] == sent
                and (len(approved) == len(sent) or r.get("stop") == "deadline"),
                "unchecked SQL",
            )
            check(
                all(
                    d["reason"]
                    in ("ok", "guard", "constant", "invalid", "duplicate", "incomplete")
                    and digest(d["sql"])
                    for d in r.get("checks", [])
                ),
                "compiler outcome",
            )
        if c["solver"] in ("anchored", "consistent"):
            check(
                digest(r["scope_hash"])
                and type(r["sample_agreement"]) == bool
                and 0 <= r["supported"] <= 6,
                "scope support",
            )
            for key in ("scope_hash", "sample_agreement", "supported"):
                check(r[key] == rows[20 * stage][key], "unstable scope")
        check(
            all(t["model"] == MODEL_BY_SOLVER.get(c["solver"], 0) for t in turns),
            "model configuration",
        )
        check(
            0 <= len(queries) <= 15
            and (not turns if simulation else 1 <= len(turns) <= 150),
            "budget",
        )
        check(
            [q["kind"] for q in queries[:2]] == ["ddl", "profile"] if cold else True,
            "discovery",
        )
        for k, q in enumerate(queries):
            check(
                set(q) == {"sql", "result", "kind", "error"}
                and digest(q["sql"])
                and digest(q["result"])
                and type(q["error"]) == bool,
                "query trace",
            )
            check(
                (cold and k < 2) or q["kind"] in ("inspect", "scalar"),
                "unexpected tool",
            )
        for t in turns:
            check(
                digest(t["request"])
                and (("error" in t) != ("response" in t))
                and t["ms"] >= 0
                and t["model"] in range(4),
                "invalid model turn",
            )
            check(
                ("error" in t and re.fullmatch(r"[a-zA-Z0-9 ]{1,45}", t["error"]))
                or digest(t.get("response")),
                "response hash",
            )
            if "total_tokens" in t:
                check(
                    t["total_tokens"] == t["completion_tokens"] + t["prompt_tokens"]
                    and t["total_tokens"] >= 0,
                    "usage",
                )
        check(
            type(r["correct"]) == bool
            and r["reward"] == (round(1 - len(queries) / 15, 4) if r["correct"] else 0),
            "points",
        )
        check(
            digest(r["submitted"])
            and r["automatic"] == (r["submitted"] != p.fingerprint("")),
            "delivery",
        )
        if r["automatic"]:
            check(
                queries[-1]["kind"] == "scalar" and not queries[-1]["error"],
                "submission grounding",
            )
        else:
            check(r.get("stop") is not None and not r["correct"], "missing submission")
        if r["timeout"] or r["exceeded"]:
            check(not r["correct"], "deadline")
        history = rows[20 * stage : j] if not reset else []
        ok = [v["n"] for v in history if v["correct"] and v["automatic"]]
        hits = r["hits"]
        check(
            set(hits) <= set(ok)
            and len(hits) == len(set(hits))
            and len(hits) <= r["candidates"] <= len(history),
            "invalid recall",
        )
        if mode == "all":
            check(hits == ok, "missing successful history")
        elif mode == "catalog":
            check(not hits, "unexpected history")
        else:
            check(len(hits) <= 3, "too many examples")
        g = r["graph"]
        check(
            g["reviewed"]
            and g["marked"] == (r["automatic"] and not r["correct"])
            and g["actions"] > 0,
            "graph review",
        )
    sub = sum(r["automatic"] for r in rows)
    check(
        proof["replayed"]
        == run["queries"]
        == proof["matched"]
        + proof.get("changed_error", 0)
        + proof.get("changed_result", 0),
        "replay count",
    )
    check(
        proof.get("notes", 0)
        == sub
        == proof.get("matched_submissions", 0) + proof.get("unreproduced_submission", 0)
        == 40 - proof.get("empty", 0),
        "submission replay",
    )
    check(
        proof["reviews"] == 40
        and proof.get("recalls", 0) == sum(len(r["hits"]) for r in rows),
        "reviews",
    )
    for k in ("operations", "actions", "marked"):
        check(proof.get(k, 0) == sum(r["graph"][k] for r in rows), "journal")
    return rows


def counts(rows):
    return [[int(r["correct"]), len(r["queries"])] for r in rows]


def summarize(runs, proof):
    values = [
        dict(index=r["index"], **metrics(counts(r["rows"])), elapsed_ms=r["elapsed_ms"])
        for r in runs
    ]
    result = totals(values)
    rows = [v for r in runs for v in r["rows"]]
    turns = [t for r in rows for t in r["turns"]]
    costs = Counter()
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        costs[key] = sum(t.get(key, 0) for t in turns)
    firsts = Counter(r["qid"] for r in rows if r["correct"])
    byqid = {str(q): firsts[q] for q in sorted({r["qid"] for r in rows})}
    result.update(
        runs=values,
        accuracy=result["correct"] / len(rows),
        sd=round(stdev(v["score"] for v in values), 6),
        beats_target=result["mean"] > PLAN["published_reward"]
        and result["trace"] > PLAN["published_rounded_trace"]
        and result["correct"] > PLAN["published_correct"],
        by_question=byqid,
        always_correct=sum(v == 5 for v in byqid.values()),
        never_correct=sum(v == 0 for v in byqid.values()),
        warm_count=sum(not r["cold"] for r in rows),
        cold_correct=sum(r["correct"] and r["cold"] for r in rows),
        sql_errors=sum(q["error"] for r in rows for q in r["queries"]),
        timeouts=sum(r["timeout"] for r in rows),
        exceeded=sum(r["exceeded"] for r in rows),
        empty=sum(not r["automatic"] for r in rows),
        stops=dict(Counter(r.get("stop") for r in rows if r.get("stop"))),
        median_ms=median(r["elapsed_ms"] for r in rows),
        sum_ms=sum(r["elapsed_ms"] for r in rows),
        p95_ms=sorted(r["elapsed_ms"] for r in rows)[189],
        model_calls=len(turns),
        by_model=dict(Counter(str(t["model"]) for t in turns)),
        by_role=dict(Counter(t["role"] for t in turns)),
        errors=dict(Counter(t["error"] for t in turns if "error" in t)),
        missing_usage=sum("total_tokens" not in t for t in turns),
        **costs,
        readback=dict(sum((Counter(v) for v in proof), Counter())),
        checks=dict(Counter(e["reason"] for r in rows for e in r.get("checks", []))),
    )
    return result


def difference(left, right):
    check(len(left) == len(right) == 200, "pair count")

    def earned(x):
        return (15 - x[1]) if x[0] else 0

    def wins(pairs):
        return dict(
            n=len(pairs),
            better=sum(bool(a[0] and not b[0]) for a, b in pairs),
            worse=sum(bool(b[0] and not a[0]) for a, b in pairs),
        )

    together = list(zip(left, right))
    common = [(a, b) for a, b in together if a[0] and b[0]]
    saved = sum(b[1] - a[1] for a, b in common)
    deltas = [
        sum(earned(a) - earned(b) for a, b in together[k : k + 40]) / 15
        for k in range(0, 200, 40)
    ]
    score = mean(deltas)
    se = stdev(deltas) / sqrt(5)
    return dict(
        **wins(together),
        common=len(common),
        before=wins([p for i, p in enumerate(together) if i % 40 < 20]),
        after=wins([p for i, p in enumerate(together) if i % 40 >= 20]),
        saved_on_common=saved,
        efficiency=round(saved / 75, 6),
        exclusive=round(score - saved / 75, 6),
        delta=round(score, 6),
        by_run=[round(x, 6) for x in deltas],
        sem=round(se, 6),
        descriptive_95=[round(score - k * se, 6) for k in (2.776445, -2.776445)],
    )


def reconciled(folder, proof):
    source = folder / "reconciliation.json"
    details = p.read(source) if source.is_file() else []
    check(
        len({(r["run"], r["n"]) for r in details}) == len(details)
        and {r["run"] for r in details} <= set(proof),
        "replay key",
    )
    for name, counts in proof.items():
        entries = [v for v in details if v["run"] == name]
        check(
            len(entries) == counts.get("unreproduced_submission", 0)
            and sum(r["correct"] for r in entries)
            == counts.get("unreproduced_correct", 0),
            "unresolved replay",
        )
        check(not counts.get("correct_without_read"), "ungrounded credited answer")
        for v in entries:
            r = p.read(folder / (name + ".json.gz"))["rows"][v["n"] - 1]
            check(
                r["automatic"]
                and r["n"] == v["n"]
                and r["submitted"] == v["submitted"]
                and r["correct"] == v["correct"]
                and all(r["queries"][-1][k] == v[k] for k in ("sql", "result")),
                "replay record",
            )
            check(
                v["diagnostic_seconds"] in (10, 90)
                and len(v["elapsed_ms"]) == (1 if v["diagnostic_seconds"] == 10 else 2),
                "diagnostic time",
            )
    return details


def evaluate(folder, strict=False, upstream=None):
    conf = p.read(folder / "protocol.json")
    finish = p.read(folder / "finish.json")
    proof = p.read(folder / "readback.json")
    followups = reconciled(folder, proof)
    recipe = conf["plan"]
    check(
        not conf["smoke"] and finish["runs"] == len(recipe["arms"]) * 5 == len(proof),
        "run count",
    )
    check(
        any(
            p.sha(f) == conf["plan_sha"] and p.read(f) == recipe
            for f in HERE.glob("r*.json")
        ),
        "recipe not found",
    )
    pinned = p.read(OLD / "official02/protocol.json")
    check(
        all(conf["inputs"].get(k) == v for k, v in pinned["inputs"].items()),
        "changed benchmark",
    )
    if strict:
        for root, files in [(HERE, conf["ascent"]), (OLD, conf["sources"])]:
            for name, expected in files.items():
                check(p.sha(root / name) == expected, "source drift " + name)
    if upstream:
        for name, expected in conf["inputs"].items():
            check(p.sha(upstream / name) == expected, "task input drift")
        for name, expected in conf["kernel"].items():
            check(p.sha(upstream.parent / "engine" / name) == expected, "kernel drift")
        check(
            p.sha(upstream.parent / "engine/examples/ascent.rs") == conf["bridge"]
            and p.sha(upstream.parent / "engine/target/debug/examples/ascent")
            == conf["exe"],
            "bridge drift",
        )
    leader = verify(p.read(TARGET))
    reference = [v for r in leader["runs"] for v in r["positions"]]
    expected = [p.read(OLD / f"official02/graph-{i}.json.gz")["rows"] for i in range(5)]
    allrows = {}
    totals_by_arm = {}
    schemas = {}
    comparisons = {}
    for c in recipe["arms"]:
        name = c["name"]
        names = [name + "-" + str(i) for i in range(5)]
        runs = [p.read(folder / (label + ".json.gz")) for label in names]
        checks = [proof[k] for k in names]
        allrows[name] = [
            r
            for i, run in enumerate(runs)
            for r in check_run(run, c, i, expected[i], checks[i], schemas)
        ]
        totals_by_arm[name] = summarize(runs, checks)
        follow = [v for v in followups if v["run"] in names]
        totals_by_arm[name]["rechecked"] = len(follow)
        totals_by_arm[name]["extended_diagnostics"] = sum(
            v["diagnostic_seconds"] > 10 for v in follow
        )
        comparisons[name + " vs leader"] = difference(counts(allrows[name]), reference)
    for a, b in combinations(allrows, 2):
        comparisons[b + " vs " + a] = difference(counts(allrows[b]), counts(allrows[a]))
    return dict(leader=leader["name"], arms=totals_by_arm, paired=comparisons)


def archive(folder, strict=False, upstream=None, save=False, publish=False):
    result = evaluate(folder, strict, upstream)
    if save:
        p.write(folder / "results.json", result)
        with (folder / "evidence.sha256").open("x") as f:
            f.write(seal(folder))
    check(
        p.read(folder / "results.json") == result
        and seal(folder) == (folder / "evidence.sha256").read_text(),
        "batch digest",
    )
    if publish:
        check(
            folder.parent != HERE and folder.name.isalnum(),
            "external private directory required",
        )
        target = HERE / folder.name
        expected = {"protocol.json", "finish.json", "results.json", "readback.json"}
        if (folder / "reconciliation.json").is_file():
            expected.add("reconciliation.json")
        expected |= {f"{arm}-{i}.json.gz" for arm in result["arms"] for i in range(5)}
        check(
            {f.name for f in folder.glob("*.json*")} == expected, "unexpected artifact"
        )
        target.mkdir()
        for name in sorted(expected | {"evidence.sha256"}):
            shutil.copyfile(folder / name, target / name)
        return archive(target, strict)
    for name, r in result["arms"].items():
        print(
            folder.name,
            name,
            round(r["mean"], 6),
            "+/-",
            round(r["sem"], 4),
            r["correct"],
            r["before"],
            r["after"],
            r["queries"],
            r["model_calls"],
            r["total_tokens"],
            r["empty"],
        )
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", type=Path, nargs="*")
    ap.add_argument("--upstream", type=Path)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--seal", action="store_true")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    dirs = a.folders or sorted(f for f in HERE.glob("round*") if f.is_dir())
    check(bool(dirs), "no trials")
    for d in dirs:
        archive(d.resolve(), a.strict, a.upstream, a.seal, a.publish)
