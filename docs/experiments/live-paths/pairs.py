"""One local set of candidates per question. Fit small, shared weights, never entity IDs."""

import hashlib
import json
import math
import random
import re
import sys
from collections import Counter
from itertools import combinations

from validation import prompt

# isort: split
import numpy as np
from hotpot import norm
from lab import W, digest, unique, write
from shared import words
from transfer import from_shard

SEED = 20261223
TRAIN = 16_000
MODES = ("lexical", "connected")
ALIAS = re.compile(r"\s*\([^()]+\)\s*$")


def fingerprint(q):
    return hashlib.sha256(norm(q).encode()).hexdigest()


def features(question, doc, seed=None):
    """Build lexically scored pairs and a second block of directed features."""
    # Ties cannot depend on the input array position.
    titles = doc["title"]
    n = len(titles)
    assert 2 <= n <= 10 and len(set(titles)) == n
    keys = sorted(range(n), key=titles.__getitem__)
    names = [norm(titles[i]) for i in keys]
    aliases = [norm(ALIAS.sub("", titles[i])) for i in keys]
    sentences = [[norm(s) for s in doc["sentences"][i]] for i in keys]
    name_words = [set(words(name)) for name in names]
    bodies = [" ".join(s) for s in sentences]
    lines = [[set(words(s)) for s in a] for a in sentences]
    counts = [Counter(words(t + t + b)) for t, b in zip(names, bodies, strict=True)]
    q = norm(question)
    terms = words(question)
    tokens = sorted(set(terms))
    size = max(1, len(tokens))
    df = {w: sum(w in c for c in counts) for w in tokens}
    weights = {w: math.log((n + 1) / (df[w] + 0.5)) for w in tokens}
    z = max(1e-8, sum(weights.values()))

    def weight(terms):
        return sum(weights[t] for t in tokens if t in terms) / z

    lengths = [sum(c.values()) for c in counts]
    avg = max(1, sum(lengths) / n)
    split = float(
        bool(set(q.split()) & {"both", "either", "or", "and", "than", "between"})
    )
    grams = [" " + a + " " + b + " " for a, b in zip(q.split(), q.split()[1:])]
    docs, covers, mentions = [], [], []
    for i, count in enumerate(counts):
        title = name_words[i]
        cover = set(tokens).intersection(count)
        covers.append(cover)
        best = (
            sum(
                weights[w]
                * count[w]
                * 2.2
                / (count[w] + 1.2 * (0.25 + 0.75 * lengths[i] / avg))
                for w in tokens
            )
            / z
        )
        direct = float(names[i] in q and len(names[i].strip()) >= 3)
        alias = float(aliases[i] in q and len(aliases[i].strip()) >= 3)
        mentions.append(max(direct, alias))
        docs.append(
            [
                direct,
                alias,
                len(cover) / size,
                weight(cover),
                best,
                weight(title),
                len(title.intersection(tokens)) / max(len(title), 1),
                max((weight(line) for line in lines[i]), default=0.0),
                weight(lines[i][0]) if lines[i] else 0,
                sum(g in bodies[i] for g in grams) / max(len(grams), 1),
                sum(g in names[i] for g in grams) / max(len(grams), 1),
                sum(w in cover and df[w] == 1 for w in tokens) / size,
            ]
        )

    # All cross-document evidence lives in this second block. A mention
    # cannot prove authority or correctness. Learn how to rank its endpoint.
    edges = {}
    groups = []
    rng = random.Random(seed)
    for i in range(n):
        targets = [j for j in range(n) if i != j]
        shift = (
            rng.randrange(1, len(targets))
            if seed is not None and len(targets) > 1
            else 0
        )
        mapping = targets[shift:] + targets[:shift]
        groups.append(mapping)
        for j in targets:
            eligible = bool(name_words[j]) and len(aliases[j].strip()) >= 3
            exact = eligible and names[j] in bodies[i]
            short = eligible and aliases[j] in bodies[i]
            if not (exact or short):
                continue
            term = names[j] if exact else aliases[j]
            indexes = [k for k, s in enumerate(sentences[i]) if term in s]
            strength = max(
                (weight(lines[i][k] - name_words[j]) for k in indexes), default=0
            )
            edges[i, j] = [float(exact), float(short), float(0 in indexes), strength]
    outdegree = Counter(i for i, j in edges)
    mapped = {}
    for i in range(n):
        for j, k in zip((p for p in range(n) if p != i), groups[i], strict=True):
            if (i, j) in edges:
                mapped[i, k] = edges[i, j]

    index, table = [], []
    for i, j in combinations(range(n), 2):
        index.append(tuple(sorted([keys[i], keys[j]])))
        x = [
            v
            for a, b in zip(docs[i], docs[j], strict=True)
            for v in (min(a, b), max(a, b))
        ]
        a, b = covers[i], covers[j]
        x.extend(
            [
                weight(a | b),
                len(a | b) / size,
                weight(a & b),
                min(weight(a - b), weight(b - a)),
                max(weight(a - b), weight(b - a)),
                weight(name_words[i] | name_words[j]),
                split * min(mentions[i], mentions[j]),
                split * min(docs[i][4], docs[j][4]),
            ]
        )
        y = [0.0] * 12
        for u, v in [(i, j), (j, i)]:
            if (u, v) in mapped:
                aux = [
                    1.0,
                    *mapped[u, v],
                    1 / outdegree[u],
                    mentions[u],
                    mentions[v],
                    docs[u][4],
                    docs[v][4],
                    split,
                    mentions[u] * mentions[v],
                ]
                y = [a + b for a, b in zip(y, aux, strict=True)]
        table.append(x + y)
    return index, np.asarray(table, dtype=np.float64)


