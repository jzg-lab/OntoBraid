"""LongMemEval session retrieval. Read the dates, question and messages only."""

import collections
import hashlib
import json
import math
import re
import sys
import sqlite3
from contextlib import nullcontext
from pathlib import Path
import ijson
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(1, str(ROOT.parent / "breadth"))
from shared import Pair, W, digest, words

sys.path.insert(1, str(W / "host/docs/experiments/benchmark/official"))
from recall import MiniLM

FILES = {
    "small": "long-s-mirror.json",
    "medium": "long-m.json",
    "original": "paper-m.json",
}
PAPER = "fb5413e3b077c62927daab794836991a2fcfa61ceacab57dc679fb02daaff2d9"
EXTRA = set(
    "i your me my myself myself us them she him were about any more should so then much want does did could time someone know get an how some she all recent now would need mentioned remember what have last after before".split()
)


def stem(s):
    if len(s) > 5 and s.endswith("ies"):
        return s[:-3] + "y"
    if len(s) > 6 and s.endswith("ing"):
        return s[:-3]
    if len(s) > 5 and s.endswith("ed"):
        return s[:-2]
    if len(s) > 4 and s.endswith("s") and not s.endswith("ss"):
        return s[:-1]
    return s


def terms(s):
    return [stem(t) for t in words(s) if t not in EXTRA]


def representations(question, history):
    q = set(terms(question))
    rows = []
    freq = collections.Counter()
    for session in history:
        fact = []
        counts = collections.Counter()
        turns = []
        for t in session:
            if t["role"] != "user":
                continue
            s = t["content"]
            values = terms(s)
            common = collections.Counter(v for v in values if v in q)
            if common:
                turns.append((set(common), len(values)))
            counts.update(common)
            for sentence in re.split(r"(?<=[.?!])\s+|\n", s):
                if (
                    re.search(r"\b(?:I|my|mine|our|we)\b", sentence, re.I)
                    and len(sentence) < 530
                    and "?" not in sentence
                ):
                    fact.append(sentence)
        freq.update(counts.keys())
        rows.append((counts, turns, " ".join(fact)))
    weights = {v: math.log((len(rows) + 1) / (freq[v] + 0.5)) for v in q}

    def strength(items):
        return sum(weights[t] for t in sorted(q.intersection(items)))

    scores = []
    full = []
    for c, turns, facts in rows:
        score = sum(weights[t] * n * 2.2 / (1.2 + n) for t, n in c.items())
        match = max(
            (strength(items) / (1 + size / 125) for items, size in turns), default=0.0
        )
        scores.append(score + 0.85 * match)
        full.append(score + 0.85 * match + 0.75 * strength(terms(facts)))
    return scores, full, [r[2] for r in rows], weights


class Embed:
    def __init__(self):
        self.db = sqlite3.connect(W / "minilm-cache.db")
        self.db.execute(
            "create table if not exists v (k blob primary key, value blob) without rowid"
        )
        self.model = MiniLM(W)

    def __call__(self, text):
        key = hashlib.sha256(text.encode()).digest()
        result = self.db.execute("select value from v where k=?", (key,)).fetchone()
        if result:
            return np.frombuffer(result[0], dtype=np.float32)
        vec = np.array(self.model.embed(text), dtype=np.float32)
        assert vec.shape == (384,) and np.isfinite(vec).all()
        self.db.execute("insert into v values (?,?)", (key, vec.tobytes()))
        return vec


def fuse(arms):
    scores = collections.Counter()
    for order, weight in arms:
        for k, i in enumerate(order[:64]):
            scores[i] += weight / (8 + k)
    return [i for i, _ in scores.most_common(10)]


def sortidx(a):
    return sorted(range(len(a)), key=lambda i: (a[i], i), reverse=True)


