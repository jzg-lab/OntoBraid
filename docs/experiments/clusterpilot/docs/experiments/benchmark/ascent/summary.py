"""Rebuild the cross-batch comparisons from released evidence, never from a lucky run."""

from collections import Counter
from pathlib import Path
import argparse
import contextlib
import io
from statistics import mean
from countertest import audit as counter
from retest import audit as retest
from shift_report import run as transfer
from scoreboard import (
    HERE,
    OLD,
    TARGET,
    check,
    p,
    archive,
    verify,
    counts,
    difference,
    metrics,
    totals,
    seal,
)
from choose import select
from challenge import gate

FIELDS = "mean trace sem correct before after queries successful_queries warm_one warm_one_correct".split()
MORE = "model_calls missing_usage total_tokens empty median_ms p95_ms errors always_correct never_correct".split()
REPLAY = "reviews cross_links operations actions recalls marked replayed matched original_sql_timeout changed_result changed_error retry_on_replay_timeout other_differences no_table_read correct_without_read matched_submissions unreproduced_submission".split()


def initial_requests(left, right):
    pairs = list(zip(left, right))
    fresh = [(a, b) for a, b in pairs if a["n"] in (1, 21)]

    def group(data):
        same = [
            (a, b)
            for a, b in data
            if a["turns"][0]["request"] == b["turns"][0]["request"]
        ]
        completed = [
            (a, b)
            for a, b in same
            if "response" in a["turns"][0] and "response" in b["turns"][0]
        ]
        return dict(
            positions=len(data),
            same_first_request=len(same),
            both_initially_valid=len(completed),
            different_first_valid_response=sum(
                a["turns"][0]["response"] != b["turns"][0]["response"]
                for a, b in completed
            ),
            different_outcome_given_same_request=sum(
                a["correct"] != b["correct"] for a, b in same
            ),
        )

    return dict(starts=group(fresh), all=group(pairs))


def replicate_checks(arms, records, a, b):
    # Trial and replication differ in name and worker arrangement, not solution code.
    first, second = records[a], records[b]
    for k in ("models", "kernel", "bridge", "exe", "sources", "packages"):
        check(first[k] == second[k], "changed configuration " + k)
    for name, digest in first["ascent"].items():
        check(second["ascent"].get(name) == digest, "different frozen module " + name)
    check(
        second["entry"] == "src.runs.benchmark.run_benchmark_runs",
        "wrong replication runner",
    )
    x = next(item for item in first["plan"]["arms"] if item["name"] == a)
    check(second["plan"]["arms"] == [dict(x, name=b)], "different run settings")
    for k in (a, b):
        r = arms[k]
        check(
            not r["readback"].get("no_table_read")
            and not r["readback"].get("other_differences"),
            "promoted method missing provenance",
        )
        check(
            r["readback"]["matched_submissions"] + r["rechecked"] == 200 - r["empty"],
            "incomplete replay",
        )


