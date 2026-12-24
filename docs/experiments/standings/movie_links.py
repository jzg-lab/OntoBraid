"""Separate the speaker from the title, and the known history from the next recommendation."""

import json
import re
import sys
from collections import Counter, defaultdict
import numpy as np
from movies import W, data, MiniLM, Pair, answers, titles, relative, digest

ARMS = ("clean", "conversation", "reply", "merged")


def clean_names(s):
    return titles(re.sub(r"(?m)^(?:User|System):", "", s))


def clean_score(doc, views, lex, cos, qs):
    graph = defaultdict(Counter)
    popularity = Counter()
    seen = Counter()
    for t, targets in zip(doc, views, strict=True):
        mentions = clean_names(t)
        seen.update(sorted(mentions))
        popularity.update(sorted(targets))
        for title in sorted(mentions):
            graph[title].update(sorted(targets - {title}))

    def weighted(ids):
        votes = Counter()
        for i, j in enumerate(ids):
            for name in sorted(views[j]):
                votes[name] += (4 + i) ** -0.8
        return votes

    for j, q in enumerate(qs):
        scores = {}
        net = Counter()
        for t in sorted(clean_names(q)):
            for v, w in graph.get(t, {}).items():
                net[v] += w / ((seen[t] + 3) ** 0.6 * (seen[v] + 8) ** 0.22)
        for name, c in [
            ("words", weighted(lex[j][1])),
            ("emb", weighted(np.argsort(-cos[j], kind="stable")[:100])),
            ("net", net),
            ("pop", popularity),
        ]:
            scores[name] = relative(
                {k: v for k, v in c.items() if k.casefold() not in q.casefold()}
            )
        total = Counter()
        for k in ("words", "emb", "net", "pop"):
            total.update(
                {x: v * (0.12 if k == "pop" else 1) for x, v in scores[k].items()}
            )
        yield total


def examples(text):
    history = []
    used = set()
    for line in text.splitlines():
        named = clean_names(line)
        if line.startswith("System:") and named - used and history:
            yield "\n".join(history), named - used
        used.update(named)
        history.append(line)


def score(neighbors, pop, denom, queries, docs, offers, lex, semantic):
    for j, q in enumerate(queries):
        known = clean_names(q)
        candidates = Counter()
        for t in sorted(known):
            for a, n in neighbors.get(t, {}).items():
                candidates[a] += n / (denom[t] + 4) ** 0.7
        dense = np.argsort(-semantic[j], kind="stable")[:200]
        bag = relative(candidates)
        total = Counter()
        for ids, scale in [(lex[j][1], 1), (dense, 1)]:
            votes = Counter()
            for i, k in enumerate(ids):
                d = docs[k]
                overlap = known & clean_names(d)
                strength = 1 + sum(3 / (1 + denom[t] / 80) for t in sorted(overlap))
                for name in sorted(offers[k]):
                    votes[name] += strength / ((6 + i) ** 0.75 * len(offers[k]) ** 0.6)
            total.update({k: v * scale for k, v in relative(votes).items()})
        total.update({k: v * 0.6 for k, v in bag.items()})
        total.update({k: 0.08 * v for k, v in relative(pop).items()})
        yield relative(
            {
                k: v
                for k, v in total.items()
                if k not in known
                and not re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", q, re.I)
            }
        )


def prepare():
    model = MiniLM(W)
    rust = Pair()
    raw, qs, key = next(
        (t, q, p) for p, s, t, q in data("Test_Time_Learning") if s.startswith("recsys")
    )
    full = re.split(r"Dialogue \d+:", raw)[1:]
    assert len(full) == 8928
    partial = [pair for d in full for pair in examples(d)]
    contexts = {
        "conversation": (full, [answers(x) for x in full]),
        "reply": tuple(zip(*partial, strict=True)),
    }
    pred = {}
    vec = np.array([model.embed(q) for q in qs], dtype=np.float32)
    for arm, (docs, offers) in contexts.items():
        print(arm, len(docs), flush=True)
        rank = rust.rank(docs, qs, 100)
        sim = vec @ np.array([model.embed(d) for d in docs], dtype=np.float32).T
        if arm == "conversation":
            pred["clean"] = list(clean_score(docs, offers, rank, sim, qs))
        net = defaultdict(Counter)
        pop = Counter()
        counts = Counter()
        for t, choices in zip(docs, offers, strict=True):
            seen = clean_names(t)
            pop.update(sorted(choices))
            counts.update(sorted(seen))
            for m in sorted(seen):
                net[m].update(sorted(choices - {m}))
        pred[arm] = list(score(net, pop, counts, qs, docs, offers, rank, sim))
    rust.close()
    with (W / "movie-links.private").open("x") as f:
        for i, q in enumerate(qs):
            scores = {a: p[i] for a, p in pred.items()}
            scores["merged"] = scores["conversation"] + scores["reply"]
            out = {}
            for a in ARMS:
                choices = [t for t, v in scores[a].most_common(20)]
                assert len(choices) == len(set(choices)) == 20
                out[a] = "\n".join(f"{j + 1}. {t}" for j, t in enumerate(choices))
            print(
                json.dumps(dict(key=f"{key}.{i}", question=digest(q), out=out)), file=f
            )


def grade():
    from measure import scores, archive, byid, OUT

    judge = scores("Test_Time_Learning")
    tested = byid(W / "movie-links.private")
    old = byid(OUT / "movies.jsonl.gz")
    assert old.keys() == tested.keys() and len(tested) == 200
    rows = []
    for k, t in tested.items():
        out = {}
        memo = {}
        for a, r in t["out"].items():
            assert len(r.splitlines()) == 20
            if r not in memo:
                memo[r] = judge(k, r, "recsys_recall@5")
            g, h, value = memo[r]
            assert (
                g == "recsys_redial_full" and h == t["question"] == old[k]["question"]
            )
            out[a] = dict(response=digest(r), hit=value)
        rows.append(dict(key=k, question=h, out=out))
        if len(rows) % 20 == 0:
            print(len(rows), "scored", flush=True)
    archive("movie-links", rows)
    for a in ARMS:
        print(a, sum(r["out"][a]["hit"] for r in rows) / len(rows))


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade}[sys.argv[1]]()
