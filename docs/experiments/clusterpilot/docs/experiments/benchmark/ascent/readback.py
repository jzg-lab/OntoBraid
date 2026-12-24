"""After scoring only. Independent read-only graph traversal audit and full SQL replay."""

from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3

from trial import setup
from profiles import catalog, probe
from calibrate import enrich, plan


def topics(q, mode):
    result = set(sorted(base.keywords(q))[:49])
    if mode in ("semantic", "all"):
        result.add("local-queries")
    return result


def graph_check(db, rows, mode, items, embed):
    check(db.execute("PRAGMA quick_check").fetchone() == ("ok",), "memory integrity")
    tasks = db.execute(
        "select count(*),count(review) from cognition_task where state=? and actor='agent'",
        ('"completed"',),
    ).fetchone()
    check(tasks == (len(rows), len(rows)), "task count")
    facts = [
        json.loads(b)["fact"] for (b,) in db.execute("select body from cognition_fact")
    ]
    names = {
        f["id"]: f["name"]
        for f in facts
        if f["type"] == "object" and f["class"] == "concept"
    }
    notes = {f["object"]: json.loads(f["text"]) for f in facts if f["type"] == "wiki"}
    links = {(f["source"], f["target"]) for f in facts if f.get("kind") == "concept_of"}
    requires = {
        (f["source"], f["target"]) for f in facts if f.get("kind") == "requires"
    }
    check(
        len(notes) == 1 + sum(r["automatic"] for r in rows) and (1, 2) in requires,
        "schema and attempts",
    )
    stats = Counter(reviews=tasks[1], concepts=len(names), cross_links=len(links))
    prior = {}
    for r in rows:
        n = r["n"]
        question = items[r["qid"]]["question"].strip()
        check(
            sha(question) == r["question"] and sha(notes[2]) == r["schema"], "catalog"
        )
        task = f"attempt-{n}"
        tool = [
            json.loads(e)["tool"]["result"]
            for (e,) in db.execute(
                "select event from cognition_trace where task=? and actor='agent' and json_extract(event,'$.tool.name')='database-exploration'",
                (task,),
            )
        ]
        check(
            tool
            == [
                dict(
                    correct=r["correct"],
                    submitted=r["submitted"],
                    observations=[q["result"] for q in r["queries"]],
                    query=r["queries"][-1]["sql"] if r["automatic"] else sha(None),
                )
            ],
            "tool journal",
        )
        for table, col in [
            ("cognition_history", "operations"),
            ("cognition_trace", "actions"),
        ]:
            val = db.execute(
                f"select count(*) from {table} where task=? and actor='agent'", (task,)
            ).fetchone()[0]
            check(val == r["graph"][col], "journal size")
            stats[col] += val
        terms = topics(question, mode)
        ranked = sorted(
            [(len(terms & v), i) for i, v in prior.items() if terms & v], reverse=True
        )
        check(len(ranked) == r["candidates"], "candidate count")
        good = [notes[100 + i] for _, i in ranked if notes[100 + i]["ok"]]
        if mode == "catalog":
            good = []
        if mode == "semantic":
            good = scores(question, good, embed)
        if mode == "all":
            good = sorted(good, key=lambda x: x["n"])
        else:
            good = good[:3]
        check([d["n"] for d in good] == r["hits"], "past recall")
        stats["recalls"] += len(good)
        if not r["automatic"]:
            continue
        note = notes[100 + n]
        check(
            note["n"] == n
            and note["question"] == question
            and note["ok"] == r["correct"]
            and note["query"] == sha(note["sql"]) == r["queries"][-1]["sql"]
            and note.get("warning", False) == r["graph"]["marked"],
            "result note",
        )
        check(
            (100 + n, 1) in requires
            and {names[t] for s, t in links if s == 100 + n} == terms,
            "topic links",
        )
        prior[n] = terms
        stats["notes"] += 1
    count = db.execute(
        "select count(*) from cognition_history where actor='curator'"
    ).fetchone()[0]
    check(count == sum(r["graph"]["marked"] for r in rows), "curator count")
    stats["marked"] += count
    return stats