def compute(root=HERE, partial=False):
    public = p.read(TARGET)
    leader = verify(public)
    folders = sorted(
        f
        for f in root.glob("round*")
        if f.is_dir() and (f / "evidence.sha256").is_file()
    )
    arms, points, records, rows = {}, {}, {}, {}
    total = Counter()
    reviewed = Counter()
    overview = {}
    dates = []
    for folder in folders:
        with contextlib.redirect_stdout(io.StringIO()):
            doc = archive(folder)
        cfg = p.read(folder / "protocol.json")
        dates.extend((cfg["date"], p.read(folder / "finish.json")["date"]))
        for name, r in doc["arms"].items():
            check(name not in arms, "duplicate configuration")
            records[name] = cfg
            arms[name] = r
            seq = [
                x
                for i in range(5)
                for x in p.read(folder / f"{name}-{i}.json.gz")["rows"]
            ]
            rows[name] = seq
            points[name] = counts(seq)
            overview[name] = dict(
                batch=folder.name,
                **{key: r[key] for key in FIELDS + MORE},
                model_errors=sum(r["errors"].values()),
                recalls=r["readback"].get("recalls", 0),
                sql_timeouts=r["readback"].get("original_sql_timeout", 0),
                checked_submissions=r["readback"].get("matched_submissions", 0)
                + r["rechecked"],
                at_least_one_call_error=sum(
                    any("error" in t for t in row["turns"]) for row in seq
                ),
                header_covered=sum(
                    row["n"] in (1, 21) and row["correct"] for row in seq
                ),
                recovered_after_sql_error=sum(
                    row["correct"] and any(q["error"] for q in row["queries"])
                    for row in seq
                ),
                beat_each_ordinal=all(
                    x["score"] > y["score"] for x, y in zip(r["runs"], leader["runs"])
                ),
                scores=[x["score"] for x in r["runs"]],
            )
            total.update(
                {
                    k: r[k]
                    for k in (
                        "model_calls",
                        "queries",
                        "total_tokens",
                        "prompt_tokens",
                        "completion_tokens",
                        "missing_usage",
                        "empty",
                        "rechecked",
                        "extended_diagnostics",
                        "correct",
                        "sum_ms",
                    )
                }
            )
            total.update(
                positions=len(seq),
                runs=5,
                groups=1,
                model_errors=sum(r["errors"].values()),
            )
            reviewed.update({k: r["readback"].get(k, 0) for k in REPLAY})
    check(
        total["positions"] == reviewed["reviews"]
        and total["queries"] == reviewed["replayed"],
        "cross-run count",
    )
    check(
        reviewed["matched_submissions"] + total["rechecked"] + total["empty"]
        == total["positions"],
        "submitted count",
    )
    check(
        not reviewed["correct_without_read"] and not reviewed["other_differences"],
        "unresolved SQL",
    )
    points["leader"] = [v for r in leader["runs"] for v in r["positions"]]
    previous = OLD / "official02"
    check(
        (previous / "evidence.sha256").read_text() == seal(previous),
        "previous evidence",
    )
    prior = {}
    for name in ("graph", "review", "reset", "history", "mem0"):
        trials = [
            counts(p.read(previous / f"{name}-{i}.json.gz")["rows"]) for i in range(5)
        ]
        key = "old_" + name
        points[key] = sum(trials, [])
        prior[key] = totals([metrics(t) for t in trials])
    primary = p.read(HERE / "selection.json")["winner"]
    studies = [("scoped", "scopecheck"), (primary, "confirmed")]
    for label in ("challenge", "alternate"):
        fp = HERE / (label + ".json")
        if fp.exists() and p.read(fp)["winner"]:
            studies.append((p.read(fp)["winner"], label))
    if not partial:
        check(primary == select(root)["arm"]["name"], "primary changed")
        gate(root, 6)
        gate(root, 7)
        for a, b in studies:
            replicate_checks(arms, records, a, b)
    pairs = [(a, "leader") for a in arms] + [
        ("semantic", "lexical"),
        ("brief", "catalog"),
        ("scope", "brief"),
        ("scoped", "scope"),
        ("guide", "scope"),
        ("measured", "guide"),
        ("reference", "measured"),
        ("checked", "reference"),
        ("fast", "checked"),
        ("pro", "fast"),
        ("facts", "cold"),
        ("history", "cold"),
        ("history", "facts"),
        ("checked", "facts"),
        ("history", "checked"),
        ("notes", "checked"),
        ("lean", "notes"),
        ("lean", "plain"),
        ("notes", "evidence"),
        ("evidence", "rediscover"),
        ("examples", "evidence"),
        ("examples", "notes"),
        ("challenge", "examples"),
        ("challenge", "evidence"),
        ("challenge", "rediscover"),
        ("notes", "rediscover"),
        ("confirmed", "cold"),
        ("confirmed", "facts"),
        ("confirmed", "old_graph"),
        ("challenge", "old_graph"),
        ("challenge", "confirmed"),
        ("anchored", "notes"),
        ("anchored", "challenge"),
        ("consistent", "anchored"),
        ("consistent", "challenge"),
        ("consistent", "rediscover"),
    ]
    pairs.extend((b, a) for a, b in studies)
    pairs.extend((a, "notes") for a in ("pro0813", "flash1017", "flash0731"))
    comparisons = {}
    for a, b in pairs:
        if partial and (a not in points or b not in points):
            continue
        value = difference(points[a], points[b])
        if a in rows and b in rows:
            value["request_pairs"] = initial_requests(rows[a], rows[b])
        comparisons[f"{a} vs {b}"] = value
    pooled = {}
    for a, b in studies:
        if b not in arms:
            continue
        set_a = arms[a]["by_question"]
        set_b = arms[b]["by_question"]
        pooled[b] = dict(
            source=a,
            correct=arms[a]["correct"] + arms[b]["correct"],
            total=400,
            mean_descriptive=round(mean([arms[a]["mean"], arms[b]["mean"]]), 6),
            stable_questions=sum(set_a[k] == set_b[k] == 5 for k in set_a),
            weakest={k: set_a[k] + set_b[k] for k in set_a if set_a[k] + set_b[k] <= 5},
        )
    output = dict(
        start=min(dates),
        finish=max(dates),
        official_task_totals=dict(total),
        replay=dict(reviewed),
        leader={k: leader[k] for k in FIELDS},
        previous=prior,
        arms=overview,
        replications=pooled,
        paired=comparisons,
    )
    if not partial:
        with contextlib.redirect_stdout(io.StringIO()):
            cross = transfer(root / "shifted")
            pressure = counter(root / "counter")
            additional = retest(root / "retest")
        output["retest"] = {
            k: sum(r[k] for r in additional["arms"].values())
            for k in (
                "total",
                "correct",
                "model_calls",
                "queries",
                "total_tokens",
                "missing_usage",
                "empty",
            )
        }
        output["retest"]["model_errors"] = sum(
            sum(r["errors"].values()) for r in additional["arms"].values()
        )
        output["countertest"] = {
            k: sum(r[k] for r in pressure["arms"].values())
            for k in (
                "n",
                "correct",
                "model_calls",
                "queries",
                "total_tokens",
                "missing_usage",
                "empty",
            )
        }
        output["countertest"]["model_errors"] = sum(
            sum(r["errors"].values()) for r in pressure["arms"].values()
        )
        output["scope_checks"] = {
            name: dict(
                all_labels_verified=sum(r["supported"] == 3 for r in rows[name]),
                same_as_sample=sum(r["sample_agreement"] for r in rows[name]),
                measured=sum(r.get("calibration") == "measured" for r in rows[name]),
            )
            for name in ("anchored", "consistent")
        }
        output["generated"] = {
            k: sum(r[k] for r in cross["arms"].values())
            for k in (
                "count",
                "correct",
                "model_calls",
                "queries",
                "total_tokens",
                "missing_usage",
                "empty",
            )
        }
        output["generated"]["model_errors"] = sum(
            sum(r["errors"].values()) for r in cross["arms"].values()
        )
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--preview", type=Path)
    opts = ap.parse_args()
    data = compute(partial=opts.preview is not None)
    path = opts.preview or HERE / "summary.json"
    if opts.save or opts.preview:
        p.write(path, data)
    check(data == p.read(path), "cross-batch report changed")
    print(data["official_task_totals"])
    print(data["replications"])
