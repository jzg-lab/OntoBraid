"""Combine matching previous requests and new predictions before loading any labels."""

import hashlib
import json
import sys
from pathlib import Path

from validation import prompt, support

# isort: split
from lab import W, digest, unique, write
from transfer import from_shard

from grade import archive, sha
from pairs import MODES, TRAIN


def predictions():
    assert not (W / "port").exists()
    frozen = json.loads(Path(__file__).with_name("pairing-inputs.json").read_text())
    assert json.loads((W / "pair-weights.json").read_text())["order"] == frozen.pop(
        "train-order"
    )
    assert all(sha(W / key) == value for key, value in frozen.items())
    previous = unique(W / "validation-pred.jsonl")
    new = unique(W / "extra-pred.jsonl")
    assert len(previous) == 9348 and not previous.keys() & new.keys()
    jobs = unique(W / "extra.jobs")
    assert json.loads((W / "extra-inputs.json").read_text()) == {
        "extra": sha(W / "extra.jobs")
    }
    assert jobs.keys() == new.keys() and all(
        v["request"] == k == digest(v["prompt"]) for k, v in jobs.items()
    )
    combined = {**previous, **new}
    assert all(
        r["request"] == r["key"] and not r.get("error") for r in combined.values()
    )
    return combined, len(new)


def locate():
    planned = unique(W / "pair-plan.jsonl")
    combined, novel = predictions()
    found = set()
    rows = []
    for i, record in enumerate(from_shard("dev", ["question", "context"])):
        key = str(i)
        r = planned[key]
        q, doc = record["question"], record["context"]
        assert hashlib.sha256(q.encode()).hexdigest() == r["question"]
        out = {}
        for arm in MODES:
            ids = r["choices"][arm]
            assert len(ids) == 2 and ids[0] < ids[1]
            req = digest(prompt(q, doc, ids))
            found.add(req)
            assert req == r["requests"][arm]
            selected, first = support(q, doc, ids, combined[req]["prediction"])
            out[arm] = {
                "request": req,
                "selected": selected,
                "first": first,
                "titles": [doc["title"][j] for j in ids],
            }
        rows.append(
            {
                "key": key,
                "question": r["question"],
                "out": out,
                "rewired": [doc["title"][j] for j in r["choices"]["rewired"]],
            }
        )
    assert len(rows) == len(planned) == 7405
    assert len(found - unique(W / "validation-pred.jsonl").keys()) == novel
    write(W / "pair-support.jsonl", rows)


def grade(dest):
    plans = unique(W / "pair-support.jsonl")
    assert len(plans) == 7405
    model = json.loads((W / "pair-weights.json").read_text())
    assert model["training"] == TRAIN
    combined, novel = predictions()
    requests = {x["request"] for r in plans.values() for x in r["out"].values()}
    original = json.loads((dest / "validation.json").read_text())
    assert sha(W / "validation-pred.jsonl") == original["predicted"]
    assert len(requests) == 9939 and novel == 3176
    from grade_validation import evaluate

    rows, summary = evaluate(MODES, plans, combined)
    for k in ("shard", "upstream", "scorer"):
        assert summary[k] == original[k]
    for r, labels in zip(
        rows, from_shard("dev", ["supporting_facts.title"]), strict=True
    ):
        targets = set(labels["supporting_facts"]["title"])
        r["rewired"] = targets <= set(plans[r["key"]]["rewired"])
    archive(dest, "pairs", rows)
    print("wrong endpoint coverage", sum(r["rewired"] for r in rows))
    with (dest / "pairs.json").open("x") as f:
        json.dump(
            {
                **summary,
                **model,
                "unique": len(requests),
                "novel": novel,
                "predicted": sha(W / "extra-pred.jsonl"),
                "support": sha(W / "pair-support.jsonl"),
                "plans": sha(W / "pair-plan.jsonl"),
                "source": sha(W / "extra.jobs"),
                "training_shard": sha(W / "hotpot-extra.parquet"),
            },
            f,
            sort_keys=True,
            indent=2,
        )
        f.write("\n")


if __name__ == "__main__":
    if sys.argv[1] == "locate":
        locate()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("unknown mode")