def audit_sql(db, r, sqls, item, env, stats):
    check(len(sqls) == len(r["queries"]), "SQL count")
    log = []
    ddl = None
    seen = set()

    def allow(op, a, b, db_name, source):
        if op == sqlite3.SQLITE_READ and a:
            seen.add(a)
        return base.allow(op, a, b, db_name, source)

    for sql, q in zip(sqls, r["queries"]):
        check(sha(sql) == q["sql"], "SQL hash")
        if q["kind"] == "ddl":
            check(sql == ".schema", "schema call")
        elif q["kind"] == "profile":
            check(sql == probe(ddl), "profile call")
        else:
            check(readonly(sql), "query restrictions")
        seen.clear()
        db.set_authorizer(allow)
        output = base.lookup(env, db, sql, log)
        stats["replayed"] += 1
        timeout = "ERROR: query exceeded 10s timeout"
        if q["result"] == sha(timeout):
            stats["original_sql_timeout"] += 1
        if output == timeout and not q["error"]:
            # Replay only; never change the trial or grant extra time to the agent.
            stats["retry_on_replay_timeout"] += 1
            output = base.lookup(env, db, sql, [])
        if (
            sha(output) != q["result"]
            and output != timeout
            and q["result"] != sha(timeout)
        ):
            stats["other_differences"] += 1
        if sha(output) != q["result"]:
            stats["changed_error" if q["error"] else "changed_result"] += 1
        else:
            stats["matched"] += 1
        if q["kind"] == "ddl":
            ddl = output
        if q["kind"] == "profile":
            schema = catalog(ddl, output)
            if r.get("calibration") not in ("measured", "unavailable"):
                check(sha(schema) == r["schema"], "observed schema")
        if len(log) == 3 and r.get("calibration") in ("measured", "unavailable"):
            check(
                sql == plan(schema)
                and sha(enrich(schema, output[:1800])) == r["schema"],
                "measured evidence",
            )
            stats["calibrated"] += 1
    if not r["automatic"]:
        check(r["submitted"] == sha("") and not r["correct"], "no submission")
        stats["empty"] += 1
        return
    check(r["queries"][-1]["kind"] == "scalar", "submission type")
    if not seen:
        stats["no_table_read"] += 1
        stats["correct_without_read"] += int(r["correct"])
    if len(seen) > 1:
        stats["multiple_tables"] += 1
    if re.search(r"\bmain_cat(?:egory)?\b", sqls[-1], re.I):
        stats["facet_mentions"] += 1
        stats["facet_wrong"] += int(not r["correct"])
    value = scalar(output)
    if (
        value is None
        or sha(value) != r["submitted"]
        or r["queries"][-1]["result"] != sha(output)
    ):
        stats["unreproduced_submission"] += 1
        stats["unreproduced_at_" + str(r["n"])] += 1
        stats["unreproduced_correct"] += int(r["correct"])
        print(
            "replay discrepancy",
            r["qid"],
            r["n"],
            sha(output),
            output.startswith("ERROR:"),
            flush=True,
        )
        return
    check(
        env["_evaluate_answer"](None, value, item) == r["correct"], "official judgment"
    )
    stats["matched_submissions"] += 1


def replay(job):
    work, folder, conf, index, paths, env, items = job
    mode = conf["memory"]
    label = conf["name"] + "-" + str(index)
    rows = p.read(folder / (label + ".json.gz"))["rows"]
    private = folder / label
    sqls = [json.loads(l) for l in (private / "sql.private").read_text().splitlines()]
    check(len(rows) == len(sqls) == 40, "input size")
    embed = MiniLM(work) if mode == "semantic" else None
    if embed:
        embed.embed = lru_cache(maxsize=40)(embed.embed)
    stats = Counter()
    for epoch in sorted(set(r["epoch"] for r in rows)):
        chunk = [r for r in rows if r["epoch"] == epoch]
        graph = private / str(epoch) / "kernel.sqlite"
        with closing(
            sqlite3.connect(graph.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            stats.update(graph_check(db, chunk, mode, items, embed))
        path = paths[int(chunk[0]["n"] > 20)]
        with closing(base.connection(path)) as db:
            # Immutable verification copies; no upstream task or scoring changes.
            db.set_authorizer(None)
            db.execute("PRAGMA mmap_size=536870912")
            db.set_authorizer(base.allow)
            for r in chunk:
                audit_sql(db, r, sqls[r["n"] - 1], items[r["qid"]], env, stats)
    print(
        label,
        stats["matched_submissions"],
        stats["matched"],
        stats["replayed"],
        flush=True,
    )
    return label, dict(stats)


def main():
    global p, check, sha, base, MiniLM, scores, scalar, readonly
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("tag")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    w = args.work.resolve()
    setup(w)
    from agent import p, check, sha, base, MiniLM, scores, scalar, readonly

    folder = w / args.tag
    check((folder / "finish.json").is_file(), "all outputs required")
    detail = p.read(folder / "protocol.json")
    paths, env, questions = base.pinned(w)
    items = {q["question_id"]: q for stage in questions for q in stage}
    jobs = [
        (w, folder, c, i, paths, env, items)
        for c in detail["plan"]["arms"]
        for i in range(1 if detail["smoke"] else 5)
    ]
    with ThreadPoolExecutor(args.workers) as pool:
        report = dict(pool.map(replay, jobs))
    output = folder / "readback.json"
    if output.exists():
        check(p.read(output) == report, "recheck mismatch")
    else:
        p.write(output, report)
    print("replay", dict(sum((Counter(v) for v in report.values()), Counter())))


if __name__ == "__main__":
    main()