def fit():
    dev = {fingerprint(r["question"]) for r in from_shard("dev", ["question"])}
    seen = set()
    order = []
    outcomes = []
    x = None
    cols = ["question", "context", "supporting_facts.title"]
    for row in from_shard("unseen", cols):
        q, doc = row["question"], row["context"]
        h = fingerprint(q)
        if h in dev or h in seen:
            continue
        seen.add(h)
        order.append(h)
        index, X = features(q, doc)
        targets = set(row["supporting_facts"]["title"])
        goal = tuple(i for i, t in enumerate(doc["title"]) if t in targets)
        outcomes.append((len(index), index.index(goal)))
        if x is None:
            x = np.zeros((TRAIN, 45, X.shape[1]))
        x[len(seen) - 1, : len(index), :] = X
        if len(seen) % 2000 == 0:
            print("train", len(seen), flush=True)
        if len(seen) == TRAIN:
            break
    assert len(seen) == TRAIN and not seen & dev
    count, target = np.asarray(outcomes).T
    mask = np.arange(45) >= count[:, None]
    trained = {}
    for mode in MODES:
        size = x.shape[2] - (12 if mode == "lexical" else 0)
        rng = random.Random(SEED)
        indices = list(range(TRAIN))
        w = np.zeros(size)
        m = np.zeros(size)
        v = np.zeros(size)
        step = 0
        for _ in range(12):
            rng.shuffle(indices)
            for start in range(0, TRAIN, 64):
                step += 1
                ids = indices[start : start + 64]
                batch = x[ids, :, :size]
                scores = batch @ w
                scores[mask[ids]] = -1.0e9
                p = np.exp(scores - scores.max(axis=1, keepdims=True))
                p /= p.sum(axis=1, keepdims=True)
                p[np.arange(len(ids)), target[ids]] -= 1
                g = (batch * p[:, :, None]).sum(axis=(0, 1)) / len(ids) + 0.0005 * w
                m = 0.9 * m + 0.1 * g
                v = 0.999 * v + 0.001 * g * g
                w -= (
                    0.03
                    * (m / (1 - 0.9**step))
                    / (np.sqrt(v / (1 - 0.999**step)) + 1.0e-8)
                )
        assert np.isfinite(w).all()
        trained[mode] = np.round(w, 9).tolist()
    record = {
        "training": TRAIN,
        "order": digest(order),
        "unique_dev_questions": len(dev),
        "weights": trained,
    }
    with (W / "pair-weights.json").open("x") as f:
        json.dump(record, f, sort_keys=True, indent=2)
        f.write("\n")


def pick(q, doc, weights, i):
    index, x = features(q, doc)
    choices = {}
    for name, w in weights.items():
        choices[name] = index[int((x[:, : len(w)] @ w).argmax())]
    idx, wrong = features(q, doc, SEED + i)
    assert idx == index and np.array_equal(wrong[:, :-12], x[:, :-12])
    choices["rewired"] = index[int((wrong @ weights["connected"]).argmax())]
    return choices


def prepare():
    weights = json.loads((W / "pair-weights.json").read_text())["weights"]
    previous = unique(W / "dev-plan.jsonl")
    frozen = {
        x["request"]
        for a in ["independent", "linked", "route", "pair"]
        for x in unique(W / ("dev-" + a + ".jobs")).values()
    }
    plans = []
    jobs = {}
    for i, r in enumerate(from_shard("dev", ["question", "context"])):
        key = str(i)
        q, doc = r["question"], r["context"]
        choices = pick(q, doc, weights, i)
        reverse = pick(q, {k: v[::-1] for k, v in doc.items()}, weights, i)
        for name, ids in choices.items():
            assert ids == tuple(
                sorted(len(doc["title"]) - 1 - j for j in reverse[name])
            )
        h = hashlib.sha256(q.encode()).hexdigest()
        assert previous[key]["question"] == h
        req = {}
        for name in MODES:
            text = prompt(q, doc, choices[name])
            sha = digest(text)
            req[name] = sha
            if sha not in frozen:
                jobs.setdefault(
                    sha, {"key": sha, "request": sha, "prompt": text, "limit": 32}
                )
        plans.append({"key": key, "question": h, "choices": choices, "requests": req})
        if len(plans) % 1000 == 0:
            print("pair", len(plans), len(jobs), flush=True)
    assert len(plans) == 7405 and len(frozen) == 9348
    write(W / "pair-plan.jsonl", plans)
    write(W / "extra.jobs", jobs.values())
    print("added", len(jobs), flush=True)


if __name__ == "__main__":
    {"fit": fit, "prepare": prepare}[sys.argv[1]]()
