"""MAB source-aligned reading and supplemental generation, without reference labels."""

import ast
import re
import json
import hashlib
import sys
import math
from pathlib import Path
from collections import Counter
import numpy as np
import pyarrow.parquet as pq

from sessions import (
    W,
    Pair,
    digest,
    MiniLM,
    fuse,
    sortidx,
    words,
    context,
    representations,
)
from memory import choose

HERE = Path(__file__).resolve().parent


def data(kind):
    name = kind + ".parquet"
    hashes = json.loads((HERE.parent / "breadth/results/inputs.json").read_text())
    with (W / name).open("rb") as fp:
        assert hashlib.file_digest(fp, "sha256").hexdigest() == hashes[name]
    for i, b in enumerate(
        pq.ParquetFile(W / name).iter_batches(
            columns=["context", "questions", "metadata.source"], batch_size=1
        )
    ):
        row = b.to_pylist()[0]
        yield f"{kind}.{i}", row["metadata"]["source"], row["context"], row["questions"]


def record(out, key, text, limit, **kw):
    print(
        json.dumps(
            dict(key=key, prompt=text, request=digest(text), limit=limit, **kw),
            ensure_ascii=False,
        ),
        file=out,
    )


def read_documents():
    model = MiniLM(W)
    rust = Pair()
    files = {
        m: (W / (m + ".jobs")).open("x") for m in ("fragment", "record", "both", "link")
    }
    n = 0
    for prefix, source, raw, qs in data("Accurate_Retrieval"):
        if not source.startswith("ruler"):
            continue
        docs = [t.strip() for t in re.split(r"(?m)^Document \d+:\s*", raw)[1:]]
        assert all(docs) and len(docs) > 100
        queries = [q.split("Now Answer the Question:")[-1].strip() for q in qs]
        baseline = choose(rust, raw, qs, source)
        lexical = rust.rank(docs, queries, 50)
        semantic = (
            np.array([model.embed(q) for q in queries])
            @ np.array([model.embed(t[:1600]) for t in docs]).T
        )
        vectors = [sortidx(s)[:50] for s in semantic]
        titles = [
            t.splitlines()[0]
            if len(t.splitlines()) > 1 and len(t.splitlines()[0]) < 125
            else ""
            for t in docs
        ]
        counts = Counter(w for t in docs for w in set(words(t)))
        for j, (q, (old, limit, loc)) in enumerate(zip(queries, baseline, strict=True)):
            order = lexical[j][1]
            mixed = fuse([(order, 1), (vectors[j], 1)])
            candidates = set(mixed) | set(order[:20]) | set(vectors[j][:20])

            # Look for a title referenced by one of the highest-ranked source records.
            # No positional or query category features are used.
            def related(i):
                title = titles[i].lower()
                if len(title) < 3 or not words(title):
                    return 0.0
                for rank, k in enumerate(mixed[:3]):
                    if k != i and title in docs[k].lower():
                        remaining = set(words(q)) - set(words(docs[k]))
                        new = set(words(docs[i])) & remaining
                        return (
                            1
                            + sum(
                                math.log((1 + len(docs)) / (1 + counts[t]))
                                for t in sorted(new)
                            )
                        ) / (rank + 1)
                return 0.0

            peer = {i: related(i) for i in sorted(candidates)}
            positive = [i for i in sorted(peer, key=lambda i: -peer[i]) if peer[i] > 0]
            follow = list(dict.fromkeys(mixed[:2] + positive[:2] + mixed))[:4]
            key = f"{prefix}.{j}"
            record(files["fragment"], key, old, limit, source=source, loc=loc)
            for arm, ids in [
                ("record", order[:4]),
                ("both", mixed[:4]),
                ("link", follow),
            ]:
                ctx = "\n".join(docs[t][:720] for t in ids)
                text = (
                    "Use the excerpts to answer. Give a short phrase, no explanation.\n"
                    + ctx
                    + "\nQuestion: "
                    + q
                    + "\nAnswer:"
                )
                record(files[arm], key, text, limit, source=source, loc=ids)
            n += 1
        print(source, n, flush=True)
    assert n == 200
    rust.close()
    for f in files.values():
        f.close()


def remaining():
    model = MiniLM(W)
    rust = Pair()
    n = 0
    with (W / "conversational.jobs").open("x") as out:
        for prefix, source, raw, questions in data("Accurate_Retrieval"):
            if not source.startswith("longmemeval"):
                continue
            series = ast.literal_eval(raw)
            dates = series[::2]
            sessions = series[1::2]
            assert len(dates) == len(sessions) and all(
                set(t) == {"role", "content"} for h in sessions for t in h
            )
            docs = [
                " ".join(t["content"] for t in h if t["role"] == "user")
                for h in sessions
            ]
            lexical = rust.rank(docs, questions, 64)
            vectors = np.array([model.embed(s[:2000]) for s in docs])
            for j, q in enumerate(questions):
                _, facts, _, weights = representations(q, sessions)
                semantic = sortidx(vectors @ model.embed(q))
                top = fuse([(lexical[j][1], 1), (sortidx(facts), 1), (semantic, 1)])
                read = context(q, weights, dates, sessions, top)
                text = (
                    "Use the dated sessions below. Combine relevant facts, check the speaker and dates. Answer concisely. If unsupported, say unknown.\n"
                    + read
                    + "\n"
                    + q
                    + "\nAnswer:"
                )
                record(out, f"{prefix}.{j}", text, 50)
                n += 1
    rust.close()
    assert n == 300
    n = 0
    with (W / "narrative.jobs").open("x") as out:
        for prefix, source, raw, questions in data("Long_Range_Understanding"):
            if not source.startswith("infbench"):
                continue
            (q,) = questions
            # The public question includes two demonstrations. Sample from the entire timeline.
            width = 405
            evidence = "\n[…]\n".join(
                raw[int(i) : int(i) + width]
                for i in np.linspace(0, max(0, len(raw) - width), 24)
            )
            text = (
                "The following are chronological excerpts of the book.\n"
                + evidence
                + "\n\n"
                + q
            )
            record(out, prefix + ".0", text, 1200)
            n += 1
    assert n == 100


if __name__ == "__main__":
    {"ruler": read_documents, "rest": remaining}[sys.argv[1]]()
