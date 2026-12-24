"""Rebuild a local speaker index without any dataset-supplied observations."""

import json
import re
import sys

import ijson
from measure import W, HERE, UP, digest, byid, sha, predictset, base, archive
from statements import owner
from speakers import hint, MiniLM, Pair

BATCH = "turns"
INDEX = "turn-index"
ARMS = ("own", "wide", "date", "brief", "linked", "joined", "merged", "computed")
TEN = ("ten_plain", "ten_date", "ten_merged", "ten_computed")
LEAD = (
    "Use only the dated dialogue. Resolve relative dates from the speakers’ dates. "
    "Answer in a short phrase or comma-separated list, no explanation. "
    'If evidence is insufficient answer "Not mentioned".\n'
)
INSTRUCTION = (
    "Write a single brief third-person note about the named speaker from this one message. "
    "Keep explicit personal facts, plans, names and dates. Do not turn a question or a fact "
    "about the other person into the speaker's fact. If there is no personal fact, write NONE. "
    "Output just one note or NONE.\n"
)


def conversations():
    hashes = json.loads((UP / "breadth/results/inputs.json").read_bytes())
    for name in ("locomo10.json", "model.onnx", "tokenizer.json"):
        assert sha(W / name) == hashes[name]
    # No projection of questions, labels, published observations or summaries.
    with (W / "locomo10.json").open("rb") as f:
        for i, conversation in enumerate(ijson.items(f, "item.conversation")):
            roles = [conversation["speaker_a"], conversation["speaker_b"]]
            cells = []
            for section, items in conversation.items():
                if not re.fullmatch(r"session_\d+", section):
                    continue
                stamp = conversation[section + "_date_time"]
                for t in items:
                    speaker = t["speaker"]
                    assert speaker in roles
                    utterance = t["text"] + " " + t.get("blip_caption", "")
                    local = speaker + ": " + utterance
                    text = (
                        INSTRUCTION
                        + "Date: "
                        + stamp
                        + "\nSpeaker: "
                        + speaker
                        + "\nMessage: "
                        + utterance
                        + "\nNote:"
                    )
                    cells.append(
                        dict(
                            key=f"{i}.{len(cells)}",
                            origin=t["dia_id"],
                            speaker=speaker,
                            when=stamp,
                            clean=local,
                            full=stamp + " " + local,
                            request=digest(text),
                            prompt=text,
                        )
                    )
            assert len({c["origin"] for c in cells}) == len(cells) > 10
            yield i, roles, cells
    assert i == 9


def check(tag, files):
    observed = {f.name: sha(f) for f in files}
    path = HERE / (tag + "-lock.json")
    if path.exists():
        assert json.loads(path.read_bytes()) == observed
    print("input", tag, observed, flush=True)


def submit(out, k, text, limit, **fields):
    item = dict(key=k, prompt=text, request=digest(text), limit=limit, **fields)
    print(json.dumps(item, ensure_ascii=False, separators=(",", ":")), file=out)


def index():
    dest = W / (INDEX + ".jobs")
    with dest.open("x") as stream:
        for _, _, cells in conversations():
            for cell in cells:
                submit(stream, cell["key"], cell["prompt"], 60)
    assert len(byid(dest)) == 5882
    check(INDEX, [dest])


def rewrite(note, cell):
    # Index text is an untrusted hint. It never replaces the source.
    if note["finish"] == "length":
        return "limit", cell["clean"]
    answer = " ".join(note["prediction"].strip().split())
    if not answer or re.fullmatch(
        r"(?i)[\"'*\s]*(none|n/a|no personal fact(?:s)?)[\"'*.\s]*", answer
    ):
        return "none", cell["clean"]
    return "note", cell["speaker"] + ": " + answer


def material():
    path = W / (INDEX + ".jobs")
    check(INDEX, [path])
    data, answers = predictset(INDEX, [INDEX])
    for i, names, cells in conversations():
        for item in cells:
            job = data[INDEX][item["key"]]
            assert job["prompt"] == item["prompt"] and job["request"] == item["request"]
            note = answers[item["request"]]
            mode, brief = rewrite(note, item)
            item["mode"] = mode
            item["brief"] = brief
            item["card"] = item["when"] + " " + brief
        yield i, names, cells


def answer_index():
    result = []
    _, answers = predictset(INDEX, [INDEX])
    for i, _, cells in material():
        for entry in cells:
            answer = answers[entry["request"]]
            text = answer["prediction"]
            source = entry["clean"].split(": ", 1)[1]
            result.append(
                dict(
                    key=entry["key"],
                    episode=i,
                    origin=digest(entry["full"]),
                    kind=entry["mode"],
                    shown=digest(entry["card"]),
                    source_chars=len(source),
                    reply_chars=len(text),
                    added_digits=bool(
                        set(re.findall(r"\d+", text))
                        - set(re.findall(r"\d+", entry["full"]))
                    ),
                    **base(answer),
                )
            )
    assert len(result) == 5882
    archive(INDEX, result)


