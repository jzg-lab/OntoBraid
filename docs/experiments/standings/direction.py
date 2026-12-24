"""Control for source identity and chronology, independent of the main experiment."""

import ast
import json
import random
import sys
from collections import Counter

from events import W, data, MiniLM, Book, digest


def invert(book):
    book.vectors = book.vectors[::-1].copy()
    for key, where in book.postings.items():
        book.postings[key] = book.n - 1 - where


def options(q):
    return q.split("Below is a list")[0], ast.literal_eval(
        q[q.index("[") : q.rindex("]") + 1]
    )


def real(name, questions, book):
    for j, q in enumerate(questions):
        prefix, choices = options(q)
        a = book.rank(prefix, choices)
        b = book.rank(prefix, choices[::-1])
        yield dict(
            key=f"{name}.{j}",
            question=digest(q),
            straight=a["fusion"][0],
            reordered=b["fusion"][0],
            order=a["order"][0],
        )


def stress(book, rng):
    # Each anchor is a different 55-word block. Distractors never overlap it.
    # Do not feed the target position to the retriever.
    loc = list(range(2, book.n - 2))
    rng.shuffle(loc)
    seen = set()
    groups = []
    for i in loc:
        if i in seen:
            continue
        seen.update(range(i - 2, i + 3))
        groups.append(i)
        if len(groups) == 600:
            break
    assert len(groups) == 600

    def quote(ix):
        return " ".join(book.docs[ix].split()[:55])

    for i in range(100):
        targets = groups[i * 6 : i * 6 + 6]
        options = list(map(quote, targets))
        correct = options[0]
        lead = quote(targets[0] - 1)
        assert len(set(options)) == 6 and lead not in options
        rng.shuffle(options)
        ranks = book.rank(lead, options)
        chosen = {a: int(ranks[a][0] == correct) for a in ("fusion", "order")}
        yield dict(sample=digest((lead, options)), chosen=chosen)


def prepare():
    rng = random.Random(20261223)
    model = MiniLM(W)
    books = [
        (name, text, qs)
        for name, src, text, qs in data("Accurate_Retrieval")
        if src == "eventqa_full"
    ]
    assert len(books) == 5
    jobs = {}
    wrong = {}
    tests = []
    for i, (name, text, qs) in enumerate(books):
        book = Book(text, model)
        for r in real(name, qs, book):
            jobs[r["key"]] = r
        for j, x in enumerate(stress(book, rng)):
            tests.append(x | dict(key=f"{i}.{j}", book=i))
        prev, _, prompts = books[i - 1]
        for j, q in enumerate(prompts):
            prefix, choices = options(q)
            wrong[f"{prev}.{j}"] = book.rank(prefix, choices)["fusion"][0]
        invert(book)
        for j, q in enumerate(qs):
            prefix, choices = options(q)
            result = book.rank(prefix, choices)
            r = jobs[f"{name}.{j}"]
            r.update(backwards=result["fusion"][0], reverse_order=result["order"][0])
        print(i, len(tests), flush=True)
        del book
    assert jobs.keys() == wrong.keys() and len(jobs) == len(tests) == 500
    with (W / "direction.private").open("x") as f:
        for k, t in jobs.items():
            print(json.dumps(t | dict(other_book=wrong[k])), file=f)
    with (W / "sequence.private").open("x") as f:
        for t in tests:
            print(json.dumps(t), file=f)


def grade():
    from measure import byid, archive, scores, OUT

    jobs = byid(W / "direction.private")
    study = byid(W / "sequence.private")
    earlier = byid(OUT / "events.jsonl.gz")
    assert len(jobs) == len(study) == 500
    score = scores("Accurate_Retrieval")
    result = []
    counts = Counter()
    for k, t in jobs.items():
        table = {}
        memo = {}
        for arm in [
            "straight",
            "reordered",
            "order",
            "backwards",
            "reverse_order",
            "other_book",
        ]:
            a = t[arm]
            if a not in memo:
                memo[a] = score(k, a, "substring_exact_match")
            label, h, v = memo[a]
            assert (
                label == "eventqa_full" and h == t["question"] == earlier[k]["question"]
            )
            table[arm] = dict(hit=int(v), response=digest(a))
            counts[arm] += int(v)
        for a, b in [("straight", "fusion"), ("order", "order")]:
            assert all(
                val == earlier[k]["out"][b][key] for key, val in table[a].items()
            )
        result.append(dict(key=k, question=t["question"], out=table))
    archive("direction", result)
    archive("sequence", study.values())
    print(counts)
    print(
        "true alternatives",
        [sum(x["chosen"][a] for x in study.values()) for a in ("fusion", "order")],
    )


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade}[sys.argv[1]]()
