"""Measure blocked steps and actual review deltas without the questions or labels in Rust."""

import gzip
import json
import sys
from collections import Counter
from pathlib import Path

from prepare import query

# isort: split
from facts import Anchors, current, parse_log
from lab import digest, source

from grade import archive


def run(dest, batches):
    modes = (
        ["batch4", "batch8", "batch16", "batch32", "batch100"]
        if batches
        else ["retain", "local", "source"]
    )
    trial = "batches" if batches else "upkeep"
    with gzip.open(dest / "walks.jsonl.gz") as f:
        ref = {r["key"]: r for r in map(json.loads, f)}
    assert len(ref) == 800
    out = []
    totals = Counter()
    for i, block in enumerate(source()):
        raw = parse_log(block["context"])
        find = Anchors(raw)
        roots = [find.find(q) for q in block["questions"]]
        plans = query(raw, roots, "--" + trial)
        assert [x["mode"] for x in plans] == modes
        for plan in plans:
            assert plan["superseded"] == len(raw) - len(current(raw))
            assert plan["original"] == len(raw) + len(
                {s for f in raw for s in (f.subject, f.value)}
            )
            assert len(plan["rows"]) == 200
            assert plan["changed"] == plan["initial"] + sum(
                r["edits"] for r in plan["rows"]
            )
            mode = plan["mode"]
            totals[mode, "initial"] += plan["initial"]
            for row in plan["rows"]:
                k = f"{i}.{row['n']}"
                row["key"] = k
                actual = row.pop("paths")
                row["digest"] = digest(actual)
                assert (
                    ref[k]["live"] == row["digest"] and len(actual) == ref[k]["paths"]
                )
                # Traversal may visit the same link in different phases. The
                # returned path IDs and the review sample are deduplicated.
                prior = ref[k]["modes"]["strict"]
                assert row["blocked"] + prior["confirmed"] == row["scans"]
                assert (
                    prior["confirmed"] >= len(actual)
                    and row["calls"] == prior["calls"] == 1
                )
                assert 0 <= row["sample"] <= min(8, row["blocked"])
                assert bool(row["blocked"]) == bool(row["sample"])
                if row["partial"]:
                    assert row["blocked"] > 8 and row["sample"] == 8
                if mode == "retain":
                    assert row["scans"] == prior["scans"]
                if mode == "source":
                    assert not row["blocked"]
                for name in ("scans", "blocked", "sample", "partial", "edits"):
                    totals[mode, row["pass"], name] += row[name]
                totals[mode, row["pass"], "batches"] += bool(row["edits"])
            out.append({"workspace": i, **plan})
        print(
            i,
            "withdrawn",
            plans[0]["superseded"],
            plans[1]["mode"],
            plans[1]["changed"],
            flush=True,
        )
    for m in modes:
        print(m, "initial", totals[m, "initial"])
        for n in (0, 1):
            print(
                n,
                {
                    k: v
                    for (a, b, *c), v in totals.items()
                    if a == m and b == n
                    for k in c
                },
            )
    archive(dest, trial, out)


if __name__ == "__main__":
    assert sys.argv[2:] in ([], ["--batches"])
    run(Path(sys.argv[1]), bool(sys.argv[2:]))
