"""Grade session retrieval after all unlabelled local evidence reviews are available."""

import json
import re
import sys
import collections
import ijson
from measure import HERE, W, OUT, byid, predictset, digest, sha, archive, base
from chunks import FILES, ARMS, sources


def rating(text):
    if re.fullmatch(r"[012]", text.strip()):
        return int(text.strip())
    return None


def sort_scores(grades):
    v = [s if s is not None else 1 for s in grades]
    return dict(
        grouped=sorted(range(len(v)), key=lambda i: -v[i]),
        boost=sorted(range(len(v)), key=lambda i: -1 / (8 + i) - 0.01 * (v[i] - 1)),
    )


def grade(tag):
    lock = json.loads((HERE / (tag + "-chunks-lock.json")).read_bytes())
    for name, value in lock.items():
        assert sha(W / name) == value
    path = sources(tag)[0]
    assert path == W / FILES[tag]
    plans = byid(W / (tag + "-chunks.private"))
    batch = "rank-" + tag
    groups, verdicts = predictset(batch, [batch])
    jobs = groups[batch]
    plans_ready = {}
    n = 0
    for k, item in plans.items():
        scores = []
        assert set(item["ranks"]) == set(ARMS)
        for i, req in enumerate(item["requests"]):
            assert jobs[f"{k}.{i}"]["request"] == req
            v = verdicts[req]
            scores.append(base(v) | dict(grade=rating(v["prediction"])))
            n += 1
        ranked = item["ranks"].copy()
        initial = ranked["original"]
        assert len(scores) == len(initial) == min(item["candidates"], 20)
        for name, order in sort_scores([s["grade"] for s in scores]).items():
            ranked[name] = [initial[i] for i in order]
        plans_ready[k] = item | dict(ranks=ranked, ratings=scores)
    assert len(plans_ready) == 500 and n == len(jobs)
    # Access to labels begins here, after the last choice.
    old = byid(OUT / ("dual-" + tag + ".jsonl.gz"))
    selected = []
    status = collections.Counter()
    with path.open("rb") as f:
        for i, row in enumerate(ijson.items(f, "item")):
            key = str(i)
            record = plans_ready[key]
            prior = old[key]
            target = set(row["answer_session_ids"])
            sessions = row["haystack_session_ids"]
            goals = [j for j, t in enumerate(sessions) if t in target]
            assert goals == prior["targets"] and len(goals) == len(target) > 0
            assert record["question"] == prior["question"] == digest(row["question"])
            assert prior["skip"] == row["question_id"].endswith("_abs")
            assert record["ranks"]["original"][:10] == prior["ranks"]["original"]
            if not prior["skip"]:
                for arm, rank in record["ranks"].items():
                    status[arm] += target <= {sessions[j] for j in rank[:5]}
            selected.append({k: v for k, v in record.items() if k != "requests"})
    assert len(selected) == 500
    archive(tag + "-chunks", selected)
    print(tag, "reviews", n, "unique", len(verdicts), "all@5", dict(status))


if __name__ == "__main__":
    item = sys.argv[1]
    assert item in ("small", "medium")
    grade(item)
