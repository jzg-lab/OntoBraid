"""Post-scoring correspondence check. Never execute a query copied from an external trace."""

from __future__ import annotations
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import argparse
import gzip
import json
import sqlite3
from trial import setup
from graph import HERE, OLD


def local_observations(paths, task, p, include_empty=False):
    catalog = {}
    expressions = {}

    def normalize(sql):
        return " ".join(sql.lower().strip().rstrip(";").split())

    for k, path in enumerate(paths):
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            db.execute("PRAGMA query_only=ON")
            tables = [
                t[0]
                for t in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                if re.fullmatch("[a-zA-Z_0-9]+", t[0])
            ]
            for table in tables:
                for quoted in [table, f'"{table}"', f"'{table}'", f"\x60{table}\x60"]:
                    for op, query in [
                        ("structure", f"PRAGMA table_info({quoted})"),
                        ("structure", f"PRAGMA table_info ({quoted})"),
                        ("structure", f".schema {quoted}"),
                    ]:
                        expressions[normalize(query)] = (op, query)
                    for n in (1, 2, 3, 5):
                        query = f"SELECT * FROM {quoted} LIMIT {n}"
                        expressions[normalize(query)] = (f"sample{n}", query)
    for query in (
        ".tables",
        ".schema",
        "SELECT name FROM sqlite_master WHERE type='table'",
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
    ):
        expressions[normalize(query)] = ("structure", query)
    from types import SimpleNamespace, MethodType

    for k, path in enumerate(paths):
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            db.execute("PRAGMA query_only=ON")
            local = SimpleNamespace(_conn=db)
            local._format_results = MethodType(task._format_results, local)
            for key, (op, query) in expressions.items():
                raw = task._execute_sql(local, query)
                if (
                    raw.startswith("ERROR")
                    or not raw.strip()
                    or (not include_empty and raw.startswith("(no results)"))
                ):
                    continue
                catalog.setdefault(key, (op, {}))[1][k] = p.fingerprint(raw.strip())
    return normalize, catalog


def measure(trace, normalize, catalog, stage, p):
    counts = [Counter(), Counter()]
    for entry in trace["interactions"]:
        response = entry["response"]["action"]
        if not isinstance(response, dict) or response.get("action") != "QUERY":
            continue
        text = response.get("content") or ""
        op, stored = catalog.get(normalize(text), (None, None))
        if not stored:
            continue
        data = entry["observation"]["content"].partition("\n\n")[2].strip()
        if not data or data.startswith("ERROR"):
            continue
        phase = stage[int(entry["query"]["instance_id"])]
        answers = [i for i, digest in stored.items() if p.fingerprint(data) == digest]
        name = (
            "common"
            if len(answers) == 2
            else "different"
            if not answers
            else ("pre_only" if not answers[0] else "post_only")
        )
        metric = "structure" if op == "structure" else "sample"
        counts[phase][metric + "_" + name] += 1
    return [dict(x) for x in counts]


def assess(root, include_empty=False):
    from src.tasks.database_exploration.task import DatabaseExploration
    from agent import p, check, base

    paths, _, _ = base.pinned(root)
    normalize, catalog = local_observations(paths, DatabaseExploration, p, include_empty)
    stage = {
        r["qid"]: i // 20
        for i, r in enumerate(p.read(OLD / "official02/graph-0.json.gz")["rows"])
    }
    reference = p.read(HERE / "leaders.json")
    systems = {}
    for s in reference["systems"]:
        path = root / s["file"]
        check(p.sha(path) == s["sha256"], "public data changed")
        data = json.loads(gzip.decompress(path.read_bytes()))

        def probe(trace):
            return measure(trace, normalize, catalog, stage, p)

        baseline = probe(data["baseline_trace"]) if data.get("baseline_trace") else None
        runs = [probe(row["trace"]) for row in data["run_traces"]]
        totals = [dict(sum((Counter(r[i]) for r in runs), Counter())) for i in (0, 1)]
        systems[s["name"]] = dict(runs=runs, total=totals, isolated=baseline)
        print(s["name"], totals, baseline)
    record = dict(
        source=p.sha(HERE / "leaders.json"),
        rule="Within each task phase, match a small fixed set of locally generated structure/sample observations, normalized for outer whitespace. Equal to the first database only, the second only, common to both, or neither. Count observations, not questions. Filter missing and error responses. Never run external SQL.",
        systems=systems,
    )
    if include_empty:
        record["empty_results"] = "Retain the task's explicit empty result when a table does not exist in a phase, including for table_info."
    return record


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--include-empty", action="store_true")
    x = ap.parse_args()
    root = x.work.resolve()
    setup(root)
    import protocol as p

    measured = assess(root, x.include_empty)
    dest = HERE / ("concordance_with_empty.json" if x.include_empty else "concordance.json")
    if x.save:
        p.write(dest, measured)
    p.check(p.read(dest) == measured, "external observation drift")
