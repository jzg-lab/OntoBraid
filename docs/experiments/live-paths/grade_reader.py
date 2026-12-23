"""Join the held-out predictions to reference columns only after input checks."""

import json
import sys
from pathlib import Path

from reader import HERE, MODES, N, cohort

# isort: split
from lab import W, digest, unique

from grade import archive, sha
from grade_validation import evaluate


def grade(dest):
    assert not (W / "port").exists()
    lock = json.loads((HERE / "read-inputs.json").read_text())
    assert lock == json.loads((W / "read-inputs.json").read_text())
    assert all(
        lock[k] == sha(W / k)
        for k in (
            "reading.jobs",
            "reading-plan.jsonl",
            "pair-weights.json",
            "source-selector.json",
        )
    )
    assert json.loads((W / "reading-inputs.json").read_text()) == {
        "reading": lock["reading.jobs"]
    }
    plans = unique(W / "reading-plan.jsonl")
    preds = unique(W / "reading-pred.jsonl")
    jobs = unique(W / "reading.jobs")
    assert jobs.keys() == preds.keys() and len(jobs) == lock["unique"]
    assert all(
        h == r["request"] == digest(r["prompt"]) and r["limit"] == 32
        for h, r in jobs.items()
    )
    assert all(not r.get("error") and r["request"] == h for h, r in preds.items())
    assert set(jobs) == {
        x["request"] for plan in plans.values() for x in plan["out"].values()
    }
    ids = cohort()
    assert (
        len(plans) == N == lock["n"]
        and digest(sorted(ids.values())) == lock["selection"]
    )
    assert all(
        record["question"] == ids[int(k)] and tuple(record["out"]) == MODES
        for k, record in plans.items()
    )
    rows, summary = evaluate(MODES, plans, preds, held_out=True)
    for r in rows:
        for m, x in r["out"].items():
            x["chars"] = plans[r["key"]]["out"][m]["chars"]
    archive(dest, "reading", rows)
    with (dest / "reading.json").open("x") as f:
        json.dump(
            {**summary, "inputs": lock, "predictions": sha(W / "reading-pred.jsonl")},
            f,
            sort_keys=True,
            indent=2,
        )
        f.write("\n")


if __name__ == "__main__":
    grade(Path(sys.argv[1]))
