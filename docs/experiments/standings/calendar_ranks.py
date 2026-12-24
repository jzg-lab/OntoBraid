"""Date sensitivity of existing session candidates. Target-free until grade()."""

import json
import re
import sys
from datetime import date, datetime, timedelta


MONTHS = "january february march april may june july august september october november december".split()
WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
MONTH = "(?:" + "|".join((*MONTHS, *(s[:3] for s in MONTHS))) + ")"
NUMBER = r"(?:[1-9]\d?|" + "|".join(NUMBERS[1:]) + ")"
JOIN = r"(?:\s*,\s*|\s+)"
NAMED = re.compile(
    r"\b("
    + MONTH
    + r")\.?\s+([1-9]|[12]\d|3[01])(?:st|nd|rd|th)?(?:"
    + JOIN
    + r"((?:19|20)\d\d))?\b"
)
INVERSE = re.compile(
    r"\b([1-9]|[12]\d|3[01])(?:st|nd|rd|th)?\s+(?:of\s+)?("
    + MONTH
    + r")\.?(?:"
    + JOIN
    + r"((?:19|20)\d\d))?\b"
)
CAL = re.compile(r"\b((?:19|20)\d\d)[/-](\d{1,2})[/-](\d{1,2})\b")
SCOPE = re.compile(r"\b(last|this)\s+(week|month)\b")
LAST = re.compile(r"\blast\s+(" + "|".join(WEEKDAYS) + r")\b")
BACK = re.compile(r"\b(" + NUMBER + r")\s+(days?|weeks?)\s+ago\b")
ROLLING = re.compile(r"\b(?:last|past)\s+(" + NUMBER + r")\s+(days?|weeks?)\b")
DAYS = re.compile(r"\b(today|yesterday)\b")
DAY = timedelta(days=1)
TAGS = {"small": "long-s-mirror.json", "medium": "long-m.json"}


def between(start, end):
    return {start + timedelta(days=i) for i in range((end - start).days + 1)}


def explicit(month, day, year, anchor):
    if not month.isdigit():
        m = next(i for i, s in enumerate(MONTHS, 1) if s.startswith(month))
    else:
        m = int(month)
    for y in [int(year)] if year else range(anchor.year, anchor.year - 9, -1):
        try:
            d = date(y, m, int(day))
        except ValueError:
            continue
        if year or d <= anchor:
            return {d}
    return set()


def distance(number, unit):
    n = int(number) if number.isdigit() else NUMBERS.index(number)
    return timedelta(days=n * (7 if unit.startswith("week") else 1))


def spans(text, anchor):
    t = text.casefold()
    out = set()
    for word in DAYS.findall(t):
        out.add(anchor if word == "today" else anchor - DAY)
    for m, d, y in NAMED.findall(t):
        out.update(explicit(m, d, y, anchor))
    for d, m, y in INVERSE.findall(t):
        out.update(explicit(m, d, y, anchor))
    for y, m, d in CAL.findall(t):
        out.update(explicit(m, d, y, anchor))
    for term, unit in SCOPE.findall(t):
        if unit == "week":
            begin = anchor - timedelta(days=anchor.weekday())
            prior = begin - 7 * DAY
        else:
            begin = anchor.replace(day=1)
            prior = (begin - DAY).replace(day=1)
        out.update(
            between(prior, begin - DAY) if term == "last" else between(begin, anchor)
        )
    for day in LAST.findall(t):
        out.add(anchor - ((anchor.weekday() - WEEKDAYS.index(day)) % 7 or 7) * DAY)
    for n, u in BACK.findall(t):
        out.add(anchor - distance(n, u))
    for n, u in ROLLING.findall(t):
        out.update(between(anchor - distance(n, u) + DAY, anchor))
    return out


def reorder(n, stamps, asked, talk, event):
    original = list(range(n))
    if not asked:
        assert not talk and not event
    return dict(
        original=original,
        recent=sorted(original, key=lambda i: stamps[i], reverse=True),
        priority=sorted(original, key=lambda i: i not in talk),
        soft=sorted(original, key=lambda i: -(1 / (8 + i) + 0.02 * (i in talk))),
        both=sorted(
            original, key=lambda i: -(1 / (8 + i) + 0.02 * (i in (talk | event)))
        ),
    )


def parse(text):
    return datetime.strptime(text, "%Y/%m/%d (%a) %H:%M")


def selection(row, prior):
    from measure import digest

    question = row["question"]
    stamp = parse(row["question_date"]).date()
    asked = spans(question, stamp)
    ids = prior["ranks"]["mixed"]
    assert len(set(ids)) == len(ids) == 10
    dates = [parse(row["haystack_dates"][j]) for j in ids]
    talk = {i for i, d in enumerate(dates) if d.date() in asked}
    event = set()
    if asked:
        for i, j in enumerate(ids):
            for turn in row["haystack_sessions"][j]:
                if (
                    turn["role"] == "user"
                    and spans(turn["content"], dates[i].date()) & asked
                ):
                    event.add(i)
                    break
    ranks = reorder(len(ids), dates, asked, talk, event)
    return dict(
        key=prior["key"],
        question=digest(question),
        days=len(asked),
        talk=sorted(talk),
        event=sorted(event),
        ranks={k: [ids[i] for i in ordered] for k, ordered in ranks.items()},
    )


def plan():
    from measure import W, UP, sha
    import ijson

    hashes = json.loads((UP / "breadth/results/inputs.json").read_text())
    for tag, name in TAGS.items():
        path = W / name
        assert sha(path) == hashes[name]
        dest = W / (tag + "-calendar.private")
        with (
            path.open("rb") as src,
            (W / (tag + "-ranks.private")).open() as old,
            dest.open("x") as out,
        ):
            for i, (r, p) in enumerate(
                zip(ijson.items(src, "item"), map(json.loads, old), strict=True)
            ):
                assert p["key"] == str(i)
                print(json.dumps(selection(r, p), sort_keys=True), file=out)
        assert i == 499
        print(tag, sha(dest), flush=True)


def grade():
    from measure import HERE, W, OUT, archive, byid, sha

    frozen = json.loads((HERE / "calendar-lock.json").read_text())
    assert len(frozen) == 2 and all(sha(W / p) == h for p, h in frozen.items())
    for tag in TAGS:
        plans = byid(W / (tag + "-calendar.private"))
        base = byid(OUT / ("dual-" + tag + ".jsonl.gz"))
        assert len(base) == 500 and plans.keys() == base.keys()
        for k, r in plans.items():
            prior = base[k]
            assert r["question"] == prior["question"]
            assert r["ranks"]["original"] == prior["ranks"]["original"]
            assert all(
                sorted(v) == sorted(r["ranks"]["original"]) for v in r["ranks"].values()
            )
        archive(tag + "-calendar", list(plans.values()))


if __name__ == "__main__":
    {"plan": plan, "grade": grade}[sys.argv[1]]()
