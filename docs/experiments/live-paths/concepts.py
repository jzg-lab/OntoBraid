"""Study concept-guided route selection separately from current-link validity."""

import json
import os
import random
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from prepare import HERE, job

# isort: split
from facts import FRAMES, canonical, parse_log
from lab import W, digest, source, unique, write

ARMS = ("literal", "shuffled", "priority", "focused", "length")
DIRECT = "terminal"


def normalize(s):
    return " ".join(re.findall(r"[^\W_]+", canonical(s)))


def glossary():
    labels = json.loads((HERE / "vocabulary.json").read_text())
    assert set(labels) == set(FRAMES)
    literal = {normalize(k): [k] for k in labels}
    terms = defaultdict(set)
    for predicate, aliases in labels.items():
        for phrase in aliases + [predicate]:
            terms[normalize(phrase)].add(predicate)
    flat = {key: sorted(values) for key, values in terms.items()}
    exe = Path(os.environ.get("CONCEPT_BIN", HERE.parents[2] / "target/release/bridge"))
    actual = json.loads(subprocess.check_output([exe], input=json.dumps(flat).encode()))
    assert actual == flat
    labels = sorted(labels)
    random.Random(20261223).shuffle(labels)
    perm = dict(zip(labels, labels[1:] + labels[:1], strict=True))
    shuffled = {key: sorted(perm[v] for v in values) for key, values in actual.items()}
    return {"literal": literal, "shuffled": shuffled, "focused": actual}


def cues(question, root, table):
    # Only match complete words outside the resolved name. Keep ambiguity.
    words = normalize(
        canonical(question).replace(canonical(root), " _ENTITY_ ")
    ).split()
    n = max(len(x.split()) for x in table)
    result = []
    i = 0
    while i < len(words):
        for j in range(min(len(words), i + n), i, -1):
            label = " ".join(words[i:j])
            if label in table:
                choices = frozenset(table[label])
                if choices not in result:
                    result.append(choices)
                i = j
                break
        else:
            i += 1
    return result


def select(root, choices, records):
    if not 1 <= len(choices) <= 4:
        return ()
    outgoing = defaultdict(list)
    for f in records:
        outgoing[f.subject].append(f)
    matches = set()

    def follow(node, rest, prefix):
        if not rest:
            matches.add(prefix)
            return
        for fact in outgoing[node]:
            if fact.serial in prefix:
                continue
            for i, options in enumerate(rest):
                if fact.attribute in options:
                    follow(
                        fact.value, rest[:i] + rest[i + 1 :], prefix + (fact.serial,)
                    )
                    if len(matches) > 1:
                        return

    follow(root, choices, ())
    return next(iter(matches)) if len(matches) == 1 else ()


def prepare():
    tables = glossary()
    paths = unique(W / "paths-local.jsonl")
    base = unique(W / "live.jobs")
    jobs = {a: [] for a in ARMS}
    direct = []
    notes = []
    for i, row in enumerate(source()):
        facts = {f.serial: f for f in parse_log(row["context"])}
        for j, q in enumerate(row["questions"]):
            k = f"{i}.{j}"
            prior = base[k]["ids"]
            root = paths[k]["root"]
            visible = [facts[e] for _, e in paths[k]["paths"]]
            choices = {a: cues(q, root, t) for a, t in tables.items()}
            keep = {a: list(select(root, x, visible)) for a, x in choices.items()}
            for a, ids in keep.items():
                jobs[a].append(job(k, q, a, ids or prior, facts))
            chosen = keep["focused"]
            assert len(chosen) <= len(prior)
            jobs["length"].append(
                job(k, q, "length", prior[: len(chosen)] if chosen else prior, facts)
            )
            order = list(dict.fromkeys(chosen + prior))[:8]
            jobs["priority"].append(job(k, q, "priority", order, facts))
            direct.append(
                {
                    "key": k,
                    "ids": chosen or prior,
                    "value": facts[chosen[-1]].value if chosen else None,
                }
            )
            notes.append(
                {
                    "key": k,
                    "question": digest(q),
                    "cues": len(choices["focused"]),
                    "selected": {a: len(b) for a, b in keep.items()},
                }
            )
    for arm, data in jobs.items():
        assert len(data) == 800
        write(W / (arm + ".jobs"), data)
    write(W / "terminal-local.jsonl", direct)
    write(W / "choices.jsonl", notes)
    print("glossary", len(tables["focused"]), "fields", len(FRAMES))
    print(
        "unique routes", {a: sum(n["selected"][a] > 0 for n in notes) for a in tables}
    )
    print(
        "changed requests",
        {
            a: sum(
                entry["request"] != base[entry["key"]]["request"] for entry in entries
            )
            for a, entries in jobs.items()
        },
    )


if __name__ == "__main__":
    prepare()
