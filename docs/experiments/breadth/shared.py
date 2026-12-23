"""Public-text projection only. The trusted adapter owns the in-memory store."""

import collections
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
W = Path(os.environ["BENCH_ROOT"]).resolve()
NEW = HERE.parents[2] / "target/debug/examples"
OLD = W / "legacy/target/debug"
STOP = set(
    "i you he she it we they me my his her our their who how a an the and is are were was am been in at that to as on by of for with or does did do this which from what where when why can would there has have had be s all any".split()
)
WORD = re.compile(r"[^\W_]+")


def digest(v):
    return hashlib.sha256(
        json.dumps(
            v, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def words(s):
    return [x for x in WORD.findall(s.lower()) if x not in STOP]


class Pair:
    def __init__(self):
        self.ps = [
            subprocess.Popen(
                [d / "recall"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
            for d in (OLD, NEW)
        ]

    def rank(self, texts, questions, k):
        terms = {}
        query_ids = [
            [terms.setdefault(x, len(terms)) for x in dict.fromkeys(words(q))]
            for q in questions
        ]
        postings = [[] for _ in terms]
        lengths = []
        for i, text in enumerate(texts):
            tokens = WORD.findall(text.lower())
            lengths.append(len(tokens))
            for t, n in collections.Counter(
                terms[x] for x in tokens if x in terms
            ).items():
                postings[t].append((i, n))
        body = (
            json.dumps(
                dict(lengths=lengths, terms=postings, queries=query_ids, k=k),
                separators=(",", ":"),
            ).encode()
            + b"\n"
        )
        for p in self.ps:
            p.stdin.write(body)
            p.stdin.flush()
        left, right = [p.stdout.readline() for p in self.ps]
        if not left or left != right:
            raise ValueError("empty reply or different retrieval")
        ranks = json.loads(right)
        assert len(ranks) == len(questions)
        return ranks

    def close(self):
        for p in self.ps:
            p.stdin.close()
            if p.wait(timeout=15):
                raise ValueError("reader failed")
            p.stdout.close()
