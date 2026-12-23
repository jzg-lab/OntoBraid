"""Pick evidence without seeing the answer. Only the final score pass joins predictions."""

import hashlib
import json
import math
import random
import sys
from pathlib import Path

from validation import support

# isort: split
import numpy as np
from hotpot import norm
from lab import W, digest, unique, write
from shared import words
from transfer import from_shard

from grade import archive, sha
from pairs import SEED, TRAIN, fingerprint


def sentences(q, doc, ids):
    tokens = sorted(set(words(q)))
    phrase = norm(q)
    a, b = ids
    names = [norm(t) for t in doc["title"]]
    candidates = []
    for i in ids:
        remaining = 1200
        for pos, s in enumerate(doc["sentences"][i]):
            if not remaining:
                break
            s = s[:remaining]
            remaining -= len(s)
            if s.strip():
                candidates.append((i, pos, norm(s), set(words(s))))
    weights = {
        w: math.log((len(candidates) + 1) / (sum(w in c[3] for c in candidates) + 0.5))
        for w in tokens
    }
    scale = max(1e-8, sum(weights.values()))
    for i, pos, line, terms in candidates:
        j = b if i == a else a
        title = set(words(names[i]))
        others = set(words(names[j]))
        mentions = float(names[j] in line and len(names[j].strip()) >= 3)
        linked = float(any(k == j and names[i] in text for k, _, text, _ in candidates))
        connects = sum(w in terms for w in others) / max(1, len(others))
        weight = sum(v for w, v in weights.items() if w in terms) / scale
        extra = sum(v for w, v in weights.items() if w in terms - title) / scale
        initial = float(pos == 0)
        yield (
            [doc["title"][i], pos],
            [
                1.0,
                initial,
                1 / (1 + pos),
                min(len(line) / 200, 2.0),
                weight,
                extra,
                sum(w in terms for w in tokens) / max(len(tokens), 1),
                mentions,
                linked,
                connects,
                float(names[i] in phrase),
                float(names[j] in phrase),
                initial * mentions,
                initial * linked,
                initial * extra,
                extra * mentions,
                float(names[i] in line),
                float(bool(title & terms)),
                float(bool(terms & others)),
            ],
        )


def fit():
    dev = {fingerprint(r["question"]) for r in from_shard("dev", ["question"])}
    order = []
    seen = set()
    X = []
    labels = []
    for r in from_shard("unseen", ["question", "context", "supporting_facts"]):
        q, doc = r["question"], r["context"]
        h = fingerprint(q)
        if h in dev or h in seen:
            continue
        seen.add(h)
        order.append(h)
        sp = r["supporting_facts"]
        gold = set(zip(sp["title"], sp["sent_id"], strict=True))
        ids = [i for i, t in enumerate(doc["title"]) if t in sp["title"]]
        for key, features in sentences(q, doc, ids):
            X.append(features)
            labels.append(tuple(key) in gold)
        if len(order) == TRAIN:
            break
    assert digest(order) == json.loads((W / "pair-weights.json").read_text())["order"]
    x, y = np.asarray(X), np.asarray(labels, dtype=float)
    w = np.zeros(x.shape[1])
    m = np.zeros_like(w)
    v = np.zeros_like(w)
    rng = random.Random(SEED)
    order_ids = list(range(len(x)))
    step = 0
    for _ in range(12):
        rng.shuffle(order_ids)
        for start in range(0, len(x), 256):
            ids = order_ids[start : start + 256]
            batch = x[ids]
            step += 1
            p = 1 / (1 + np.exp(-(batch @ w)))
            g = batch.T @ (p - y[ids]) / len(ids) + 0.0005 * w
            m = 0.9 * m + 0.1 * g
            v = 0.999 * v + 0.001 * g * g
            w -= (
                0.02 * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1.0e-8)
            )
    assert np.isfinite(w).all()
    model = {
        "training": len(order),
        "order": digest(order),
        "candidates": len(x),
        "positives": sum(labels),
        "weights": np.round(w, 9).tolist(),
    }
    return model


def prepare():
    model = fit()
    w = model["weights"]
    plans = unique(W / "pair-plan.jsonl")
    output = []
    for i, r in enumerate(from_shard("dev", ["question", "context"])):
        key = str(i)
        q, doc = r["question"], r["context"]
        ids = plans[key]["choices"]["connected"]
        assert hashlib.sha256(q.encode()).hexdigest() == plans[key]["question"]
        prior, first = support(q, doc, ids, "")
        scores = {}
        for (title, pos), x in sentences(q, doc, ids):
            scores.setdefault(title, []).append(
                (sum(a * b for a, b in zip(x, w, strict=True)), -pos)
            )
        one = []
        more = []
        for title, items in scores.items():
            items.sort(reverse=True)
            one.append([title, -items[0][1]])
            more.extend(
                [title, -pos]
                for n, (p, pos) in enumerate(items[:3])
                if n == 0 or p >= 0
            )
        assert len(one) == len(prior) == len(first)
        output.append(
            {
                "key": key,
                "question": plans[key]["question"],
                "first": first,
                "prior": prior,
                "one": one,
                "more": more,
            }
        )
    assert len(output) == 7405
    write(W / "support-first.jsonl", output)
    with (W / "source-selector.json").open("x") as f:
        json.dump(model, f, indent=2, sort_keys=True)
        f.write("\n")
    print(
        len(output),
        model["candidates"],
        model["positives"],
        sum(len(r["more"]) for r in output),
    )


def grade(dest):
    from grade_pairs import predictions
    from grade_validation import evaluate

    choices = unique(W / "support-first.jsonl")
    paired = unique(W / "pair-support.jsonl")
    base = json.loads((dest / "pairs.json").read_text())
    assert (
        sha(W / "pair-support.jsonl") == base["support"]
        and sha(W / "extra-pred.jsonl") == base["predicted"]
    )
    assert (
        sha(W / "validation-pred.jsonl")
        == json.loads((dest / "validation.json").read_text())["predicted"]
    )
    frozen = json.loads(Path(__file__).with_name("support-inputs.json").read_text())
    assert all(sha(W / name) == value for name, value in frozen.items())
    assert choices.keys() == paired.keys()
    methods = ("prior", "one", "more")
    plans = {}
    for key, r in choices.items():
        source = paired[key]["out"]["connected"]
        assert (
            r["question"] == paired[key]["question"] and r["first"] == source["first"]
        )
        plans[key] = {
            "question": r["question"],
            "out": {kind: {**source, "selected": r[kind]} for kind in methods},
        }
    answers, _ = predictions()
    rows, summary = evaluate(methods, plans, answers)
    for row in rows:
        for name, result in row["out"].items():
            row["out"][name] = {
                k: result[k]
                for k in (
                    "request",
                    "response",
                    "support",
                    "sp_em",
                    "sp_f1",
                    "joint_em",
                    "joint_f1",
                )
            }
            row["out"][name]["count"] = len(choices[row["key"]][name])
    assert all(
        summary["metrics"][m]["first"] == base["metrics"]["connected"]["first"]
        for m in methods
    )
    archive(dest, "support-first", rows)
    model = json.loads((W / "source-selector.json").read_text())
    with (dest / "support-first.json").open("x") as f:
        json.dump({**summary, **model, "inputs": frozen}, f, indent=2, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("unknown command")
