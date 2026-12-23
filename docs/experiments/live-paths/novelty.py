"""Measure title overlap and a frozen zero-link control without re-training."""

import hashlib
import json
import sys
from pathlib import Path

from pairs import SEED, TRAIN, features, fingerprint

# isort: split
from hotpot import norm
from lab import W, digest, unique, write
from transfer import from_shard

from grade import archive, sha

HERE = Path(__file__).resolve().parent


def inputs():
    frozen = json.loads((HERE / "pairing-inputs.json").read_text())
    for name in ("pair-plan.jsonl", "pair-weights.json"):
        assert sha(W / name) == frozen[name]
    return frozen


def training_titles(order_digest):
    excluded = {fingerprint(r["question"]) for r in from_shard("dev", ["question"])}
    titles = set()
    order = {}
    for r in from_shard("unseen", ["question", "context.title"]):
        h = fingerprint(r["question"])
        if h in excluded or h in order:
            continue
        order[h] = None
        titles.update(map(norm, r["context"]["title"]))
        if len(order) == TRAIN:
            break
    assert len(order) == TRAIN and digest(list(order)) == order_digest
    return titles


def prepare():
    frozen = inputs()
    titles = training_titles(frozen["train-order"])
    plans = unique(W / "pair-plan.jsonl")
    weights = json.loads((W / "pair-weights.json").read_text())["weights"]
    assert len(weights["connected"]) == len(weights["lexical"]) + 12
    decisions = []
    for i, t in enumerate(from_shard("dev", ["question", "context"])):
        p = plans[str(i)]
        q, doc = t["question"], t["context"]
        assert p["question"] == hashlib.sha256(q.encode()).hexdigest()
        keys, x = features(q, doc)
        idx, y = features(q, doc, SEED + i)
        assert idx == keys and (x[:, :-12] == y[:, :-12]).all()

        def select(values, coeff, index=keys):
            return list(index[int((values @ coeff).argmax())])

        assert select(x[:, :-12], weights["lexical"]) == p["choices"]["lexical"]
        assert select(x, weights["connected"]) == p["choices"]["connected"]
        assert select(y, weights["connected"]) == p["choices"]["rewired"]
        x[:, -12:] = 0
        unseen = [norm(s) not in titles for s in doc["title"]]
        decisions.append(
            {
                "key": str(i),
                "question": p["question"],
                "novel": unseen,
                "zero": select(x, weights["connected"]),
            }
        )
    assert len(decisions) == len(plans) == 7405
    output = W / "novelty-plan.jsonl"
    write(output, decisions)
    lock = {
        "order": frozen["train-order"],
        "pairs": frozen["pair-plan.jsonl"],
        "plan": sha(output),
        "title_count": len(titles),
        "titles": digest(sorted(titles)),
    }
    with (W / "novelty-inputs.json").open("x") as f:
        json.dump(lock, f, sort_keys=True, indent=2)
        f.write("\n")
    print("Locked", len(decisions), "questions", len(titles), "training titles")


def grade(dest):
    import report

    frozen = inputs()
    lock = json.loads((HERE / "novelty-inputs.json").read_text())
    assert lock["plan"] == sha(W / "novelty-plan.jsonl")
    assert (
        lock["order"] == frozen["train-order"]
        and lock["pairs"] == frozen["pair-plan.jsonl"]
    )
    assert lock == json.loads((W / "novelty-inputs.json").read_text())
    decisions = unique(W / "novelty-plan.jsonl")
    selected = unique(W / "pair-plan.jsonl")
    results = report.table(dest, "pairs")
    assert len(decisions) == len(results) == len(selected) == 7405
    out = []
    cols = ["question", "context.title", "supporting_facts.title"]
    for i, r in enumerate(from_shard("dev", cols)):
        k = str(i)
        p = decisions[k]
        tt = r["context"]["title"]
        gold = set(r["supporting_facts"]["title"])
        targets = {j for j, t in enumerate(tt) if t in gold}
        assert len(gold) == len(targets) == 2 and len(tt) == len(p["novel"])
        assert (
            hashlib.sha256(r["question"].encode()).hexdigest()
            == p["question"]
            == results[k]["question"]
        )
        for mode, ids in selected[k]["choices"].items():
            check = (
                results[k]["rewired"]
                if mode == "rewired"
                else results[k]["out"][mode]["coverage"]
            )
            assert check == (set(ids) == targets)
        out.append(
            {
                "key": k,
                "question": p["question"],
                "known": sum(not p["novel"][j] for j in targets),
                "all_new": all(p["novel"]),
                "zero": set(p["zero"]) == targets,
                "same": p["zero"] == selected[k]["choices"]["connected"],
            }
        )
    assert len(out) == 7405
    archive(dest, "novelty", out)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("use prepare or grade OUT")
