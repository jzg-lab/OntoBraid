"""Post-hoc only. Inspect the two all-miss items without disclosing any SQL or values."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from audit import check, p
from transfer.public import run as base


def diagnose(root, folder):
    paths, env, questions = base.pinned(root)
    items = {q["question_id"]: q for qs in questions for q in qs}
    rows = [row for f in folder.glob("*.json.gz") for row in p.read(f)["rows"]]
    check(len(rows) == 1000, "expected complete batch")
    misses = {r["qid"] for r in rows} - {r["qid"] for r in rows if r["correct"]}
    with closing(base.connection(paths[0])) as db:
        touched = set()

        def trace(op, a, b, dbname, source):
            if op == sqlite3.SQLITE_READ:
                touched.add(a)
            return base.allow(op, a, b, dbname, source)

        def read(sql):
            touched.clear()
            db.set_authorizer(trace)
            cur = db.execute(sql)
            answer = cur.fetchmany(2)
            check(len(answer) == len(cur.description) == 1, "scalar")
            return str(answer[0][0]).strip(), frozenset(touched)

        summary = {}
        for qid in sorted(misses):
            group = [r for r in rows if r["qid"] == qid]
            check(
                len(group) == 25 and all(r["n"] <= 20 for r in group),
                "unexpected all-miss group",
            )
            q = items[qid]
            value, reference = read(q["sql"])
            check(env["_evaluate_answer"](None, value, q), "reference failed")
            actual = [
                x["submitted"] for x in group if x["submitted"] != p.fingerprint("")
            ]
            counts = Counter()
            for f in sorted(folder.glob("*/1/kernel.sqlite")):
                with closing(
                    sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True)
                ) as mem:
                    for (body,) in mem.execute(
                        "select body from cognition_fact where tag='wiki' and owner>100"
                    ):
                        note = json.loads(json.loads(body)["fact"]["text"])
                        if note["question"] != q["question"].strip():
                            continue
                        value, tables = read(note["sql"])
                        check(
                            p.fingerprint(value) in actual
                            and not env["_evaluate_answer"](None, value, q),
                            "different result",
                        )
                        counts[f"{len(tables)}_tables"] += 1
                        if tables == reference:
                            counts["same_table_set"] += 1
            summary[str(qid)] = dict(
                attempts=len(group),
                submissions=len(actual),
                repeated=Counter(actual).most_common(1)[0][1],
                reference_correct=True,
                reference_table_count=len(reference),
                rust_scalar=dict(counts),
            )
    # EXPLAIN prepares the statement without touching data rows. The authorizer
    # tells us which tables the final step references, not what an earlier step saw.
    final = {}
    for arm in ["graph", "review"]:
        counts = Counter()
        for stage, db_path in enumerate(paths, 1):
            with closing(base.connection(db_path)) as db:
                for i in range(5):
                    key = f"{arm}-{i}"
                    prior = p.read(folder / f"{key}.json.gz")["rows"]
                    f = folder / key / str(stage) / "kernel.sqlite"
                    with closing(
                        sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True)
                    ) as mem:
                        for (body,) in mem.execute(
                            "select body from cognition_fact where tag='wiki' and owner>100"
                        ):
                            note = json.loads(json.loads(body)["fact"]["text"])
                            touched.clear()
                            db.set_authorizer(trace)
                            db.execute("EXPLAIN " + note["sql"]).close()
                            counts["total"] += 1
                            if not touched:
                                counts["no_table"] += 1
                                counts["no_table_correct"] += int(note["ok"])
                                actions = prior[note["n"] - 1]["queries"]
                                counts["no_prior_sql_beyond_discovery"] += int(
                                    not any(
                                        q["kind"] in ("inspect", "scalar")
                                        for q in actions[:-1]
                                    )
                                )
        final[arm] = dict(counts)
    summary["final_query_scope"] = final
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("tag")
    args = parser.parse_args()
    result = diagnose(args.root, args.root / args.tag)
    print(result)
    p.write(args.root / "diagnostics.json", result)
