"""Nonlinear ranking of two pieces of public evidence, without IDs or answer text."""

import json
import sys
import re
import hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from catboost import CatBoostRanker, Pool

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "live-paths"
sys.path.insert(1, str(OLD))
from pairs import features, fingerprint, TRAIN, SEED, ALIAS

# isort: split
from hotpot import norm
from shared import words, digest
from lab import W, unique, write
from transfer import from_shard
from validation import prompt
from reader import cohort

ARMS = ("words", "edges", "full")
CONTROL = ("anchors", "overlap")
# Keep all independent cues. In the second control allow general token overlap,
# including residual evidence, without any directed title-to-passage signal.
ANCHORS = [*range(32), *range(44, 64), 101, 102]
OVERLAP = sorted(ANCHORS + [*range(74, 80), *range(92, 98)])
COLUMNS = dict(
    words=list(range(32)),
    edges=list(range(44)),
    full=list(range(103)),
    anchors=ANCHORS,
    overlap=OVERLAP,
)
LINKS = sorted(set(range(103)) - set(OVERLAP))
assert len(ANCHORS) == 54 and len(OVERLAP) == 66 and len(LINKS) == 37
LOCK = json.loads((OLD / "pairing-inputs.json").read_text())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def longest(subject, target):
    # Longest exact phrase of title/topic words in target, without an entity dictionary.
    for n in range(min(len(subject), 6), 0, -1):
        for i in range(len(subject) - n + 1):
            if " " + " ".join(subject[i : i + n]) + " " in target:
                return n
    return 0


def expanded(question, doc):
    pairs, base = features(question, doc)
    titles = doc["title"]
    n = len(titles)
    q = norm(question)
    terms = set(words(q))
    t = [norm(a) for a in titles]
    aliases = [norm(ALIAS.sub("", a)) for a in titles]
    names = [set(words(a)) for a in aliases]
    passages = [[norm(s) for s in lines] for lines in doc["sentences"]]
    bodies = [" ".join(x).replace("  ", " ") for x in passages]
    bodies = [re.sub(" +", " ", x) for x in bodies]
    sent = [[set(words(z)) for z in seq] for seq in passages]
    tokens = [set(words(t[i] + bodies[i])) for i in range(n)]
    df = Counter(k for s in tokens for k in s)
    tw = [sum(1 / df[k] for k in sorted(x & terms)) for x in tokens]
    peak = max(max(tw), 1e-8)
    anchors = []
    for i in range(n):
        seq = aliases[i].split()
        overlap = longest(seq, q)
        frac = overlap / min(max(1, len(seq)), 6)
        anchors.append(
            [
                tw[i] / peak,
                overlap,
                frac,
                float(aliases[i] in q),
                len(names[i] & terms) / max(1, len(names[i])),
                float(tw[i] == peak),
                sum(1 for v in tw if v > tw[i]),
                sum(k in terms and df[k] == 1 for k in sorted(names[i])),
                len(t[i].split()),
                len(passages[i]),
            ]
        )

    def directed(i, j):
        loc = [k for k, s in enumerate(passages[i]) if names[j] and aliases[j] in s]
        reach = max((len(names[j] & s) for s in sent[i]), default=0) / max(
            1, len(names[j])
        )
        p = longest(aliases[j].split(), bodies[i])
        other = terms - names[i] - names[j]
        bridge = names[j] - terms
        residual = terms - tokens[i]
        hits = max((len(other & sent[i][k]) for k in loc), default=0)
        nearby = max(
            (len(other & set.union(*sent[i][max(0, k - 1) : k + 2])) for k in loc),
            default=0,
        )
        return [
            float(bool(loc)),
            len(loc),
            1 / (1 + min(loc)) if loc else 0.0,
            reach,
            p,
            p / max(1, len(aliases[j].split())),
            hits,
            nearby,
            len(bridge & tokens[i]),
            len(bridge & tokens[i]) / max(1, len(bridge)),
            len(residual & tokens[j]) / max(1, len(residual)),
            sum(1 / df[w] for w in sorted(residual & tokens[j])),
            len(names[i] & names[j]),
            float(aliases[i] == aliases[j]),
            len((tokens[i] & tokens[j]) - terms),
            sum(1 / df[w] for w in sorted((tokens[i] & tokens[j]) - terms)),
            len((names[j] & tokens[i]) - names[i] - terms),
            sum(1 for k in names[j] & tokens[i] if df[k] == 2),
        ]

    out = []
    for a, b in pairs:
        i, j = sorted(
            (a, b), key=lambda k: (anchors[k][3], anchors[k][0], t[k]), reverse=True
        )
        u, v = directed(i, j), directed(j, i)
        out.append(
            anchors[i]
            + anchors[j]
            + u
            + v
            + [
                u[0] * v[0],
                float(
                    bool(
                        re.search(
                            r"\b(both|or|earlier|later|same|either|older|younger|more|than)\b",
                            q,
                        )
                    )
                ),
                float(q.split()[0] in ("are", "were", "did", "do", "is", "does")),
            ]
        )
    return pairs, np.column_stack([base, np.array(out)]).astype("float32")