def snippet(text, w, limit):
    if len(text) <= limit:
        return text
    variants = [text[i : i + limit] for i in range(0, len(text), limit // 2)]
    return max(variants, key=lambda s: sum(w.get(t, 0) for t in sorted(set(terms(s)))))


def context(q, w, dates, sessions, indices):
    items = []
    for i in sorted(indices[:5]):
        h = sessions[i]
        pairs = []
        for j, t in enumerate(h):
            if t["role"] != "user":
                continue
            ask = t["content"]
            reply = (
                h[j + 1]["content"]
                if j + 1 < len(h) and h[j + 1]["role"] == "assistant"
                else ""
            )
            s = sum(w.get(v, 0) for v in sorted(set(terms(ask))))
            aux = sum(w.get(v, 0) for v in sorted(set(terms(reply))))
            pairs.append((s + 0.28 * aux, j, ask, reply))
        lines = []
        for _, j, ask, reply in sorted(
            sorted(pairs, reverse=True)[:2], key=lambda e: e[1]
        ):
            lines.append(
                "User: "
                + snippet(ask, w, 285)
                + "\nAssistant: "
                + snippet(reply, w, 170)
            )
        items.append(dates[i] + "\n" + "\n".join(lines))
    return "\n\n".join(items)


def run(tag):
    source = W / FILES[tag]
    hashes = json.loads((ROOT.parent / "breadth/results/inputs.json").read_text())
    hashes["paper-m.json"] = PAPER
    for path in [source, W / "model.onnx", W / "tokenizer.json"]:
        with path.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == hashes[path.name]
    rust = Pair()
    encode = Embed()
    with (
        source.open("rb") as f,
        (W / (tag + "-ranks.private")).open("x") as out,
        (
            nullcontext() if tag == "original" else (W / (tag + "-qa.jobs")).open("x")
        ) as jobs,
    ):
        for k, r in enumerate(ijson.items(f, "item")):
            question = r["question"]
            sessions = [
                [{"role": t["role"], "content": t["content"]} for t in h]
                for h in r["haystack_sessions"]
            ]
            docs = [
                " ".join(t["content"] for t in h if t["role"] == "user")
                for h in sessions
            ]
            lexical = rust.rank(docs, [question], 64)[0][1]
            flat, facts, notes, w = representations(question, sessions)
            semantic = sortidx(
                np.array(
                    [
                        encode((note + " " + doc).strip()[:2000])
                        for note, doc in zip(notes, docs, strict=True)
                    ]
                )
                @ encode(question)
            )
            turn = sortidx(flat)
            facts = sortidx(facts)
            routes = {
                "original": lexical[:10],
                "turn": turn[:10],
                "facts": facts[:10],
                "semantic": semantic[:10],
                "mixed": fuse([(lexical, 1), (turn, 1), (facts, 1), (semantic, 2)]),
            }
            print(json.dumps(dict(key=str(k), ranks=routes)), file=out, flush=True)
            if jobs is None:
                encode.db.commit()
                if (k + 1) % 25 == 0:
                    print(tag, k + 1, flush=True)
                continue
            read = context(question, w, r["haystack_dates"], sessions, routes["mixed"])
            text = (
                "Answer the question from the user and assistant history. Use the session dates to interpret relative time. "
                "Identify the speaker. Distinguish past events and future plans. For current state use the most recent relevant update. "
                "Give a concise answer with all requested items. If unsupported, say there is not enough information.\n\n"
                + read
                + "\n\nCurrent date: "
                + r["question_date"]
                + "\nQuestion: "
                + question
                + "\nAnswer:"
            )
            print(
                json.dumps(
                    dict(key=str(k), request=digest(text), prompt=text, limit=96)
                ),
                file=jobs,
                flush=True,
            )
            encode.db.commit()
            if (k + 1) % 25 == 0:
                print(tag, k + 1, flush=True)
    assert k == 499
    rust.close()
    encode.db.close()


if __name__ == "__main__":
    run(sys.argv[1])
