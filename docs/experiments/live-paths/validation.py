"""Full passage validation. No answers, source types or supporting facts in selection."""

import hashlib
import math
import sys
from collections import defaultdict

import prepare as _prepare  # noqa: F401  (bootstrap the two prior experiment directories)

# isort: split
from hotpot import norm
from lab import W, digest, unique, write
from shared import words
from transfer import choose, from_shard

METHODS = ("independent", "linked", "route", "pair")


def explicit_pair(q, titles, first, second):
    query = norm(q)
    a, b = (norm(titles[i]) for i in (first, second))
    if (
        min(len(a.strip()), len(b.strip())) >= 3
        and a in query
        and b in query
        and a not in b
        and b not in a
    ):
        return True
    terms = set(query.split())
    if terms & {"either", "both", "or"}:
        return True
    return "and" in terms and bool(
        terms
        & {
            "first",
            "earlier",
            "later",
            "older",
            "younger",
            "same",
            "more",
            "less",
            "than",
            "which",
            "between",
        }
    )


def contents(doc, ids):
    return [doc["title"][i] + "\n" + "".join(doc["sentences"][i])[:1200] for i in ids]


def prompt(q, doc, ids):
    return (
        "Use the supplied paragraphs only. Give the final answer as a short phrase, name, number or yes/no. "
        "No explanation. If unknown, say unknown.\n"
        + "\n\n".join(contents(doc, ids))
        + "\nQuestion: "
        + q
        + "\nAnswer:"
    )


def prepare():
    plans = []
    jobs = defaultdict(list)
    for i, r in enumerate(from_shard("dev", ["question", "context"])):
        q, doc = r["question"], r["context"]
        p = choose(q, doc, 20261223 + i)
        pair = explicit_pair(q, doc["title"], p["first"], p["independent"])
        p["pair"] = p["independent"] if pair else p["linked"]
        choices = {a: sorted((p["first"], p[a])) for a in METHODS}
        key = str(i)
        plans.append(
            {
                "key": key,
                "question": hashlib.sha256(q.encode()).hexdigest(),
                "choices": choices,
            }
        )
        for a, ids in choices.items():
            assert len(set(ids)) == 2
            text = prompt(q, doc, ids)
            jobs[a].append(
                {"key": key, "request": digest(text), "prompt": text, "limit": 32}
            )
    assert len(plans) == 7405
    write(W / "dev-plan.jsonl", plans)
    for a in METHODS:
        write(W / ("dev-" + a + ".jobs"), jobs[a])
    print(
        "total",
        len({x["request"] for j in jobs.values() for x in j}),
        "distinct requests",
    )


def support(q, doc, ids, prediction):
    # Keep the source sentence index and only its visible prefix.
    candidates = []
    for index in ids:
        budget = 1200
        for pos, s in enumerate(doc["sentences"][index]):
            if budget <= 0:
                break
            excerpt = s[:budget]
            budget -= len(excerpt)
            if excerpt.strip():
                candidates.append((index, pos, norm(excerpt), set(words(excerpt))))
    query = set(words(q))
    ans = norm(prediction)
    has_value = ans.strip() not in {"", "yes", "no", "unknown", "noanswer"}
    weights = {
        w: math.log((len(candidates) + 1) / (sum(w in c[3] for c in candidates) + 0.5))
        for w in sorted(query)
    }
    top = []
    first = []
    for i, other in zip(ids, reversed(ids), strict=True):
        title = doc["title"][i]
        skip = set(words(title))
        link = norm(doc["title"][other])
        scores = []
        for index, pos, text, terms in candidates:
            if index != i:
                continue
            points = sum(
                weight for w, weight in weights.items() if w not in skip and w in terms
            )
            if len(link.strip()) >= 3 and link in text:
                points += 3
            if has_value and ans in text:
                points += 3
            scores.append((points, -pos))
        if scores:
            top.append([title, -max(scores)[1]])
            first.append([title, -scores[0][1]])
    return top, first


def locate():
    assert not (W / "port").exists()
    plans = unique(W / "dev-plan.jsonl")
    predictions = unique(W / "validation-pred.jsonl")
    assert all(
        x["request"] == x["key"] and not x.get("error") for x in predictions.values()
    )
    required = set()
    outputs = []
    for i, r in enumerate(from_shard("dev", ["question", "context"])):
        k = str(i)
        plan = plans[k]
        q, doc = r["question"], r["context"]
        assert plan["question"] == hashlib.sha256(q.encode()).hexdigest()
        out = {}
        cache = {}
        for a, ids in plan["choices"].items():
            h = digest(prompt(q, doc, ids))
            required.add(h)
            if h not in cache:
                p = predictions[h]["prediction"]
                selected, first = support(q, doc, ids, p)
                cache[h] = {
                    "request": h,
                    "selected": selected,
                    "first": first,
                    "titles": [doc["title"][x] for x in ids],
                }
            out[a] = cache[h]
        outputs.append({"key": k, "question": plan["question"], "out": out})
    assert len(outputs) == 7405 and required == set(predictions)
    write(W / "dev-support.jsonl", outputs)


if __name__ == "__main__":
    {"prepare": prepare, "locate": locate}[sys.argv[1]]()
