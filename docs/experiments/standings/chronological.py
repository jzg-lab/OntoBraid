"""Resend only shuffled session windows, holding every visible byte within a block fixed."""

from datetime import datetime
import json
import re
import sys
from collections import Counter
from measure import byid, W, archive, base, digest, predictset

DATE = re.compile(r"(?m)^\d{4}/\d\d/\d\d \(\w{3}\) \d\d:\d\d$")
SIZES = {"small-qa": 117, "medium-qa": 114}


def chronological(text):
    matches = list(DATE.finditer(text))
    assert len(matches) == 5
    start = matches[0].start()
    end = text.index("\n\nCurrent date: ", start)
    head, tail = text[:start], text[end:]
    boundaries = [t.start() for t in matches] + [end + 2]
    items = [text[a : b - 2] for a, b in zip(boundaries, boundaries[1:])]
    assert head + "\n\n".join(items) + tail == text
    order = sorted(
        range(5), key=lambda j: datetime.strptime(matches[j][0], "%Y/%m/%d (%a) %H:%M")
    )
    result = head + "\n\n".join(items[i] for i in order) + tail
    assert Counter(text) == Counter(result)
    return result


def make():
    n = Counter()
    with (W / "chronological.jobs").open("x") as f:
        for mode in SIZES:
            for k, t in byid(W / (mode + ".jobs")).items():
                prompt = chronological(t["prompt"])
                if prompt != t["prompt"]:
                    n[mode] += 1
                    item = dict(
                        key=mode + "." + k,
                        prompt=prompt,
                        request=digest(prompt),
                        limit=t["limit"],
                    )
                    print(json.dumps(item), file=f)
    assert n == SIZES
    print(n)


def score():
    inputs, preds = predictset("chronological", ["chronological"])
    rows = []
    for mode, n in SIZES.items():
        prev, raw = predictset("answer-" + mode, [mode])
        changed = 0
        count = 0
        for k, r in prev[mode].items():
            text = chronological(r["prompt"])
            if text == r["prompt"]:
                continue
            key = mode + "." + k
            assert inputs["chronological"][key]["prompt"] == text
            before = raw[r["request"]]
            after = preds[digest(text)]
            changed += before["prediction"] != after["prediction"]
            count += 1
            rows.append(
                dict(
                    key=key,
                    group=mode,
                    previous=digest(before["prediction"]),
                    grade=None,
                    **base(after),
                )
            )
        assert n == count
        print(mode, count, changed)
    assert len(rows) == len(inputs["chronological"]) == sum(SIZES.values())
    archive("chronological", rows)


if __name__ == "__main__":
    {"make": make, "score": score}[sys.argv[1]]()
