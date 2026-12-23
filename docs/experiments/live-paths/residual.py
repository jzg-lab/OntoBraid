"""Freeze the routing decisions with no labels. Compare by replay after that."""

import gzip
import json
import sys
from pathlib import Path

from concepts import glossary, normalize

# isort: split
from facts import canonical
from lab import W, source, unique, write

from grade import archive

GRAMMAR = {
    "entity",
    "what",
    "which",
    "who",
    "whom",
    "whose",
    "when",
    "where",
    "how",
    "is",
    "are",
    "was",
    "were",
    "do",
    "does",
    "did",
    "has",
    "have",
    "had",
    "an",
    "a",
    "the",
    "to",
    "of",
    "in",
    "at",
    "by",
    "from",
    "on",
    "for",
    "as",
    "with",
    "and",
    "that",
    "this",
    "these",
    "those",
    "his",
    "her",
    "their",
    "its",
    "he",
    "she",
    "they",
    "it",
    "be",
    "been",
    "being",
    "name",
    "named",
    "called",
    "please",
    "tell",
    "me",
    "s",
    "currently",
    "current",
}
TYPES = {
    "country",
    "city",
    "place",
    "location",
    "individual",
    "institution",
    "organization",
    "person",
    "company",
    "team",
    "nation",
    "town",
    "region",
    "area",
}


def remains(question, root, table):
    terms = normalize(
        canonical(question).replace(canonical(root), " _ENTITY_ ")
    ).split()
    max_words = max(len(k.split()) for k in table)
    i = 0
    unknown = []
    while i < len(terms):
        for j in range(min(len(terms), i + max_words), i, -1):
            if " ".join(terms[i:j]) in table:
                i = j
                break
        else:
            if terms[i] not in GRAMMAR:
                unknown.append(terms[i])
            i += 1
    return set(unknown)


def route():
    paths = unique(W / "paths-local.jsonl")
    decisions = unique(W / "choices.jsonl")
    table = glossary()["focused"]
    plan = []
    for i, block in enumerate(source()):
        for j, q in enumerate(block["questions"]):
            k = f"{i}.{j}"
            unused = remains(q, paths[k]["root"], table)
            count = decisions[k]["selected"]["focused"]
            plan.append(
                {
                    "key": k,
                    "unused": len(unused),
                    "terms": len(unused - TYPES),
                    "closed": bool(count and not unused),
                    "loose": bool(count and not (unused - TYPES)),
                }
            )
    assert len(plan) == 800
    write(W / "residual-plan.jsonl", plan)


def score(dest):
    plan = unique(W / "residual-plan.jsonl")
    assert len(plan) == 800
    with gzip.open(dest / "questions.jsonl.gz") as stream:
        answers = list(map(json.loads, stream))
    assert set(plan) == {r["key"] for r in answers}
    archive(dest, "residual", plan.values())
    for kind in ("closed", "loose"):
        for use in ("terminal", "focused"):
            for label, keep in [
                ("all", answers),
                (
                    "others",
                    [r for r in answers if int(r["key"].split(".")[0]) not in (0, 4)],
                ),
            ]:
                chosen = [
                    r["out"][use if plan[r["key"]][kind] else "priority"] for r in keep
                ]
                gains = [
                    x["hit"] - r["out"]["live"]["hit"]
                    for x, r in zip(chosen, keep, strict=True)
                ]
                print(
                    kind,
                    use,
                    label,
                    "trigger",
                    sum(plan[r["key"]][kind] for r in keep),
                    "hits strict tokens",
                    *[sum(x[k] for x in chosen) for k in ("hit", "strict", "tokens")],
                    "delta",
                    gains.count(1),
                    gains.count(-1),
                )


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        route()
    elif sys.argv[1] == "grade":
        score(Path(sys.argv[2]))
    else:
        raise ValueError("unknown mode")
