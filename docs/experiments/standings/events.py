"""Match each possible next event to its own passage, with no cross-question context."""

import ast
import sys
from collections import defaultdict, Counter
import json

import numpy as np
from documents import Pair, W, data, choose, digest, MiniLM
from sessions import terms

ARMS = ("local", "global", "meaning", "fusion", "order")


def features(s):
    tokens = terms(s)
    return set(tokens) | set(zip(tokens, tokens[1:]))


class Book:
    def __init__(self, raw, model):
        self.model = model
        tokens = raw.split()
        self.docs = [" ".join(tokens[i : i + 88]) for i in range(0, len(tokens), 55)]
        self.vectors = np.array([model.embed(t) for t in self.docs], dtype=np.float32)
        self.n = len(self.docs)
        postings = defaultdict(list)
        for i, t in enumerate(self.docs):
            for token in features(t):
                postings[token].append(i)
        self.postings = {k: np.asarray(v, dtype=np.int32) for k, v in postings.items()}

    def match(self, prompt):
        score = np.zeros(self.n)
        norm = 0
        for w in sorted(features(prompt), key=str):
            refs = self.postings.get(w)
            df = len(refs) if refs is not None else 0
            # Contiguous content words count together. Do not let an unattested
            # phrase dominate a short option containing a paraphrase.
            value = (0.6 if isinstance(w, tuple) else 1) * min(
                5, np.log((self.n + 1) / (df + 0.5))
            )
            if refs is not None:
                score[refs] += value
            if df or isinstance(w, str):
                norm += value
        return score / max(1, norm)

    def rank(self, prefix, choices):
        # Only this question and the book are available in this call.
        parts = [t.strip() for t in prefix.splitlines() if t.strip()]
        prompts = [parts[-1], *choices]
        vec = np.array([self.model.embed(t) for t in prompts], dtype=np.float32)
        cosine = vec @ self.vectors.T
        lexical = np.stack([self.match(s) for s in prompts])
        joint = (lexical + cosine) / 2
        # Decaying bonus for a plausible following passage, not a hard filter.
        prior = np.maximum(joint[0], 0)
        track = np.zeros(self.n)
        for i, p in enumerate(prior):
            track[i] = max(p, 0.99 * track[i - 1] if i else 0)
        track[:-1] = np.maximum(track[:-1], 0.9 * prior[1:])
        answer = {}
        for mode, a in [
            ("global", lexical),
            ("meaning", cosine),
            ("fusion", joint),
            ("order", joint + 0.45 * track),
        ]:
            choice, doc = map(int, np.unravel_index(a[1:].argmax(), a[1:].shape))
            answer[mode] = (choices[choice], [doc])
        return answer


def generate():
    model = MiniLM(W)
    rust = Pair()
    n = 0
    with (W / "events.private").open("x") as f:
        for name, source, raw, questions in data("Accurate_Retrieval"):
            if not source.startswith("eventqa"):
                continue
            book = Book(raw, model)
            # The previous method batches independent lookups. It does not
            # build documents from any question.
            prior = choose(rust, raw, questions, source)
            for j, (q, (_, value, loc)) in enumerate(
                zip(questions, prior, strict=True)
            ):
                choices = ast.literal_eval(q[q.index("[") : q.rindex("]") + 1])
                assert len(choices) == 6 and (value in choices or value == "")
                out = book.rank(q.split("Below is a list")[0], choices)
                out["local"] = (value, loc)
                assert set(out) == set(ARMS)
                d = dict(key=f"{name}.{j}", question=digest(q), source=source, out=out)
                print(json.dumps(d), file=f)
                n += 1
            f.flush()
            del book
            print(source, n, flush=True)
    rust.close()
    assert n == 1500


def grade():
    from measure import scores, byid, archive, previous

    inputs = byid(W / "events.private")
    assert len(inputs) == 1500
    baseline = byid(previous("breadth", "mab-grade"))
    score = scores("Accurate_Retrieval")
    totals = defaultdict(Counter)
    result = []
    for key, row in inputs.items():
        out = {}
        memo = {}
        for arm, (reply, indices) in row["out"].items():
            if reply not in memo:
                memo[reply] = score(key, reply, "substring_exact_match")
            group, h, v = memo[reply]
            assert (
                group == row["source"] == baseline[key]["group"]
                and h == row["question"]
            )
            out[arm] = dict(hit=int(v), response=digest(reply), refs=digest(indices))
            totals[group][arm] += int(v)
        assert out["local"]["hit"] == baseline[key]["score"]
        assert out["local"]["response"] == baseline[key]["response"]
        result.append(dict(key=key, group=group, question=h, out=out))
    archive("events", result)
    print(dict(totals))


if __name__ == "__main__":
    {"generate": generate, "grade": grade}[sys.argv[1]]()
