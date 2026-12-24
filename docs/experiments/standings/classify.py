"""Fit once per visible set of demonstrations, never using test answers."""

import re
import json
import sys
import hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(1, str(HERE.parent / "breadth"))
from shared import W, digest

sys.path.insert(1, str(W / "host/docs/experiments/benchmark/official"))
from recall import MiniLM


def samples(s):
    return [
        (v.strip(), label)
        for v, label in re.findall(r"(?s)(.+?)\nlabel: (\d+)(?:\n|$)", s)
    ]


def classify(texts, queries, embed):
    labels = sorted(set(v for _, v in texts))
    ix = {s: i for i, s in enumerate(labels)}
    train = np.array([embed(t) for t, _ in texts])
    test = np.array([embed(t) for t in queries])
    y = np.array([ix[v] for _, v in texts])
    target = np.eye(len(labels))[y]
    means = target.T @ train / target.sum(axis=0)[:, None]
    centroid = test @ (means / np.linalg.norm(means, axis=1, keepdims=True)).T
    # Regularized linear predictor with unpenalized intercept.
    x = train - train.mean(axis=0)
    w = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ target)
    linear = (test - train.mean(axis=0)) @ w + target.mean(axis=0)
    cos = test @ train.T
    nearest = np.argsort(-cos, axis=1, kind="stable")[:, :15]
    support = (target[nearest] / (np.arange(15)[None, :, None] + 2)).sum(axis=1)
    for j, neighbors in enumerate(nearest):
        expected = np.bincount(
            y[neighbors],
            weights=1 / (np.arange(len(neighbors)) + 2),
            minlength=len(labels),
        )
        assert np.allclose(expected, support[j])
    votes = {"nearest": support, "centroid": centroid, "linear": linear}
    votes["combined"] = sum(
        1
        / (3 + np.argsort(np.argsort(-v, axis=1, kind="stable"), axis=1, kind="stable"))
        for v in votes.values()
    )
    result = {name: [labels[j] for j in v.argmax(axis=1)] for name, v in votes.items()}
    for j in range(len(queries)):
        yield {name: choices[j] for name, choices in result.items()}


def run():
    model = MiniLM(W)
    source = W / "Test_Time_Learning.parquet"
    assert (
        hashlib.sha256(source.read_bytes()).hexdigest()
        == json.loads((HERE.parent / "breadth/results/inputs.json").read_text())[
            source.name
        ]
    )
    data = pq.read_table(
        source, columns=["context", "questions", "metadata.source"]
    ).to_pylist()
    with (W / "categories.private").open("x") as out:
        for i, row in enumerate(data):
            if not row["source"].startswith("icl_"):
                continue
            teach = samples(row["context"])
            counts = Counter(v for _, v in teach)
            assert len(teach) > 5000 and len(counts) > 1
            q = row["questions"]
            for j, v in enumerate(classify(teach, q, model.embed)):
                item = {
                    "key": f"Test_Time_Learning.{i}.{j}",
                    "source": row["source"],
                    "n": len(teach),
                    "classes": len(counts),
                    "question": digest(q[j]),
                    "choices": v,
                }
                print(json.dumps(item), file=out)
            out.flush()
            print(i, len(teach), len(counts), flush=True)


if __name__ == "__main__":
    run()
