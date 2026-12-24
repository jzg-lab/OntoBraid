"""A same-budget exhibit on delivery. No new reading, answer scores or changes to retrieval."""

import collections
import json
import sys

import ijson
from allocate import allocate
from delivered import select
from dual import CUE
from measure import HERE, W, OUT, UP, archive, byid, digest, sha
from projected import TAGS, render, assess
from sessions import FILES, context, representations, snippet, terms

ARMS = ("two", "both", "cap")
PLAN = W / "retention.private"
LOCK = HERE / "retention-lock.json"


def protect(history, w, top, asks, budget, original, adaptive, mode):
    assert mode in ARMS
    if mode != "both" and asks:
        return adaptive
    units = []
    for i in top:
        pairs = []
        h = history[i]
        for j, t in enumerate(h):
            if t["role"] != "user":
                continue
            user = t["content"]
            reply = (
                h[j + 1]["content"]
                if j + 1 < len(h) and h[j + 1]["role"] == "assistant"
                else ""
            )

            def overlap(text):
                return sum(w.get(k, 0) for k in sorted(set(terms(text))))

            pairs.append((overlap(user) + 0.28 * overlap(reply), j, user, reply))
        for rank, (value, j, user, reply) in enumerate(sorted(pairs, reverse=True)[:5]):
            if user:
                units.append((i, j, rank, value, user, False))
            if reply and rank < (5 if asks and mode == "both" else 2):
                units.append((i, j + 1, rank, value, reply, True))
    amounts = [
        min(len(s), 48 if assistant or mode == "both" else 84)
        for _, _, _, _, s, assistant in units
    ]
    left = budget - sum(amounts)
    if left < 0:
        return original

    def cost(k):
        _, _, rank, value, text, assistant = units[k]
        factor = 1.5 if assistant and not asks else 1.0
        residual = len(text) - amounts[k]
        return (
            int(asks and not assistant),
            factor * (1 + rank / 4) * (residual + 30) ** 0.80 / (1 + value),
        )

    for k in sorted(range(len(units)), key=cost):
        s, assistant = units[k][4:]
        if assistant and mode == "cap":
            continue
        extra = min(left, len(s) - amounts[k])
        amounts[k] += extra
        left -= extra
        if not left:
            break
    shown = {}
    for (i, j, _, _, s, _), n in zip(units, amounts, strict=True):
        assert (i, j) not in shown and n >= 1
        excerpt = snippet(s, w, n) if n >= 2 else s
        assert excerpt and excerpt in s and len(excerpt) <= n
        shown[i, j] = excerpt
    assert set(original) <= set(shown)
    return shown


def plan():
    before = byid(W / "projected.private")
    prior = byid(W / "projected.jobs")
    expected = json.loads((HERE / "followup-lock.json").read_bytes())
    for name in ("projected.jobs", "projected.private"):
        assert expected[name] == sha(W / name)
    source = json.loads((UP / "breadth/results/inputs.json").read_bytes())
    with PLAN.open("x") as stream:
        for tag in TAGS:
            path = W / FILES[tag]
            assert sha(path) == source[path.name]
            first = byid(W / (tag + "-qa.jobs"))
            ranks = byid(W / (tag + "-ranks.private"))
            with path.open("rb") as f:
                for index, r in enumerate(ijson.items(f, "item")):
                    k = str(index)
                    key = tag + "." + k
                    history = [
                        [dict(role=t["role"], content=t["content"]) for t in s]
                        for s in r["haystack_sessions"]
                    ]
                    q = r["question"]
                    dates = r["haystack_dates"]
                    top = ranks[k]["ranks"]["mixed"][:5]
                    w = representations(q, history)[3]
                    ask = bool(CUE.search(q))
                    actual, adaptive = {}, {}
                    _, budget = select(w, history, top, "actual", actual)
                    allocate(history, w, top, ask, budget, adaptive)
                    old = context(q, w, dates, history, top)
                    text = first[k]["prompt"]
                    assert (
                        text.count(old) == 1 and digest(text) == before[key]["previous"]
                    )

                    def keep(shown):
                        return [
                            [s, j, len(t), t == history[s][j]["content"]]
                            for (s, j), t in sorted(shown.items())
                        ]

                    assert (
                        keep(actual) == before[key]["actual"]
                        and keep(adaptive) == before[key]["adaptive"]
                    )
                    assert (
                        text.replace(old, render(history, dates, top, adaptive), 1)
                        == prior[key]["prompt"]
                    )
                    views = {}
                    for arm in ARMS:
                        shown = protect(
                            history, w, top, ask, budget, actual, adaptive, arm
                        )
                        assert sum(map(len, shown.values())) <= budget
                        views[arm] = dict(
                            items=keep(shown),
                            body=digest(render(history, dates, top, shown)),
                        )
                    print(
                        json.dumps(
                            dict(
                                key=key,
                                question=digest(q),
                                ask=ask,
                                budget=budget,
                                views=views,
                            )
                        ),
                        file=stream,
                    )
                    if (index + 1) % 100 == 0:
                        print(tag, index + 1, flush=True)
                assert index == 499
    if LOCK.exists():
        assert json.loads(LOCK.read_bytes()) == {PLAN.name: sha(PLAN)}
    print(PLAN.name, sha(PLAN), flush=True)


def grade():
    assert json.loads(LOCK.read_bytes()) == {PLAN.name: sha(PLAN)}
    choices = byid(PLAN)
    actual = byid(OUT / "projected.jsonl.gz")
    assert choices.keys() == actual.keys() and len(choices) == 1000
    results = []
    for tag in TAGS:
        with (W / FILES[tag]).open("rb") as f:
            for index, r in enumerate(ijson.items(f, "item")):
                k = tag + "." + str(index)
                row = choices[k]
                assert row["question"] == digest(r["question"])
                roles = {
                    s: collections.defaultdict(list) for s in ("user", "assistant")
                }
                skip = r["question_id"].endswith("_abs")
                missing = None
                if not skip:
                    targets = set(r["answer_session_ids"])
                    for i, t in enumerate(r["haystack_session_ids"]):
                        if t not in targets:
                            continue
                        for j, z in enumerate(r["haystack_sessions"][i]):
                            if z.get("has_answer"):
                                roles[z["role"]][i].append(j)
                    annotated = set(roles["user"]) | set(roles["assistant"])
                    assert 0 < len(annotated) <= len(targets)
                    missing = len(targets) - len(annotated)
                views = {}
                for a, v in row["views"].items():
                    groups = collections.Counter()
                    for i, j, n, whole in v["items"]:
                        cell = r["haystack_sessions"][i][j]
                        assert (
                            0 < n <= len(cell["content"])
                            and (n == len(cell["content"])) == whole
                        )
                        groups[cell["role"]] += n
                    assert sum(groups.values()) <= row["budget"]
                    views[a] = dict(chars=groups, body=v["body"])
                    for role, target in roles.items():
                        views[a][role] = assess(v["items"], target) if target else None
                results.append(
                    dict(
                        key=k,
                        question=row["question"],
                        ask=row["ask"],
                        skip=skip,
                        missing=missing,
                        budget=row["budget"],
                        out=views,
                    )
                )
    assert len(results) == 1000
    archive("retention", results)
    print("evidence only", len(results))


if __name__ == "__main__":
    {"plan": plan, "grade": grade}[sys.argv[1]]()
