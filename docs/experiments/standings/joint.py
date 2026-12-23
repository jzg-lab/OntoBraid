"""Vary only the rubric or comparison format on already frozen session excerpts."""

from contextlib import ExitStack
import json
import re
import sys

from measure import HERE, W, archive, base, byid, digest, predictset, sha

FILES = {"inverted": 10000, "binary": 10000, "listwise": 2000}
LOCK = HERE / "joint-lock.json"
LETTERS = "ABCDEFGHIJKLMNOPQRST"
PROMPT = (
    "Does this excerpt give specific evidence for any part of the question? "
    "Return one digit only. 2 = specific evidence, 1 = related topic only, 0 = unrelated."
)
INVERT = PROMPT.replace("2 =", "0 =").replace("0 = unrelated", "2 = unrelated")
BINARY = PROMPT.split("Return ")[0] + "Return only Yes or No."
JOINT = (
    "Which excerpts give specific evidence for any part of the question? "
    "Include each relevant fact for questions involving several events or people. "
    "Choose only excerpts that provide evidence, not just a related topic. "
    "Return the letters of all such excerpts separated by commas, or NONE. "
    "No explanation.\n"
)


def selections(reply):
    text = reply.strip().upper().removesuffix(".").strip()
    if text == "NONE":
        return []
    if not re.fullmatch(r"[A-T](?:(?:\s*,\s*|\s+)[A-T])*", text):
        return None
    ids = re.findall("[A-T]", text)
    return ids if len(ids) == len(set(ids)) else None


def single(text):
    return {"yes": 2, "no": 0}.get(text.strip().casefold().removesuffix("."))


def sources(tag):
    name = f"rank-{tag}.jobs"
    path = W / name
    assert (
        sha(path) == json.loads((HERE / f"{tag}-chunks-lock.json").read_bytes())[name]
    )
    items = byid(path)
    assert len(items) == 10000
    return items


def prompts(tag, key, src):
    blocks = []
    tail = None
    for i in range(20):
        j = f"{key}.{i}"
        orig = src[j]
        p = orig["prompt"]
        assert orig["request"] == digest(p) and orig["limit"] == 4
        lead, body = p.split("\n", 1)
        assert lead == PROMPT and body.endswith("\nRating:")
        if tag == "small":
            yield "inverted", j, INVERT + "\n" + body, 4, ""
            yield (
                "binary",
                j,
                BINARY + "\n" + body.removesuffix("Rating:") + "Answer:",
                4,
                "",
            )
        block, suffix = body.removesuffix("\nRating:").rsplit("\nQuestion date: ", 1)
        assert "\nQuestion: " in suffix and (tail is None or suffix == tail)
        tail = suffix
        blocks.append(block)
    labels = "".join(sorted(LETTERS, key=lambda x: digest([tail, x])))
    lines = [f"[{code}]\n{b}" for code, b in zip(labels, blocks, strict=True)]
    for mode, order in [("forward", lines), ("reverse", lines[::-1])]:
        p = JOINT + "\n\n".join(order) + "\nQuestion date: " + tail + "\nLetters:"
        yield "listwise", f"{tag}.{key}.{mode}", p, 64, labels


def verify():
    hashes = {}
    seen = set()
    for name, n in FILES.items():
        path = W / (name + ".jobs")
        values = byid(path)
        assert len(values) == n
        for item in values.values():
            assert (
                item["request"] == digest(item["prompt"])
                and item["request"] not in seen
            )
            seen.add(item["request"])
        hashes[path.name] = sha(path)
    if LOCK.exists():
        assert hashes == json.loads(LOCK.read_bytes())
    print(len(seen), hashes)
    return hashes


def prepare():
    with ExitStack() as stack:
        out = {k: stack.enter_context((W / (k + ".jobs")).open("x")) for k in FILES}
        for tag in ("small", "medium"):
            src = sources(tag)
            for i in range(500):
                for name, key, p, limit, labels in prompts(tag, str(i), src):
                    item = dict(
                        key=key, prompt=p, limit=limit, request=digest(p), labels=labels
                    )
                    print(json.dumps(item, ensure_ascii=False), file=out[name])
    verify()


def grade():
    assert LOCK.exists()
    verify()
    jobs, preds = predictset("polarity", ["inverted", "binary"])
    other, lists = predictset("listwise", ["listwise"])
    jobs.update(other)
    records = []
    for tag in ("small", "medium"):
        src = sources(tag)
        for i in range(500):
            row = dict(key=f"{tag}.{i}", out={})
            for name, key, p, limit, labels in prompts(tag, str(i), src):
                item = jobs[name][key]
                assert (
                    item["labels"] == labels
                    and item["limit"] == limit
                    and item["prompt"] == p
                )
                pred = (lists if name == "listwise" else preds)[item["request"]]
                reply = pred["prediction"]
                if name == "listwise":
                    ids = selections(reply)
                    picked = (
                        sorted(labels.index(x) for x in ids)
                        if ids is not None
                        else None
                    )
                    row["out"][key.split(".")[-1]] = base(pred) | dict(picked=picked)
                else:
                    if name == "inverted":
                        grade = (
                            2 - int(reply)
                            if re.fullmatch("[012]", reply.strip())
                            else None
                        )
                    else:
                        grade = single(reply)
                    row["out"].setdefault(name, []).append(
                        base(pred) | dict(grade=grade)
                    )
            records.append(row)
    assert len(records) == 1000
    archive("joint", records)


if __name__ == "__main__":
    {"prepare": prepare, "grade": grade, "verify": verify}[sys.argv[1]]()