def queries():
    # Parse only the literal question field, grouped by episode.
    with (W / "locomo10.json").open("rb") as f:
        for location, event, value in ijson.parse(f):
            if event == "start_array" and location == "item.qa":
                items = []
            if event == "string" and location == "item.qa.item.question":
                items.append(value)
            if event == "end_array" and location == "item.qa":
                yield items


def prepare(batch=BATCH):
    from contextlib import ExitStack
    import numpy as np

    arms = TEN if batch == "ten" else ARMS
    locations = [W / (a + ".jobs") for a in arms]
    if batch == "ten":
        check(BATCH, [W / (a + ".jobs") for a in ARMS])
        fixed = {
            a: byid(W / (a + ".jobs"))
            for a in ("wide", "own", "merged", "computed", "date")
        }
    model = MiniLM(W)
    rust = Pair()
    prior = byid(W / "hybrid.jobs")
    n = 0
    with ExitStack() as stack:
        outs = {
            a: stack.enter_context(p.open("x"))
            for a, p in zip(arms, locations, strict=True)
        }
        for (i, names, cells), qs in zip(material(), queries(), strict=True):
            vectors = np.asarray([model.embed(q) for q in qs])

            def ranks(kind, body):
                lex = rust.rank([x[kind] for x in cells], qs, len(cells))
                sem = vectors @ np.asarray([model.embed(x[body]) for x in cells]).T
                return [
                    (row[1], np.argsort(-sem[j], kind="stable").tolist())
                    for j, row in enumerate(lex)
                ]

            raw = ranks("full", "clean")
            other = ranks("card", "brief")
            for j, q in enumerate(qs):
                key = f"loco.{i}.{j}"
                person = owner(q, names)

                def top(pools, who):
                    scores = {}
                    for ids in pools:
                        order = [
                            k for k in ids if not who or cells[k]["speaker"] == who
                        ][:35]
                        for r, k in enumerate(order):
                            scores[k] = scores.get(k, 0) + 1 / (10 + r)
                    return sorted(scores, key=lambda k: -scores[k])[:10]

                plain = top(raw[j], person)
                brief = top(other[j], person)
                both = top(raw[j] + other[j], person)
                assert all(len(v) == 10 for v in (plain, brief, both))

                def request(arm, selection):
                    selected = sorted(selection)
                    origins = [cells[k]["origin"] for k in selected]
                    lines = []
                    indexed = []
                    for k in selected:
                        cell = cells[k]
                        line = cell["full"]
                        if arm in ("date", "computed"):
                            line += hint(line, cell["when"])
                        lines.append(line)
                        indexed.append(cell["card"])
                    text = "\n".join(lines)
                    if arm in ("brief", "joined"):
                        body = "Conversation notes:\n" + "\n".join(indexed)
                        if arm == "joined":
                            body += "\nReferenced dialogue:\n" + text
                        text = body
                    return LEAD + text + "\nQuestion: " + q + "\nAnswer:", origins

                check_q, refs = request("own", top(raw[j], None)[:5])
                assert digest(check_q) == prior[key]["request"] and sorted(
                    refs
                ) == sorted(prior[key]["refs"])
                for a in arms:
                    mode = a.removeprefix("ten_")
                    ids = (
                        brief
                        if a in ("brief", "linked", "joined")
                        else both
                        if mode in ("merged", "computed")
                        else plain
                    )
                    text, refs = request(
                        mode, ids[: 10 if batch == "ten" or a == "wide" else 5]
                    )
                    if batch == "ten":
                        if mode == "plain":
                            assert digest(text) == fixed["wide"][key]["request"]
                        short, subset = request(mode, ids[:5])
                        prior_key = mode if mode != "plain" else "own"
                        assert digest(short) == fixed[prior_key][key][
                            "request"
                        ] and set(subset) <= set(refs)
                    read = refs
                    if a == "brief":
                        read = [
                            cells[k]["origin"]
                            for k in sorted(ids[:5])
                            if cells[k]["mode"] != "note"
                        ]
                    submit(
                        outs[a],
                        key,
                        text,
                        48,
                        refs=refs,
                        read=read,
                        scoped=person is not None,
                    )
                n += 1
            print(i, n, flush=True)
    rust.close()
    assert n == 1986
    check(batch, locations)


def grade(batch=BATCH):
    from measure import dialogue

    arms = TEN if batch == "ten" else ARMS
    check(batch, [W / (a + ".jobs") for a in arms])
    if batch == BATCH:
        answer_index()
    dialogue(batch)


if __name__ == "__main__":
    {
        "index": index,
        "prepare": prepare,
        "grade": grade,
        "prepare_ten": lambda: prepare("ten"),
        "grade_ten": lambda: grade("ten"),
    }[sys.argv[1]]()
