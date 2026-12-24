"""Control for a preference for a fixed choice position. Preserve original option wording."""

from collections import Counter
import json
import re
import sys
from measure import W, OUT, byid, base, predictset, scores, digest, archive

ALPHABET = "ABCD"
ARMS = ("letter", "balanced")
ROTATIONS = (1, 2, 3)


def variants(item):
    labels = item["labels"]
    assert list(labels) == list(ALPHABET)
    assert all(v[0] == k and v[1] in ".)" for k, v in labels.items())
    original = "\n".join(labels.values()) + "\nChoice:"
    before = item["prompt"].removesuffix(original)
    assert item["prompt"] == before + original
    for i in ROTATIONS:
        mapping = dict(zip(ALPHABET, ALPHABET[i:] + ALPHABET[:i], strict=True))
        moved = "\n".join(a + labels[b][1:] for a, b in mapping.items())
        text = before + moved + "\nChoice:"
        yield dict(
            key=item["key"] + "." + str(i),
            prompt=text,
            request=digest(text),
            limit=item["limit"],
            mapping=mapping,
        )


def prepare():
    with (W / "rotate.jobs").open("x") as f:
        for a in ARMS:
            for t in byid(W / (a + ".jobs")).values():
                for v in variants(t):
                    print(
                        json.dumps(
                            v | dict(key=a + "." + v["key"]), ensure_ascii=False
                        ),
                        file=f,
                    )
    print("new jobs", len(byid(W / "rotate.jobs")))


def select(text):
    v = text.strip()
    if not re.match(r"^[A-D](?:[.):]|$)", v):
        return None
    if set(re.findall(r"\b([A-D])[.):]", v)) - {v[0]}:
        return None
    return v[0]


def vote(items):
    counts = Counter(x for x in items if x is not None)
    if not counts:
        return None
    winners = {k for k, n in counts.items() if n == max(counts.values())}
    if len(winners) == 1:
        return next(iter(winners))
    return items[0] if items[0] in winners else None


def grade():
    new, raw = predictset("rotate", ["rotate"])
    old, previous = predictset("mystery", ["verbatim", *ARMS])
    before = byid(OUT / "mystery.jsonl.gz")
    check = scores("Long_Range_Understanding")
    result = []
    for k in before:
        out = {}
        for a in ARMS:
            origin = old[a][k]
            first = previous[origin["request"]]
            assert digest(first["prediction"]) == before[k]["out"][a]["response"]
            replies = [first]
            labels = [dict(zip(ALPHABET, ALPHABET, strict=True))]
            for t in variants(origin):
                key = a + "." + t["key"]
                assert t | {"key": key} == new["rotate"][key]
                replies.append(raw[t["request"]])
                labels.append(t["mapping"])
            order = [select(r["prediction"]) for r in replies]
            choices = [mapping.get(x) for x, mapping in zip(order, labels, strict=True)]
            picked = vote(choices)

            def value(idx):
                text = origin["labels"].get(idx, "")
                _, h, valid = check(k, text, "exact_match")
                assert h == before[k]["question"] and (idx or not valid)
                return int(valid)

            hits = list(map(value, choices))
            # Expose only agreement and numeric outcomes, never the chosen code or text.
            out[a] = dict(
                trial=[
                    base(r) | dict(valid=x is not None, hit=y)
                    for r, x, y in zip(replies, choices, hits, strict=True)
                ],
                steady=len(set(choices)) == 1 and choices[0] is not None,
                fixed=len(set(order)) == 1 and order[0] is not None,
                majority=dict(valid=picked is not None, hit=value(picked)),
            )
        result.append(dict(key=k, out=out))
    assert len(result) == 71
    archive("rotate", result)
    for a in ARMS:
        cases = [r["out"][a] for r in result]
        print(
            a,
            [sum(r["trial"][i]["hit"] for r in cases) for i in range(4)],
            "vote",
            sum(r["majority"]["hit"] for r in cases),
            "steady",
            sum(r["steady"] for r in cases),
            "fixed",
            sum(r["fixed"] for r in cases),
        )


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade}[sys.argv[1]]()
