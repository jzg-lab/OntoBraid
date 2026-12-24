"""Change one bit at a time. Use only training data and the unlabelled candidate pools."""

import json
import hashlib
import sys
from paths import (
    HERE,
    W,
    SEED,
    TRAIN,
    CatBoostRanker,
    Pool,
    np,
    OVERLAP,
    LINKS,
    expanded,
    sha,
    fingerprint,
    prompt,
    digest,
    write,
    unique,
)
from second import from_shard

SEEDS = (SEED, 101, 2017)
ARMS = ("overlap", "bit", "arrows", "full", "shuffled")
SIZE = {"overlap": 66, "bit": 67, "arrows": 68, "full": 103, "shuffled": 103}
SPLITS = {"dev": 7405, "unseen": 1200, "second": 1200}
PREDICT = ("bit", "arrows")
HIST = ("validation", "extra", "reading", "nonlinear", "controls", "second")


def groups_at(n):
    sizes = np.bincount(n)
    assert len(sizes) == TRAIN and sizes.min() >= 1 and sizes.max() <= 45
    offsets = np.cumsum(sizes)
    return zip([0, *offsets[:-1]], offsets, strict=True)


def reshape(raw, arm, seed, g=None, salt=0):
    assert raw.shape[1] == 103
    if arm == "full":
        return raw
    if arm == "shuffled":
        # The permutation is new per question. Use the same one when
        # auditing an equivalent presentation of that one candidate set.
        rng = np.random.default_rng([seed, salt])
        order = np.arange(len(raw))
        for lo, hi in groups_at(g) if g is not None else [(0, len(raw))]:
            rng.shuffle(order[lo:hi])
        if g is not None:
            assert np.array_equal(g[order], g)
        view = raw.copy()
        for i in LINKS:
            view[:, i] = raw[order, i]
        return view
    a = raw[:, OVERLAP]
    if arm in PREDICT:
        edge = raw[:, [64, 82]]
        assert np.all((edge == 1) | (edge == 0))
        value = edge.max(axis=1) if arm == "bit" else edge
        a = np.column_stack((a, value))
    assert a.shape[1] == SIZE[arm]
    return np.ascontiguousarray(a)


def target(seed, arm):
    if seed == SEED and arm in ("overlap", "full"):
        return W / (arm + ".cbm")
    return W / f"minimal-{seed}-{arm}.cbm"


def fit(seed):
    assert seed in SEEDS
    with np.load(W / "train-local.npz") as bundle:
        x, y, g = (bundle[k] for k in ("x", "labels", "groups"))
    assert len(x) == len(y) == len(g) and np.isfinite(x).all()
    assert np.all(np.diff(g) >= 0) and np.all(np.bincount(g, weights=y) == 1)
    assert len(np.unique(g)) == TRAIN
    for a in ARMS:
        path = target(seed, a)
        if seed == SEED and a in ("overlap", "full"):
            assert path.is_file()
            continue
        assert not path.exists()
        m = CatBoostRanker(
            loss_function="QuerySoftMax",
            depth=7,
            iterations=240,
            learning_rate=0.12,
            random_seed=seed,
            thread_count=3,
            allow_writing_files=False,
            verbose=False,
        )
        m.fit(Pool(reshape(x, a, seed, g=g), label=y, group_id=g, thread_count=3))
        m.save_model(str(path))
        print("trained", seed, a, SIZE[a], sha(path), flush=True)


def select(q, doc, salt, models):
    pairs, x = expanded(q, doc)
    out = {}
    for (seed, a), model in models.items():
        v = reshape(x, a, seed, salt=salt)
        idx = model.predict(v, thread_count=1).argmax()
        out[f"{seed}.{a}"] = pairs[idx]
    return out


def samples(tag):
    if tag == "second":
        path = W / "second.private"
        assert (
            sha(path) == json.loads((HERE / "second-lock.json").read_bytes())[path.name]
        )
        return {k: r for k, r in unique(path).items() if r["requests"]}
    old = []
    for part, lock in (("trees", "paths"), ("controls", "controls")):
        path = W / (tag + "-" + part + ".jsonl")
        assert (
            sha(path)
            == json.loads((HERE / (lock + "-lock.json")).read_bytes())[path.name]
        )
        old.append(unique(path))
    primary, control = old
    assert control.keys() == primary.keys()
    for k, v in primary.items():
        assert v["question"] == control[k]["question"]
        v["ids"]["overlap"] = control[k]["ids"]["overlap"]
    return primary


def seen_prompts():
    # Look at job hashes exclusively. No access to the previous text outputs here.
    known = set()
    for a in ("dev-linked", "dev-independent", "dev-route", "dev-pair", *HIST[1:]):
        known.update(x["request"] for x in unique(W / (a + ".jobs")).values())
    return known


def plan():
    models = {
        (s, a): CatBoostRanker().load_model(str(target(s, a)))
        for s in SEEDS
        for a in ARMS
    }
    known = seen_prompts()
    tasks = {}
    for j, (tag, n) in enumerate(SPLITS.items(), 1):
        selected = samples(tag)
        assert len(selected) == n
        rows = []
        for i, r in enumerate(from_shard(tag, ["question", "context"])):
            k = str(i)
            if k not in selected:
                continue
            sample = selected[k]
            q, doc = r["question"], r["context"]
            h = (
                hashlib.sha256(q.encode()).hexdigest()
                if tag == "dev"
                else fingerprint(q)
            )
            assert h == sample["question"]
            salt = 100000 * j + i
            choice = select(q, doc, salt, models)
            for a in ("overlap", "full"):
                assert list(choice[f"{SEED}.{a}"]) == sample["ids"][a]
            if len(rows) % 20 == 0:
                alt = select(q, {z: t[::-1] for z, t in doc.items()}, salt, models)
                for key, pair in choice.items():
                    assert pair == tuple(
                        sorted(len(doc["title"]) - 1 - p for p in alt[key])
                    )
            reqs = {}
            for a in PREDICT:
                text = prompt(q, doc, choice[f"{SEED}.{a}"])
                key = digest(text)
                reqs[a] = key
                if key not in known:
                    tasks.setdefault(
                        key, dict(key=key, request=key, prompt=text, limit=32)
                    )
            rows.append(dict(key=k, question=h, ids=choice, requests=reqs))
            if len(rows) % 1000 == 0:
                print(tag, len(rows), len(tasks), flush=True)
        assert len(rows) == n
        dest = W / ("minimal-" + tag + ".private")
        write(dest, rows)
        print(tag, sha(dest), flush=True)
    dest = W / "minimal.jobs"
    write(dest, tasks.values())
    print("new", len(tasks), sha(dest), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "fit":
        fit(int(sys.argv[2]))
    elif sys.argv[1] == "plan":
        plan()
    else:
        raise SystemExit("use fit SEED or plan")
