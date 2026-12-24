"""Post-scoring diagnostics for transient replay timeouts. Never changes the original trace or credits an answer."""

from pathlib import Path
from contextlib import closing
import argparse
import time
import json
from trial import setup


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("tag")
    parser.add_argument(
        "locations",
        nargs="*",
        help="optional original replay log locations as arm-run:position",
    )
    args = parser.parse_args()
    w = args.work.resolve()
    setup(w)
    from agent import p, check, sha, base, scalar, readonly

    folder = w / args.tag
    proof = p.read(folder / "readback.json")
    paths, env, groups = base.pinned(w)
    items = {q["question_id"]: q for group in groups for q in group}
    audit = []
    for label, totals in proof.items():
        indexes = [
            int(k.split("_")[-1]) for k in totals if k.startswith("unreproduced_at_")
        ]
        if not indexes:
            indexes = [
                int(x.split(":")[1]) for x in args.locations if x.split(":")[0] == label
            ]
        check(
            len(set(indexes))
            == len(indexes)
            == totals.get("unreproduced_submission", 0),
            "supply all logged locations",
        )
        for i in indexes:
            row = p.read(folder / (label + ".json.gz"))["rows"][i - 1]
            check(row["automatic"] and row["n"] == i, "delivery index")
            sql = json.loads(
                (folder / label / "sql.private").read_text().splitlines()[i - 1]
            )[-1]
            check(sha(sql) == row["queries"][-1]["sql"] and readonly(sql), "same SQL")
            durations = []
            for deadline in (10, 90):
                with closing(base.connection(paths[int(i > 20)])) as db:
                    # Only the length of the post-score diagnostic can vary.
                    env["SQL_QUERY_TIMEOUT_SECONDS"] = deadline
                    start = time.monotonic()
                    result = base.lookup(env, db, sql, [])
                    durations.append(round((time.monotonic() - start) * 1000))
                if sha(result) == row["queries"][-1]["result"]:
                    break
            answer = scalar(result)
            check(
                sha(result) == row["queries"][-1]["result"]
                and sha(answer) == row["submitted"],
                "unresolved observation",
            )
            check(
                env["_evaluate_answer"](None, answer, items[row["qid"]])
                == row["correct"],
                "different judgment",
            )
            audit.append(
                dict(
                    run=label,
                    n=i,
                    sql=sha(sql),
                    result=sha(result),
                    submitted=sha(answer),
                    correct=row["correct"],
                    diagnostic_seconds=deadline,
                    elapsed_ms=durations,
                )
            )
            print(label, i, deadline, durations, flush=True)
    if audit:
        p.write(folder / "reconciliation.json", audit)
    print("verified follow-ups", len(audit))


if __name__ == "__main__":
    main()
