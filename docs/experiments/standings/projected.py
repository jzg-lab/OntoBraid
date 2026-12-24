"""Generate all adaptive-window answers and verify visible evidence after prediction."""

import json
import sys
from collections import defaultdict

import ijson
from allocate import allocate
from delivered import select
from dual import CUE
from measure import OUT, W, archive, base, byid, digest, predictset
from sessions import FILES, context, representations

TAGS = ("small", "medium")
BATCH = "projected"


def render(history, dates, top, shown):
    blocks = []
    for i in sorted(top):
        lines = [dates[i]]
        for (s, j), snippet in sorted(shown.items()):
            if s != i:
                continue
            t = history[s][j]
            origin = t["content"]
            assert snippet and snippet in origin
            line = t["role"].capitalize() + ": "
            line += (
                ("" if origin.startswith(snippet) else "…")
                + snippet
                + ("" if origin.endswith(snippet) else "…")
            )
            lines.append(line)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def plan():
    with (
        (W / (BATCH + ".jobs")).open("x") as jobs,
        (W / (BATCH + ".private")).open("x") as refs,
    ):
        for tag in TAGS:
            prior = byid(W / (tag + "-qa.jobs"))
            ranks = byid(W / (tag + "-ranks.private"))
            with (W / FILES[tag]).open("rb") as f:
                for index, row in enumerate(ijson.items(f, "item")):
                    k = str(index)
                    key = tag + "." + k
                    top = ranks[k]["ranks"]["mixed"][:5]
                    dates = row["haystack_dates"]
                    history = [
                        [dict(role=t["role"], content=t["content"]) for t in h]
                        for h in row["haystack_sessions"]
                    ]
                    q = row["question"]
                    w = representations(q, history)[3]
                    actual = {}
                    adaptive = {}
                    _, budget = select(w, history, top, "actual", actual)
                    _, debit = allocate(
                        history, w, top, bool(CUE.search(q)), budget, adaptive
                    )
                    assert 0 < debit <= budget and len(top) == 5
                    assert budget == sum(map(len, actual.values())) and debit == sum(
                        map(len, adaptive.values())
                    )
                    prompt = prior[k]["prompt"]
                    original = context(q, w, dates, history, top)
                    assert prompt.count(original) == 1 and prompt.endswith(
                        "\nQuestion: " + q + "\nAnswer:"
                    )
                    assert digest(prompt) == prior[k]["request"]
                    body = render(history, dates, top, adaptive)
                    text = prompt.replace(original, body, 1)
                    req = digest(text)
                    assert req != prior[k]["request"]
                    job = dict(key=key, request=req, prompt=text, limit=96)

                    def positions(shown):
                        return [
                            [s, j, len(part), part == history[s][j]["content"]]
                            for (s, j), part in sorted(shown.items())
                        ]

                    record = dict(
                        key=key,
                        request=req,
                        previous=prior[k]["request"],
                        actual=positions(actual),
                        adaptive=positions(adaptive),
                    )
                    print(json.dumps(job, ensure_ascii=False), file=jobs)
                    print(json.dumps(record), file=refs)
                assert index == 499
            print(tag, index + 1, flush=True)


def assess(sequence, targets):
    seen = {(s, j): full for s, j, size, full in sequence}
    assert len(seen) == len(sequence)
    return {
        "some": all(any((s, j) in seen for j in js) for s, js in targets.items()),
        "intact": all(any(seen.get((s, j)) for j in js) for s, js in targets.items()),
    }


def grade():
    jobs, answers = predictset(BATCH, [BATCH])
    refs = byid(W / (BATCH + ".private"))
    assert jobs[BATCH].keys() == refs.keys() and len(refs) == 1000
    output = []
    for tag in TAGS:
        before = byid(OUT / ("answer-" + tag + "-qa.jsonl.gz"))
        actual = byid(OUT / ("delivered-" + tag + ".jsonl.gz"))
        adaptive = byid(OUT / ("adaptive-" + tag + ".jsonl.gz"))
        with (W / FILES[tag]).open("rb") as f:
            for index, r in enumerate(ijson.items(f, "item")):
                k = str(index)
                key = tag + "." + k
                meta = refs[key]
                assert meta["previous"] == before[k]["request"]
                assert meta["request"] == jobs[BATCH][key]["request"]
                answer = base(answers[meta["request"]])
                out = dict(
                    key=key, previous=before[k]["response"], grade=None, **answer
                )
                groups = {"user": defaultdict(list), "assistant": defaultdict(list)}
                if "_abs" not in r["question_id"]:
                    for s, h in enumerate(r["haystack_sessions"]):
                        if r["haystack_session_ids"][s] in r["answer_session_ids"]:
                            for j, t in enumerate(h):
                                if t.get("has_answer"):
                                    groups[t["role"]][s].append(j)
                assert bool(groups["user"]) == (k in actual)
                for arm in ("actual", "adaptive"):
                    seq = meta[arm]
                    counts = {"user": 0, "assistant": 0}
                    for i, j, n, whole in seq:
                        msg = r["haystack_sessions"][i][j]
                        assert 0 < n <= len(msg["content"]) and whole == (
                            n == len(msg["content"])
                        )
                        counts[msg["role"]] += n
                    out[arm] = dict(chars=counts)
                    for role, targets in groups.items():
                        out[arm][role] = assess(seq, targets) if targets else None
                    if k in actual:
                        view = (actual if arm == "actual" else adaptive)[k]["views"][
                            arm
                        ]
                        assert view == out[arm]["user"] | dict(
                            chars=sum(counts.values())
                        )
                output.append(out)
    assert len(output) == 1000
    archive(BATCH, output)
    print("scoring withheld", len(output))


if __name__ == "__main__":
    {"plan": plan, "grade": grade}[sys.argv[1]]()
