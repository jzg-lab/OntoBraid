"""Apply two published retrieval ideas to anonymous local sessions before evaluating them."""

import collections
import hashlib
import json
import os
import sqlite3
import sys

import ijson
import numpy as np
from measure import W, UP, HERE, digest, sha
from sessions import Pair, Embed, FILES, representations, sortidx

ARMS = ("original", "flat", "maximum", "three", "fusion")
CACHE = "chunk-v1-256"


def pieces(text):
    return [
        text[i : i + 500]
        for i in range(0, len(text), 400)
        if len(text[i : i + 500].strip()) > 50
    ] or [text]


class ChunkIndex:
    """Cache only model outputs, keyed by the text of a single unlabelled session."""

    def __init__(self, encode, salt):
        self.model = encode.model
        self.salt = salt
        self.db = sqlite3.connect(W / "chunks-cache.db")
        self.db.execute(
            "create table if not exists vector (k blob primary key, vectors blob)"
        )
        self.count = 0

    def similarities(self, session, q):
        text = "\n".join(t["role"] + ": " + t["content"] for t in session)
        parts = pieces(text)
        key = hashlib.sha256((self.salt + text).encode()).digest()
        row = self.db.execute("select vectors from vector where k=?", (key,)).fetchone()
        if row is None:
            values = np.asarray(
                [self.model.embed(v) for v in [text, *parts]], dtype=np.float32
            )
            assert values.shape == (len(parts) + 1, 384) and np.isfinite(values).all()
            self.db.execute("insert into vector values (?,?)", (key, values.tobytes()))
            self.count += len(values)
        else:
            values = np.frombuffer(row[0], dtype=np.float32).reshape(
                (1 + len(parts), 384)
            )
        return parts, values @ q

    def rank(self, session, q):
        parts, sim = self.similarities(session, q)
        best = sim[1:].argmax()
        above = sorted(map(float, sim[1:]), reverse=True)[:3]
        return (
            float(sim[0]),
            above[0],
            sum(above) / len(above),
            parts[int(best)],
            len(parts),
        )


def merge(arms):
    scores = collections.Counter()
    for order, w in arms:
        for j, key in enumerate(order[:64]):
            scores[key] += w / (8 + j)
    return [i for i, _ in scores.most_common(20)]


def job(question, today, date, sample):
    return (
        "Does this excerpt give specific evidence for any part of the question? "
        "Return one digit only. 2 = specific evidence, 1 = related topic only, 0 = unrelated.\n"
        + "Session date: "
        + date
        + "\n"
        + sample
        + "\nQuestion date: "
        + today
        + "\nQuestion: "
        + question
        + "\nRating:"
    )


def sources(tag):
    old = W / (tag + "-ranks.private")
    path = W / FILES[tag]
    hashes = json.loads((UP / "breadth/results/inputs.json").read_bytes())
    for p in (path, W / "model.onnx", W / "tokenizer.json"):
        assert sha(p) == hashes[p.name]
    salt = CACHE + hashes["model.onnx"] + hashes["tokenizer.json"]
    return path, old, salt


def select(tag):
    path, old, salt = sources(tag)
    encoder = Embed()
    index = ChunkIndex(encoder, salt)
    engine = Pair()
    dest = W / (tag + "-chunks.private")
    pending = W / ("rank-" + tag + ".jobs")
    with (
        path.open("rb") as raw,
        old.open() as prior,
        dest.open("x") as out,
        pending.open("x") as tasks,
    ):
        for i, (row, v) in enumerate(
            zip(ijson.items(raw, "item"), map(json.loads, prior), strict=True)
        ):
            q = row["question"]
            turns = [
                [dict(role=t["role"], content=t["content"]) for t in seq]
                for seq in row["haystack_sessions"]
            ]
            days = row["haystack_dates"]
            question_date = row["question_date"]
            docs = [
                " ".join(t["content"] for t in seq if t["role"] == "user")
                for seq in turns
            ]
            lex = engine.rank(docs, [q], 64)[0][1]
            flat, facts, notes, _ = representations(q, turns)
            vector = encoder(q)
            sem = sortidx(
                np.asarray(
                    [
                        encoder((a + " " + b).strip()[:2000])
                        for a, b in zip(notes, docs, strict=True)
                    ]
                )
                @ vector
            )
            arms = [(lex, 1), (sortidx(flat), 1), (sortidx(facts), 1), (sem, 2)]
            order = merge(arms)
            assert v["key"] == str(i) and order[:10] == v["ranks"]["mixed"]
            assert len(set(order)) == len(order) == min(len(turns), 20)
            chunks = [index.rank(s, vector) for s in turns]
            flat_order, highest, three = [
                sortidx([c[j] for c in chunks]) for j in range(3)
            ]
            plans = dict(
                original=order,
                flat=flat_order[:20],
                maximum=highest[:20],
                three=three[:20],
                fusion=merge(arms + [(three, 2)]),
            )
            assert tuple(plans) == ARMS
            requests = []
            for j, k in enumerate(order):
                p = job(q, question_date, days[k], chunks[k][3])
                req = digest(p)
                requests.append(req)
                task = dict(key=f"{i}.{j}", prompt=p, request=req, limit=4)
                print(json.dumps(task, ensure_ascii=False), file=tasks)
            record = dict(
                key=str(i),
                question=digest(q),
                candidates=len(turns),
                parts=sum(t[4] for t in chunks),
                ranks=plans,
                requests=requests,
            )
            print(json.dumps(record), file=out)
            index.db.commit()
            encoder.db.commit()
            if (i + 1) % 10 == 0:
                tasks.flush()
                out.flush()
                print(tag, i + 1, "new vectors", index.count, flush=True)
            if (i + 1) % 50 == 0:
                stat = os.statvfs(W)
                if stat.f_bavail * stat.f_frsize < 5 * 1024**3:
                    raise OSError("insufficient working storage for local cache")
    assert i == 499
    engine.close()
    index.db.close()
    encoder.db.close()
    lock = HERE / (tag + "-chunks-lock.json")
    observed = {f.name: sha(f) for f in (dest, pending)}
    if lock.exists():
        assert observed == json.loads(lock.read_bytes())
    print(observed, flush=True)


if __name__ == "__main__":
    tag = sys.argv[1]
    assert tag in ("small", "medium")
    select(tag)
