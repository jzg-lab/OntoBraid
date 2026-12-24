"""Role-aware local context and transparent calendar hints. No QA categories or annotation fields."""

import calendar
import json
import re
import sys
from datetime import datetime, timedelta

import numpy as np
from dialogue import W, Pair, digest, rows
from measure import base, predictset

sys.path.insert(1, str(W / "host/docs/experiments/benchmark/official"))
from recall import MiniLM

ARMS = ("attribution", "speakers", "calendar")
SHORT = (
    "Use only these conversations. Check who said or did the thing asked about. "
    "Do not switch the two people. If unsupported, say Not mentioned. "
    "Answer with a short phrase or comma-separated list. No explanation.\n"
)
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
DAYS = [d.lower() for d in calendar.day_name]
TIME = re.compile(
    r"\b(today|yesterday|tomorrow|(?:last|next) (?:year|month|"
    + "|".join(DAYS)
    + r")|(?:\d{1,2}|"
    + "|".join(NUMBERS[1:])
    + r") (?:days?|weeks?|years?) ago)\b",
    re.I,
)


def convert(t, when):
    x = t.casefold()
    if x in ("today", "yesterday", "tomorrow"):
        offset = {"today": 0, "yesterday": -1, "tomorrow": 1}[x]
    elif x.startswith(("last ", "next ")):
        sign = 1 if x.startswith("next") else -1
        period = x.split()[1]
        if period == "year":
            return str(when.year + sign)
        if period == "month":
            y, m = divmod(when.year * 12 + when.month - 1 + sign, 12)
            return calendar.month_name[m + 1] + " " + str(y)
        offset = sign * ((sign * (DAYS.index(period) - when.weekday())) % 7 or 7)
    else:
        n, unit, _ = x.split()
        n = int(n) if n.isdigit() else NUMBERS.index(n)
        if unit.startswith("year"):
            return str(when.year - n)
        offset = -n * (7 if unit.startswith("week") else 1)
    dt = when + timedelta(days=offset)
    return f"{dt.day} {dt.strftime('%B')}, {dt.year}"


def hint(text, stamp):
    items = []
    for found in TIME.finditer(text):
        when = datetime.strptime(stamp.split(" on ")[-1], "%d %B, %Y").date()
        items.append(found[0] + " = " + convert(found[0], when))
    return " [Calendar: " + ", ".join(dict.fromkeys(items)) + "]" if items else ""


def reviewer(p, candidate):
    evidence = p.split("\n", 1)[1].removesuffix("\nAnswer:")
    return (
        "Does the dialogue support the proposed answer for the named person and the question? "
        "Reject a fact about a different person. Respond Yes or No only.\n"
        + evidence
        + "\nProposed answer: "
        + candidate
        + "\nSupported?"
    )


def generate():
    prior, first = predictset("dialogues", ["direct", "hybrid", "nearby", "dated"])
    books = json.loads((W / "locomo10.json").read_text())
    vec = MiniLM(W).embed
    rust = Pair()
    files = {a: (W / (a + ".jobs")).open("x") for a in (*ARMS, "opinion")}
    total = 0
    for i, ((turns, qs), d) in enumerate(zip(rows(), books, strict=True)):
        c = d["conversation"]
        names = [c["speaker_a"], c["speaker_b"]]
        ids, _, docs, clean = zip(*turns, strict=True)
        owners = {
            t["dia_id"]: t["speaker"]
            for title, lines in c.items()
            if re.fullmatch(r"session_\d+", title)
            for t in lines
        }
        assert set(owners) == set(ids) and set(owners.values()) == set(names)
        sem = np.array([vec(q) for q in qs]) @ np.array([vec(s) for s in clean]).T
        lex = rust.rank(docs, qs, len(docs))
        for j, q in enumerate(qs):
            key = f"loco.{i}.{j}"
            old = prior["nearby"][key]
            original = old["prompt"]
            assert original.endswith("\nQuestion: " + q + "\nAnswer:")

            def record(a, text, refs, limit=48, *, tag=key):
                item = dict(
                    key=tag, prompt=text, refs=refs, limit=limit, request=digest(text)
                )
                print(json.dumps(item, ensure_ascii=False), file=files[a])

            record("attribution", SHORT + original.split("\n", 1)[1], old["refs"])
            scores = np.zeros(len(docs))
            for order in [lex[j][1], np.argsort(-sem[j], kind="stable")]:
                for r, idx in enumerate(order):
                    scores[idx] += 1 / (10 + r)
            selected = []
            rank = np.argsort(-scores, kind="stable")
            for who in names:
                pick = [k for k in rank if owners[ids[k]] == who][:4]
                assert len(pick) == 4
                selected.extend(sorted(pick))
            for name in ("speakers", "calendar"):
                text = []
                for k in selected:
                    line = docs[k][:1000]
                    if name == "calendar":
                        line += hint(line, c[turns[k][1] + "_date_time"])
                    text.append(line)
                prompt = SHORT + "\n".join(text) + "\nQuestion: " + q + "\nAnswer:"
                record(name, prompt, [ids[k] for k in selected])
            candidate = first[old["request"]]["prediction"]
            if (
                "not mentioned" not in candidate.lower()
                and "no information available" not in candidate.lower()
            ):
                record("opinion", reviewer(original, candidate), old["refs"], 6)
            total += 1
        print(i, total, flush=True)
    for f in files.values():
        f.close()
    rust.close()
    assert total == 1986


def assemble():
    # Build exactly one final answer per question. Reviews modify no stored facts.
    jobs, preds = predictset("binding", [*ARMS, "opinion"])
    prior, raw = predictset("dialogues", ["direct", "hybrid", "nearby", "dated"])
    outcome = {}
    requests = {}
    for k, j in prior["nearby"].items():
        origin = raw[j["request"]]
        candidate = origin["prediction"]
        final = candidate
        details = None
        if k in jobs["opinion"]:
            check = jobs["opinion"][k]
            assert check["prompt"] == reviewer(j["prompt"], candidate)
            r = preds[check["request"]]
            match = re.fullmatch(r"(?i)(yes|no)[. !]?", r["prediction"].strip())
            verdict = "invalid" if not match else match[1].lower()
            details = base(r) | dict(verdict=verdict)
            if verdict == "no":
                final = "Not mentioned"
        else:
            assert (
                "not mentioned" in candidate.lower()
                or "no information available" in candidate.lower()
            )
        outcome[k] = (final, details)
        requests[k] = j
    assert len(outcome) == 1986
    jobs["reviewed"] = requests
    return jobs, preds, raw, outcome


if __name__ == "__main__":
    generate()
