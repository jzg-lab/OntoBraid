"""Fresh sampled *answers* on natural paragraphs, separate from the graph API checks."""

import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from concepts import cues, glossary

# isort: split
from hotpot import norm
from lab import W, digest, unique, write
from shared import words
from transfer import choose, from_shard

from grade import archive, sha

NAMES = ("independent", "linked", "route", "residual", "senses")


def selected():
    candidates = sorted(
        (hashlib.sha256(r["question"].encode()).hexdigest(), i)
        for i, r in enumerate(from_shard("unseen", ["question"]))
    )
    assert len(candidates) == 45224
    seen = {x for x, _ in candidates[:500]}
    chosen = {}
    for h, i in candidates[500:]:
        if h not in seen:
            chosen[i] = h
            seen.add(h)
            if len(chosen) == 1000:
                break
    assert len(chosen) == 1000
    return chosen


def pick(q, doc, p, terms):
    if p["parallel"]:
        return p["route"], p["route"]
    titles = doc["title"]
    names = list(map(norm, titles))
    texts = [" ".join(s) for s in doc["sentences"]]
    bodies = list(map(norm, texts))
    a = p["first"]
    indices = [i for i in range(len(titles)) if i != a]

    def allowed(i):
        return bool(words(titles[i])) and len(names[i].strip()) >= 3

    linked = [i for i in indices if allowed(i) and names[i] in bodies[a]]
    assert len(linked) == p["edges"]
    if not linked and allowed(a):
        linked = [i for i in indices if names[a] in bodies[i]]
    if not linked:
        return p["route"], p["route"]
    docs = [set(words(t + " " + b)) for t, b in zip(titles, texts, strict=True)]
    left = set(words(q)) - docs[a]
    weights = {
        w: math.log((len(docs) + 1) / (sum(w in d for d in docs) + 0.5))
        for w in sorted(left)
    }

    def meanings(s):
        return {next(iter(y)) for y in cues(s, titles[a], terms) if len(y) == 1}

    missing = meanings(q) - meanings(titles[a] + " " + texts[a])
    score = {i: sum(v for w, v in weights.items() if w in docs[i]) for i in linked}
    extra = {
        i: len(missing & meanings(titles[i] + " " + texts[i])) if missing else 0
        for i in linked
    }

    def best(sense):
        return max(
            linked,
            key=lambda i: (
                score[i] + sense * extra[i],
                i == p["route"],
                i == p["independent"],
                -i,
            ),
        )

    return best(0), best(1)


def prepare():
    positions = selected()
    terms = glossary()["focused"]
    plans = []
    jobs = defaultdict(list)
    for i, r in enumerate(from_shard("unseen", ["question", "context"])):
        if i not in positions:
            continue
        q, doc = r["question"], r["context"]
        p = choose(q, doc, 20261223 + i)
        p["residual"], p["senses"] = pick(q, doc, p, terms)
        key = str(i)
        plans.append(
            {
                "key": key,
                "question": positions[i],
                "first": p["first"],
                "parallel": p["parallel"],
                "choices": {n: p[n] for n in NAMES},
            }
        )
        for name in NAMES:
            ids = sorted((p["first"], p[name]))
            assert len(set(ids)) == 2
            paragraphs = [
                doc["title"][j] + "\n" + "".join(doc["sentences"][j])[:1200]
                for j in ids
            ]
            text = (
                "Use the supplied paragraphs only. Give the final answer as a short phrase, name, number or yes/no. "
                "No explanation. If unknown, say unknown.\n"
                + "\n\n".join(paragraphs)
                + "\nQuestion: "
                + q
                + "\nAnswer:"
            )
            jobs[name].append(
                {"key": key, "request": digest(text), "prompt": text, "limit": 32}
            )
    assert len(plans) == 1000
    write(W / "passages-plan.jsonl", plans)
    for name in NAMES:
        write(W / ("p-" + name + ".jobs"), jobs[name])
    print(
        "different requests",
        len({x["request"] for a in jobs.values() for x in a}),
        flush=True,
    )


def grade(dest):
    sys.path.insert(0, str(W / "hpcode"))
    from hotpot_evaluate_v1 import exact_match_score, f1_score

    plans = unique(W / "passages-plan.jsonl")
    positions = selected()
    assert {int(k): r["question"] for k, r in plans.items()} == positions
    requests = json.loads((W / "natural-inputs.json").read_text())
    jobs = {a: unique(W / ("p-" + a + ".jobs")) for a in NAMES}
    for a in NAMES:
        assert requests["p-" + a] == sha(W / ("p-" + a + ".jobs"))
        assert set(jobs[a]) == set(plans)
    answers = unique(W / "natural-pred.jsonl")
    assert set(answers) == {r["request"] for ls in jobs.values() for r in ls.values()}
    assert all(
        not x.get("error") and x["key"] == x["request"] for x in answers.values()
    )
    result = []
    for i, r in enumerate(
        from_shard("unseen", ["context", "supporting_facts", "answer", "type"])
    ):
        key = str(i)
        if key not in plans:
            continue
        pl = plans[key]
        required = set(r["supporting_facts"]["title"])
        titles = r["context"]["title"]
        outcomes = {}
        for name in NAMES:
            selection = {titles[pl["first"]], titles[pl["choices"][name]]}
            req = jobs[name][key]["request"]
            res = answers[req]
            pred = res["prediction"]
            outcomes[name] = {
                "em": int(exact_match_score(pred, r["answer"])),
                "f1": f1_score(pred, r["answer"])[0],
                "coverage": required <= selection,
                "tokens": res["usage"]["total_tokens"],
                "request": req,
                "response": digest(pred),
                "finish": res["finish"],
            }
        result.append(
            {
                "key": key,
                "group": r["type"],
                "question": pl["question"],
                "parallel": pl["parallel"],
                "out": outcomes,
            }
        )
    assert len(result) == 1000
    archive(dest, "passages", result)
    for name in NAMES:
        print(
            name,
            [
                sum(r["out"][name][k] for r in result)
                for k in ("em", "f1", "coverage", "tokens")
            ],
        )


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("unknown mode")
