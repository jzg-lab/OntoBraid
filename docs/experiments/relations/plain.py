"""Remove JSON and double the ceiling for a separate numbered-evidence control."""

import re, sys
from lab import W, write, unique
from pointer import jobs
from answer import batch


def predict():
    requests = []
    for r in jobs():
        if r["arm"] == "quote":
            requests.append((r["key"], r["prompt"] + " Return one digit only.", 32, {}))
    assert len(requests) == 800
    batch(requests, W / "plain-pred.jsonl")


def grade():
    from audit import audited, score

    truth = audited()
    raw = unique(W / "plain-pred.jsonl")
    out = []
    for row in jobs():
        if row["arm"] != "quote":
            continue
        k = row["key"]
        r = raw[k]
        if r.get("error"):
            raise ValueError(r["error"])
        match = re.fullmatch(r"([0-8])[.]?", r["prediction"])
        index = int(match[1]) if match else 0
        if index > len(row["values"]) or r["finish"] != "stop":
            index = 0
        pred = row["values"][index - 1] if index else ""
        out.append(
            dict(
                key=k,
                arm="plain",
                request=r["request"],
                index=index,
                tokens=r["usage"]["total_tokens"],
                finish=r["finish"],
                group=truth[k]["dataset"],
                audit=truth[k]["status"],
                **score(pred, truth[k]),
            )
        )
    write(W / "plain.graded", out)
    print(
        sum(x["hit"] for x in out),
        sum(x["strict"] for x in out),
        sum(x["finish"] == "length" for x in out),
    )


if __name__ == "__main__":
    {"predict": predict, "grade": grade}[sys.argv[1]]()
