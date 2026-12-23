"""Fresh combined runs in a second directory. Never load an earlier answer during routing."""

import gzip
import json
import sys
from pathlib import Path

from prepare import prepare

# isort: split
from inputs import prepare as project_inputs
from lab import W, digest, unique, write

from concepts import prepare as concepts
from grade import archive
from residual import route


def plan():
    project_inputs(W)
    prepare()
    concepts()
    route()
    decisions = unique(W / "residual-plan.jsonl")
    jobs = unique(W / "priority.jobs")
    terminals = unique(W / "terminal-local.jsonl")
    for mode in ["closed", "loose"]:
        infer = []
        ready = []
        for key, d in decisions.items():
            if d[mode]:
                assert terminals[key]["value"]
                ready.append({"key": key, "prediction": terminals[key]["value"]})
            else:
                infer.append(jobs[key])
        assert len(ready) + len(infer) == 800
        write(W / (mode + ".jobs"), infer)
        write(W / (mode + "-ready.jsonl"), ready)
        print(mode, len(ready), len(infer))


def verify(dest):
    assert not (W / "port").exists()
    record = unique(W / "recheck-pred.jsonl")
    requests = {a: unique(W / (a + ".jobs")) for a in ("closed", "loose")}
    assert {digest(v["prompt"]) for x in requests.values() for v in x.values()} == set(
        record
    )
    assert all(r["request"] == r["key"] and not r.get("error") for r in record.values())
    ready = {a: unique(W / (a + "-ready.jsonl")) for a in requests}
    from audit import audited, score

    truth = audited()
    rows = []
    for key, t in truth.items():
        out = {}
        for arm, prompts in requests.items():
            assert (key in prompts) != (key in ready[arm])
            if key in prompts:
                req = prompts[key]["request"]
                result = record[req]
                prediction = result["prediction"]
                tokens = result["usage"]["total_tokens"]
            else:
                req = None
                prediction = ready[arm][key]["prediction"]
                tokens = 0
            out[arm] = dict(
                request=req,
                response=digest(prediction),
                tokens=tokens,
                **score(prediction, t),
            )
        rows.append({"key": key, "out": out})
    assert len(rows) == 800
    # Compare against round one only after independent prediction and scoring.
    with gzip.open(dest / "questions.jsonl.gz") as stream:
        old = {x["key"]: x for x in map(json.loads, stream)}
    decisions = unique(W / "residual-plan.jsonl")
    for arm in requests:
        diffs = []
        for row in rows:
            key = row["key"]
            baseline = old[key]["out"][
                "terminal" if decisions[key][arm] else "priority"
            ]
            if any(row["out"][arm][k] != baseline[k] for k in row["out"][arm]):
                diffs.append(key)
        print(
            arm, "score", sum(r["out"][arm]["hit"] for r in rows), "changed", len(diffs)
        )
    archive(dest, "recheck", rows)


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        plan()
    elif sys.argv[1] == "grade":
        verify(Path(sys.argv[2]))
    else:
        raise ValueError("unknown mode")
