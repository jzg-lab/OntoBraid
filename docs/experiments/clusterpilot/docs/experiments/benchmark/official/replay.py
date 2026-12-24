"""After scoring only. Verify graph paths, official SQL observations and adjudication.
Run in the private work root before discarding per-question graph contents.
"""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from audit import check, p
from transfer.public import run as base


def inspect(db, rows, review):
    check(db.execute("PRAGMA quick_check").fetchone() == ("ok",), "graph integrity")
    tasks = db.execute(
        "select count(*),count(review) from cognition_task where state=? and actor='agent'",
        ('"completed"',),
    ).fetchone()
    check(tasks == (20, 20 if review else 0), "task boundary")
    facts = [
        json.loads(b)["fact"] for (b,) in db.execute("select body from cognition_fact")
    ]
    concepts = {
        d["id"]: d["name"]
        for d in facts
        if d["type"] == "object" and d["class"] == "concept"
    }
    edges = {(d["source"], d["target"]) for d in facts if d.get("kind") == "concept_of"}
    notes = {d["object"]: json.loads(d["text"]) for d in facts if d["type"] == "wiki"}
    check(
        any(
            d.get("kind") == "requires" and (d["source"], d["target"]) == (1, 2)
            for d in facts
        ),
        "schema edge",
    )
    stats = Counter(
        tasks=20, concepts=len(concepts), cross_links=len(edges), reviews=tasks[1]
    )
    check(len(notes) == 1 + sum(r["automatic"] for r in rows), "attempt notes")
    for r in rows:
        n = r["n"]
        check(p.fingerprint(notes[2]) == r["schema"], "schema readback")
        task = f"attempt-{n}"
        trace = [
            json.loads(e)["tool"]["result"]
            for (e,) in db.execute(
                "select event from cognition_trace where task=? and actor='agent' and json_extract(event,'$.tool.name')='database-exploration'",
                (task,),
            )
        ]
        check(
            len(trace) == 1
            and trace[0]["correct"] == r["correct"]
            and trace[0]["submitted"] == r["submitted"]
            and trace[0]["observations"] == [v["result"] for v in r["queries"]],
            "trace",
        )
        for table, col in (
            ("cognition_history", "operations"),
            ("cognition_trace", "actions"),
        ):
            count = db.execute(
                f"select count(*) from {table} where task=? and actor='agent'", (task,)
            ).fetchone()[0]
            check(count == r["graph"][col], col)
            stats[col] += count
        if r["automatic"]:
            note = notes[100 + n]
            check(
                note["ok"] == r["correct"]
                and p.fingerprint(note["question"]) == r["question"],
                "attempt",
            )
            check(note.get("warning", False) == r["graph"]["marked"], "warning")
            check(
                note["query"]
                == trace[0]["query"]
                == r["queries"][-1]["sql"]
                == p.fingerprint(note["sql"]),
                "sql identity",
            )
            check(
                {concepts[target] for source, target in edges if source == 100 + n}
                == set(sorted(base.keywords(note["question"]))[:50]),
                "topic links",
            )
            stats["automatic"] += 1
        stats["recalls"] += len(r["hits"]) + len(r["warnings"])
    fixes = db.execute(
        "select count(*) from cognition_history where actor='curator'"
    ).fetchone()[0]
    check(fixes == sum(x["graph"]["marked"] for x in rows), "curator log")
    stats["marked"] += fixes
    return notes, stats


def replay(folder, arm, index, paths, env, items):
    rows = p.read(folder / f"{arm}-{index}.json.gz")["rows"]
    total = Counter()
    for stage, path in enumerate(paths):
        part = rows[20 * stage : 20 * stage + 20]
        graph = folder / f"{arm}-{index}" / str(stage + 1) / "kernel.sqlite"
        with closing(
            sqlite3.connect(graph.resolve().as_uri() + "?mode=ro", uri=True)
        ) as mem:
            notes, stats = inspect(mem, part, arm == "review")
        total.update(stats)
        with closing(base.connection(path)) as db:
            for j, r in enumerate(part):
                q = items[r["qid"]]
                check(
                    p.fingerprint(q["question"].strip()) == r["question"],
                    "question text",
                )
                terms = base.keywords(q["question"])
                ranked = sorted(
                    (
                        (
                            len(terms & base.keywords(notes[100 + v["n"]]["question"])),
                            v["n"],
                            v["correct"],
                        )
                        for v in part[:j]
                        if v["automatic"]
                    ),
                    reverse=True,
                )
                good = [n for common, n, ok in ranked if common and ok][:3]
                bad = (
                    [n for common, n, ok in ranked if common and not ok][:1]
                    if arm == "review"
                    else []
                )
                check((good, bad) == (r["hits"], r["warnings"]), "graph recall")
                if not r["automatic"]:
                    continue
                log = []
                observation = base.lookup(env, db, notes[100 + r["n"]]["sql"], log)
                final = base.scalar(observation)
                if log[0]["observation_sha"] != r["queries"][-1]["result"]:
                    total["different_observation"] += 1
                    continue
                check(
                    final is not None and p.fingerprint(final) == r["submitted"],
                    "submitted value",
                )
                check(
                    env["_evaluate_answer"](None, final, q) == r["correct"],
                    "adjudication",
                )
                total["matched"] += 1
    return dict(total)


def verify(root, folder, smoke=False):
    paths, env, questions = base.pinned(root)
    items = {q["question_id"]: q for qs in questions for q in qs}
    result = {}
    for arm in ("graph", "review"):
        for i in range(1 if smoke else 5):
            label = f"{arm}-{i}"
            result[label] = replay(folder, arm, i, paths, env, items)
            print(label, result[label], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("tag")
    parser.add_argument("--smoke", action="store_true")
    opts = parser.parse_args()
    folder = opts.root / opts.tag
    result = verify(opts.root, folder, opts.smoke)
    if not opts.smoke:
        p.write(folder / "readback.json", result)
