"""Pair retrieval and actual answers on a fixed 500-question local subset."""

import hashlib, sys, heapq
from transfer import from_shard
from lab import W, write, rows, digest, unique
from answer import batch


def selected():
    return heapq.nsmallest(
        500,
        (
            (hashlib.sha256(t["question"].encode()).hexdigest(), i)
            for i, t in enumerate(from_shard("unseen", ["question"]))
        ),
    )


def prepare():
    selection = {i: h for h, i in selected()}
    choices = rows(W / "unseen.plan")
    jobs = {}
    lookup = []
    for i, r in enumerate(from_shard("unseen", ["question", "context"])):
        if i not in selection:
            continue
        p = choices[i]
        doc = r["context"]
        item = {"index": i, "question_digest": selection[i]}
        for arm in ["independent", "route"]:
            ids = sorted([p["first"], p[arm]])
            contents = [
                doc["title"][j] + "\n" + "".join(doc["sentences"][j])[:1200]
                for j in ids
            ]
            text = (
                "Use the supplied paragraphs only. Give the final answer as a short phrase, name, number or yes/no. "
                "No explanation. If unknown, say unknown.\n"
                + "\n\n".join(contents)
                + "\nQuestion: "
                + r["question"]
                + "\nAnswer:"
            )
            h = digest(text)
            item[arm] = h
            jobs.setdefault(h, (h, text, 32, {}))
        lookup.append(item)
    assert len(lookup) == 500
    write(W / "qa.private", lookup)
    return list(jobs.values())


def grade():
    sys.path.insert(0, str(W / "hpcode"))
    from hotpot_evaluate_v1 import f1_score, exact_match_score

    group = {r["index"]: r for r in rows(W / "qa.private")}
    answers = unique(W / "passage-pred.jsonl")
    evidence = rows(W / "unseen.graded")
    outputs = []
    for i, row in enumerate(from_shard("unseen", ["answer", "type"])):
        if i not in group:
            continue
        result = dict(index=i, group=row["type"])
        for arm in ("independent", "route"):
            r = answers[group[i][arm]]
            assert r["key"] == r["request"] == group[i][arm]
            assert not r.get("error")
            pred = r["prediction"]
            result[arm] = dict(
                request=r["request"],
                response=digest(pred),
                em=int(exact_match_score(pred, row["answer"])),
                f1=f1_score(pred, row["answer"])[0],
                coverage=evidence[i][arm],
                tokens=r["usage"]["total_tokens"],
                finish=r["finish"],
            )
        outputs.append(result)
    write(W / "passage.graded", outputs)
    for arm in ("independent", "route"):
        print(
            arm,
            {
                metric: sum(x[arm][metric] for x in outputs)
                for metric in ["em", "f1", "coverage", "tokens"]
            },
            flush=True,
        )


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        batch(prepare(), W / "passage-pred.jsonl")
    elif sys.argv[1] == "grade":
        grade()
    else:
        raise ValueError("specify predict or grade")
