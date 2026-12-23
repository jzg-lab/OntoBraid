"""Freeze and score the transfer to held-out questions with the same short answer task."""

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from pairs import TRAIN, features, fingerprint

# isort: split
from lab import W, digest, write
from transfer import from_shard

from grade import sha
from support_first import sentences
from transfer_check import selected
from validation import contents, prompt

HERE = Path(__file__).resolve().parent
N = 1200
MODES = ("lexical", "connected", "excerpts", "leading", "promoted")


def cohort():
    dev = {fingerprint(row["question"]) for row in from_shard("dev", ["question"])}
    qs = [row["question"] for row in from_shard("unseen", ["question"])]
    first = sorted(
        (hashlib.sha256(q.encode()).hexdigest(), i) for i, q in enumerate(qs)
    )[:500]
    excluded = {fingerprint(qs[i]) for _, i in first} | {
        fingerprint(qs[i]) for i in selected()
    }
    training = {}
    candidates = {}
    for i, q in enumerate(qs):
        h = fingerprint(q)
        if h in dev or h in training:
            continue
        if len(training) < TRAIN:
            training[h] = None
        elif h not in excluded:
            candidates.setdefault(h, i)
    assert (
        digest(list(training))
        == json.loads((HERE / "pairing-inputs.json").read_text())["train-order"]
    )
    chosen = sorted(candidates, key=lambda h: digest("held-out-reading-20261223:" + h))[
        :N
    ]
    assert len(chosen) == N and not (set(chosen) & (dev | set(training) | excluded))
    return {candidates[h]: h for h in chosen}


def excerpt(q, doc, ids, w):
    scores = defaultdict(list)
    for (title, pos), x in sentences(q, doc, ids):
        scores[title].append(
            (sum(v * coef for v, coef in zip(x, w, strict=True)), -pos)
        )
    picked = []
    first = []
    variants = {k: [] for k in MODES[2:]}
    chars = []
    for idx in ids:
        title = doc["title"][idx]
        ordered = sorted(scores[title], reverse=True)
        important = {-pos for j, (s, pos) in enumerate(ordered[:3]) if j == 0 or s >= 0}
        leading = sorted(-pos for _, pos in ordered)[: len(important)]
        assert 1 <= len(important) == len(leading) <= 3
        picked.extend([[title, pos] for pos in sorted(important)])
        first.extend([[title, pos] for pos in leading])
        visible = []
        remaining = 1200
        for s in doc["sentences"][idx]:
            if remaining <= 0:
                break
            t = s[:remaining]
            remaining -= len(t)
            visible.append(t)
        assert "".join(visible) == "".join(doc["sentences"][idx])[:1200]
        rest = [s for i, s in enumerate(visible) if i not in important]
        key = [visible[i] for i in sorted(important)]
        lead = [visible[i] for i in leading]
        variants["excerpts"].append(key)
        variants["leading"].append(lead)
        variants["promoted"].append(key + rest)
        chars.append(len("".join(visible)))
    paragraphs = {
        k: {"title": [doc["title"][i] for i in ids], "sentences": v}
        for k, v in variants.items()
    }
    assert [len("".join(group)) for group in variants["promoted"]] == chars
    return picked, first, paragraphs


def prepare():
    config = json.loads((HERE / "pairing-inputs.json").read_text())
    ref = json.loads((HERE / "support-inputs.json").read_text())
    assert sha(W / "pair-weights.json") == config["pair-weights.json"]
    assert sha(W / "source-selector.json") == ref["source-selector.json"]
    weights = json.loads((W / "pair-weights.json").read_text())["weights"]
    w = json.loads((W / "source-selector.json").read_text())["weights"]
    selected_rows = cohort()
    out = []
    jobs = {}
    for i, r in enumerate(from_shard("unseen", ["question", "context"])):
        if i not in selected_rows:
            continue
        q, doc = r["question"], r["context"]
        assert fingerprint(q) == selected_rows[i]
        pairs, x = features(q, doc)
        info = {}
        for mode in MODES[:2]:
            params = weights[mode]
            ids = pairs[int((x[:, : len(params)] @ params).argmax())]
            picked, first, variants = excerpt(q, doc, ids, w)
            cases = [(mode, doc, ids, picked)]
            if mode == "connected":
                cases.extend(
                    (m, variants[m], (0, 1), first if m == "leading" else picked)
                    for m in MODES[2:]
                )
            for name, d, idxs, refs in cases:
                raw = prompt(q, d, idxs)
                h = digest(raw)
                jobs.setdefault(h, {"key": h, "request": h, "prompt": raw, "limit": 32})
                info[name] = {
                    "request": h,
                    "selected": refs,
                    "titles": [doc["title"][j] for j in ids],
                    "chars": sum(map(len, contents(d, idxs))),
                }
        assert list(info) == list(MODES)
        out.append({"key": str(i), "question": fingerprint(q), "out": info})
    assert len(out) == N
    write(W / "reading.jobs", jobs.values())
    write(W / "reading-plan.jsonl", out)
    lock = {
        "selection": digest(sorted(selected_rows.values())),
        "n": N,
        "unique": len(jobs),
        **{
            name: sha(W / name)
            for name in (
                "reading.jobs",
                "reading-plan.jsonl",
                "source-selector.json",
                "pair-weights.json",
            )
        },
    }
    with (W / "read-inputs.json").open("x") as f:
        json.dump(lock, f, sort_keys=True, indent=2)
        f.write("\n")
    print("locked", len(out), len(jobs))


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    else:
        raise ValueError("use prepare")
