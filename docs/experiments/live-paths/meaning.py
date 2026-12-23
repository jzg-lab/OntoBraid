"""Check if an explicit chain really explains a request for a single value."""

import re
import sys
from collections import Counter
from pathlib import Path

from concepts import cues, glossary, select

# isort: split
from facts import Fact, canonical, parse_log
from lab import W, digest, source, unique, write

from grade import archive
from intent_cases import cases
from residual import TYPES, remains


def paths(q, root, table):
    # A closed grammar only. Parse the whole name once. Preserve position
    # and multiplicity. No reordering or removing words like "and" or "was".
    match = re.fullmatch(r"(?:who|what) is (.+?)\??", canonical(q))
    if not match or not root:
        return set()
    body = match[1]
    anchor = canonical(root)
    parsed = set()

    def descend(text, rest):
        if text == anchor:
            if rest:
                parsed.add(tuple(reversed(rest)))
            return
        if len(rest) >= 4:
            return

        def consider(field, child):
            field = field.removeprefix("the ").removeprefix("current ")
            if field in table:
                descend(child, rest + [tuple(table[field])])

        for pivot in re.finditer(r" of ", text):
            consider(text[: pivot.start()], text[pivot.end() :])
        left, sep, right = text.rpartition("'s ")
        if sep:
            consider(right, left)

    descend(body, [])
    return parsed


def ordered(q, root, table, facts):
    interpretations = paths(q, root, table)
    if len(interpretations) != 1:
        return []
    node = root
    seen = []
    for step in next(iter(interpretations)):
        eligible = [f for f in facts if f.subject == node and f.attribute in step]
        if len(eligible) != 1:
            return []
        edge = eligible[0]
        seen.append(edge.serial)
        node = edge.value
    return seen


def synthetic(table):
    rows = []
    for i in range(16):
        for case in cases(i):
            q, root = case.question, case.root
            facts = [Fact(n, "", *edge) for n, edge in enumerate(case.edges)]
            blocked = remains(q, root, table)
            prior = select(root, cues(q, root, table), facts)
            choice = {
                "closed": [] if blocked else prior,
                "loose": [] if blocked - TYPES else prior,
                "ordered": ordered(q, root, table, facts),
            }
            out = {}
            for name, indices in choice.items():
                pred = facts[indices[-1]].value if indices else None
                if pred is not None:
                    result = "right" if pred == case.expected else "wrong"
                else:
                    result = "defer" if case.expected is None else "miss"
                out[name] = result
            rows.append(
                {
                    "key": f"{i}.{case.family}",
                    "family": case.family,
                    "single": case.expected is not None,
                    "out": out,
                }
            )
    for name in ("closed", "loose", "ordered"):
        print(name, Counter(r["out"][name] for r in rows))
        print("wrong", sorted({r["family"] for r in rows if r["out"][name] == "wrong"}))
    return rows


def plan():
    table = glossary()["focused"]
    evidence = unique(W / "paths-local.jsonl")
    job = unique(W / "priority.jobs")
    predictions = unique(W / "fresh-pred.jsonl")
    rows = []
    for i, block in enumerate(source()):
        facts = {f.serial: f for f in parse_log(block["context"])}
        for j, q in enumerate(block["questions"]):
            key = f"{i}.{j}"
            info = evidence[key]
            visible = [facts[e] for _, e in info["paths"]]
            ids = ordered(q, info["root"], table, visible)
            if ids:
                reply = facts[ids[-1]].value
                request, tokens = None, 0
            else:
                request = job[key]["request"]
                r = predictions[request]
                assert request == digest(job[key]["prompt"]) == r[
                    "request"
                ] and not r.get("error")
                tokens = r["usage"]["total_tokens"]
                reply = r["prediction"]
                ids = job[key]["ids"]
            rows.append(
                {
                    "key": key,
                    "request": request,
                    "tokens": tokens,
                    "answer": reply,
                    "ids": ids,
                }
            )
    assert len(rows) == 800
    write(W / "ordered-plan.jsonl", rows)
    print("direct", sum(r["request"] is None for r in rows))
    write(W / "semantics.jsonl", synthetic(table))


def grade(dest):
    planned = unique(W / "ordered-plan.jsonl")
    assert len(planned) == 800
    from audit import audited, score

    checked = []
    for key, target in audited().items():
        r = planned[key]
        reply = r.pop("answer")
        ids = r.pop("ids")
        checked.append(
            {
                **r,
                "response": digest(reply),
                "context": digest(ids),
                "count": len(ids),
                "coverage": target["status"] != "missing_edge"
                and set(target["serials"]).issubset(ids),
                **score(reply, target),
            }
        )
    print(
        "confirmed", *(sum(r[k] for r in checked) for k in ("hit", "strict", "tokens"))
    )
    archive(dest, "ordered", checked)
    archive(dest, "meaning", unique(W / "semantics.jsonl").values())


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        plan()
    elif sys.argv[1] == "grade":
        grade(Path(sys.argv[2]))
    else:
        raise ValueError("unknown mode")
