"""Use only frozen questions, passage pairs and sentence markers to vary the answer instructions."""

import json
import sys

from measure import HERE, W, OUT, byid, sha, predictset, digest, base
from reading import (
    SIMPLE,
    START,
    inputs,
    sample,
    fingerprint,
    hp,
    prompt,
    support,
    score_frozen,
)

TAG = "form"
NEW = ("short_list", "copy_list", "signal")


def variants(previous):
    assert len(previous) == 3600
    for identifier in previous:
        if not identifier.endswith(".old"):
            continue
        k = identifier.removesuffix(".old")
        original, exact, marked = [previous[f"{k}.{a}"] for a in SIMPLE]
        for x in (original, exact, marked):
            assert digest(x["prompt"]) == x["request"] and x["limit"] == 32
        first, plain = original["prompt"].split("\n", 1)
        assert exact["prompt"] == START + plain
        notes = marked["prompt"].removeprefix(START)
        assert notes.replace("★", "") == plain and notes != plain
        assert first.count(" or yes/no") == START.count(", or say yes or no") == 1
        edits = [
            first.replace(" or yes/no", "") + "\n" + plain,
            START.replace(", or say yes or no", "") + plain,
            first + "\n" + notes,
        ]
        for a, text in zip(NEW, edits, strict=True):
            yield dict(key=f"{k}.{a}", request=digest(text), prompt=text, limit=32)


def prepare():
    original = W / "extract.jobs"
    assert (
        sha(original)
        == json.loads((HERE / "reading-lock.json").read_bytes())[original.name]
    )
    before = byid(original)
    requests = {v["request"] for v in before.values()}
    path = W / (TAG + ".jobs")
    with path.open("x") as out:
        for job in variants(before):
            assert job["request"] not in requests
            requests.add(job["request"])
            print(json.dumps(job, ensure_ascii=False), file=out)
    assert len(requests) == 7200
    lock = HERE / "form-lock.json"
    if lock.exists():
        assert json.loads(lock.read_bytes()) == {path.name: sha(path)}
    print(path.name, sha(path))


def grade():
    before, prior = predictset("extract", ["extract"])
    now, additional = predictset(TAG, [TAG])
    path = W / (TAG + ".jobs")
    assert json.loads((HERE / "form-lock.json").read_bytes()) == {path.name: sha(path)}
    assert {v["key"]: v for v in variants(before["extract"])} == now[TAG]
    assert len(prior) == len(additional) == 3600 and not set(prior) & set(additional)
    previous = byid(OUT / "extraction.jsonl.gz")
    predictions = prior | additional
    jobs = before["extract"] | now[TAG]
    rows, guesses = {}, {}
    modes = (*SIMPLE, *NEW)
    for k, question, doc, ids in inputs():
        assert jobs[k + ".old"]["prompt"] == prompt(question, doc, ids)
        data, answers = {}, {}
        for a in modes:
            request = jobs[f"{k}.{a}"]["request"]
            pred = predictions[request]
            answer = pred["prediction"]
            pointer = support(question, doc, ids, answer)[0]
            clean = hp.normalize_answer(answer)
            data[a] = base(pred) | dict(
                count=len(pointer),
                words=len(answer.split()),
                binary=clean in ("yes", "no"),
                unknown=clean in ("", "unknown", "noanswer"),
            )
            answers[a] = (answer, pointer)
            if a in SIMPLE:
                prev = previous[k]["out"][a]
                assert all(
                    data[a][f] == prev[f]
                    for f in ("request", "response", "tokens", "count", "finish")
                )
        rows[k] = dict(key=k, question=fingerprint(question), out=data)
        guesses[k] = answers
    score_frozen(rows, guesses, sample(), modes, TAG, forms=True)


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade}[sys.argv[1]]()
