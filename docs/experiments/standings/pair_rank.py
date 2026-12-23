"""Reorder fixed sessions with a small local passage scorer. No QA judgement."""

import json
import sys
import time

import ijson
import numpy as np
from chunks import ChunkIndex, Embed, job, sources
from measure import HERE, W, archive, byid, digest, sha
from sessions import MiniLM

LOCK = HERE / "pair-rank-lock.json"
MODEL = W / "ranker"
FILES = {
    "model.onnx": "3573b6b9593cb2f75987a31815d409ca3dd8808629118fd20451bb1a5d90cec7",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
}


def pair(model, query, passage):
    encoded = model.tok.encode(query, passage)
    n = len(encoded.ids)
    assert 0 < n <= 256 and 1 in encoded.type_ids
    batch = {
        "input_ids": encoded.ids,
        "attention_mask": encoded.attention_mask,
        "token_type_ids": encoded.type_ids,
    }
    v = model.model.run(
        None, {k: np.asarray([x], dtype=np.int64) for k, x in batch.items()}
    )[0]
    assert v.shape == (1, 1) and np.isfinite(v).all()
    return dict(request=digest([query, passage]), score=float(v[0, 0]), tokens=n)


def score(model, tag):
    path, _, salt = sources(tag)
    prior = W / (tag + "-chunks.private")
    for name, value in json.loads(
        (HERE / (tag + "-chunks-lock.json")).read_bytes()
    ).items():
        assert sha(W / name) == value
    old = byid(prior)
    embed = Embed()
    index = ChunkIndex(embed, salt)
    seen = 0
    start = time.monotonic()
    with path.open("rb") as f, (W / (tag + "-pairs.private")).open("x") as out:
        for i, row in enumerate(ijson.items(f, "item")):
            key = str(i)
            q = row["question"]
            baseline = old[key]
            assert baseline["question"] == digest(q)
            vector = embed(q)
            ranks = baseline["ranks"]
            items = {}
            for j in dict.fromkeys(ranks["original"] + ranks["fusion"]):
                parts, sim = index.similarities(row["haystack_sessions"][j], vector)
                best = np.argsort(-sim[1:], kind="stable")[:3]
                if j in ranks["original"]:
                    p = job(
                        q,
                        row["question_date"],
                        row["haystack_dates"][j],
                        parts[best[0]],
                    )
                    assert digest(p) == baseline["requests"][ranks["original"].index(j)]
                items[str(j)] = [pair(model, q, parts[b]) for b in best]
                seen += len(best)
            record = dict(key=key, question=digest(q), pairs=items)
            print(json.dumps(record, allow_nan=False), file=out)
            if (i + 1) % 25 == 0:
                print(tag, i + 1, seen, round(time.monotonic() - start, 1), flush=True)
    embed.db.close()
    index.db.close()
    assert index.count == 0 and i == 499


def run():
    assert all(sha(MODEL / k) == v for k, v in FILES.items())
    model = MiniLM(MODEL)
    q = "How many people live in Berlin?"
    assert (
        pair(
            model,
            q,
            "Berlin had a population of 3,520,031 registered inhabitants in an area of 891.82 square kilometers.",
        )["score"]
        > 0
    )
    assert pair(model, q, "Berlin is well known for its museums.")["score"] < 0
    for tag in ("small", "medium"):
        score(model, tag)


def verify():
    from report import score_rankings

    data = {"model": FILES}
    for tag in ("small", "medium"):
        raw = byid(W / (tag + "-pairs.private"))
        prior = W / (tag + "-chunks.private")
        assert (
            sha(prior)
            == json.loads((HERE / (tag + "-chunks-lock.json")).read_bytes())[prior.name]
        )
        plans = byid(prior)
        orders = score_rankings(raw, plans)
        data[tag] = dict(inputs=digest(raw), orders=digest(orders))
    if LOCK.exists():
        assert json.loads(LOCK.read_bytes()) == data
    print(data, flush=True)
    return data


def grade():
    assert LOCK.exists()
    verify()
    for tag in ("small", "medium"):
        archive(tag + "-pairs", byid(W / (tag + "-pairs.private")).values())


if __name__ == "__main__":
    {"run": run, "verify": verify, "grade": grade}[sys.argv[1]]()
