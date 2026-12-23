"""Independent questions from the third fixed slice. Two prompt variants and their combination."""

import json
import sys
from measure import HERE, W, sha, predictset, digest, base, byid
from reading import (
    inputs,
    sample,
    fingerprint,
    hp,
    prompt,
    support,
    score_frozen,
    prepare as generate,
)

TAG = "repeat"
ARMS = ("old", "short_list", "signal", "together")
DEST = W / "repeat.jobs"
LOCK = HERE / "repeat-lock.json"


def variants(original, marked):
    lead, plain = original.split("\n", 1)
    assert lead.count(" or yes/no") == 1
    assert marked != plain and marked.replace("★", "") == plain
    alt = lead.replace(" or yes/no", "")
    return [original, alt + "\n" + plain, lead + "\n" + marked, alt + "\n" + marked]


def prepare():
    generate(repeat=True)
    records = byid(DEST)
    assert len(records) == len({v["request"] for v in records.values()}) == 4800
    assert not set(sample(1200)) & set(sample(2400))
    if LOCK.exists():
        assert json.loads(LOCK.read_bytes()) == {DEST.name: sha(DEST)}


def grade():
    assert json.loads(LOCK.read_bytes()) == {DEST.name: sha(DEST)}
    jobs, predictions = predictset(TAG, [TAG])
    assert len(predictions) == 4800
    records = jobs[TAG]
    rows, guesses = {}, {}
    for k, q, doc, ids in inputs(2400):
        plain = prompt(q, doc, ids)
        marked = records[k + ".signal"]["prompt"].split("\n", 1)[1]
        data, selected = {}, {}
        for a, text in zip(ARMS, variants(plain, marked), strict=True):
            job = records[k + "." + a]
            assert job["request"] == digest(text) and job["limit"] == 32
            pred = predictions[job["request"]]
            answer = pred["prediction"]
            pointer = support(q, doc, ids, answer)[0]
            data[a] = base(pred) | dict(
                count=len(pointer), binary=hp.normalize_answer(answer) in ("yes", "no")
            )
            selected[a] = (answer, pointer)
        rows[k] = dict(key=k, question=fingerprint(q), out=data)
        guesses[k] = selected
    score_frozen(rows, guesses, sample(2400), ARMS, TAG, forms=True)


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade}[sys.argv[1]]()