def training():
    dev = {fingerprint(r["question"]) for r in from_shard("dev", ["question"])}
    seen = {}
    x = None
    labels = np.zeros(TRAIN * 45, dtype=np.int32)
    groups = labels.copy()
    pos = 0
    for r in from_shard("unseen", ["question", "context", "supporting_facts.title"]):
        h = fingerprint(r["question"])
        if h in dev or h in seen:
            continue
        pairs, values = expanded(r["question"], r["context"])
        gold = set(r["supporting_facts"]["title"])
        target = tuple(k for k, t in enumerate(r["context"]["title"]) if t in gold)
        if x is None:
            x = np.zeros((TRAIN * 45, values.shape[1]), dtype="float32")
        labels[pos + pairs.index(target)] = 1
        groups[pos : pos + len(pairs)] = len(seen)
        x[pos : pos + len(pairs)] = values
        pos += len(pairs)
        seen[h] = None
        if not len(seen) % 2000:
            print("prepared", len(seen), flush=True)
        if len(seen) == TRAIN:
            break
    assert len(seen) == TRAIN and digest(list(seen)) == LOCK["train-order"]
    np.savez(W / "train-local.npz", x=x[:pos], labels=labels[:pos], groups=groups[:pos])


def fit(arms=ARMS):
    with np.load(W / "train-local.npz") as data:
        x, y, g = (data[k] for k in ["x", "labels", "groups"])
    assert len(x) == len(y) == len(g) and np.isfinite(x).all()
    assert len(np.unique(g)) == TRAIN and np.all(np.bincount(g, weights=y) == 1)
    assert x.shape[1] == 103
    for name in arms:
        cols = COLUMNS[name]
        model = CatBoostRanker(
            loss_function="QuerySoftMax",
            depth=7,
            iterations=240,
            learning_rate=0.12,
            random_seed=SEED,
            thread_count=3,
            allow_writing_files=False,
            verbose=60,
        )
        model.fit(
            Pool(np.ascontiguousarray(x[:, cols]), label=y, group_id=g, thread_count=3)
        )
        path = W / (name + ".cbm")
        assert not path.exists()
        model.save_model(str(path))
        print("fit", name, len(cols), sha(path), flush=True)


def choose(q, doc, models, perturb=None):
    ps, X = expanded(q, doc)
    choices = {
        arm: ps[int(model.predict(X[:, COLUMNS[arm]], thread_count=1).argmax())]
        for arm, model in models.items()
    }

    if perturb is not None:
        # The column block moves together, independent features stay at each pair.
        rng = np.random.default_rng(perturb)
        for i in range(3):
            shift = int(rng.integers(1, len(ps))) if len(ps) > 1 else 0
            view = X.copy()
            view[:, LINKS] = np.roll(X[:, LINKS], shift, axis=0)
            ix = models["full"].predict(view, thread_count=1).argmax()
            choices[f"misplaced{i}"] = ps[int(ix)]
    return choices


def plan(controls=False):
    arms = CONTROL if controls else ARMS
    tag = "controls" if controls else "nonlinear"
    part = "controls" if controls else "trees"
    models = {
        a: CatBoostRanker().load_model(str(W / (a + ".cbm")))
        for a in (arms + ("full",) if controls else arms)
    }
    assert sha(W / "pair-plan.jsonl") == LOCK["pair-plan.jsonl"]
    assert (
        sha(W / "reading-plan.jsonl")
        == json.loads((OLD / "read-inputs.json").read_text())["reading-plan.jsonl"]
    )
    prior = unique(W / "pair-plan.jsonl")
    held = cohort()
    req = set()
    for a in ["independent", "linked", "route", "pair"]:
        req.update(x["request"] for x in unique(W / ("dev-" + a + ".jobs")).values())
    req.update(unique(W / "extra.jobs"))
    req.update(unique(W / "reading.jobs"))
    if controls:
        req.update(unique(W / "nonlinear.jobs"))
    jobs = {}
    for split in ["dev", "unseen"]:
        planned = unique(W / (split + "-trees.jsonl")) if controls else {}
        plans = []
        for i, r in enumerate(from_shard(split, ["question", "context"])):
            if split == "unseen" and i not in held:
                continue
            q, doc = r["question"], r["context"]
            key = str(i)
            h = (
                hashlib.sha256(q.encode()).hexdigest()
                if split == "dev"
                else fingerprint(q)
            )
            assert h == (prior[key]["question"] if split == "dev" else held[i])
            perturb = SEED + i if controls else None
            ids = choose(q, doc, models, perturb)
            if controls:
                assert list(ids["full"]) == planned[key]["ids"]["full"]
            if i % 20 == 0:
                other = choose(q, {k: v[::-1] for k, v in doc.items()}, models, perturb)
                for a, p in ids.items():
                    assert p == tuple(
                        sorted(len(doc["title"]) - 1 - j for j in other[a])
                    )
            requests = {}
            for arm in arms:
                p = ids[arm]
                text = prompt(q, doc, p)
                z = digest(text)
                requests[arm] = z
                if z not in req:
                    jobs.setdefault(z, dict(key=z, request=z, prompt=text, limit=32))
            plans.append(dict(key=key, question=h, ids=ids, requests=requests))
            if len(plans) % 1000 == 0:
                print(split, len(plans), len(jobs), flush=True)
        assert len(plans) == (7405 if split == "dev" else 1200)
        write(W / (split + "-" + part + ".jsonl"), plans)
    write(W / (tag + ".jobs"), jobs.values())
    print("new requests", len(jobs), flush=True)


if __name__ == "__main__":
    {
        "training": training,
        "fit": fit,
        "plan": plan,
        "fit-controls": lambda: fit(CONTROL),
        "plan-controls": lambda: plan(True),
    }[sys.argv[1]]()
