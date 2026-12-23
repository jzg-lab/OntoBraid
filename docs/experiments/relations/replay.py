"""Rebuild the previous latest-fact requests and measure repeatability separately."""

from lab import W, source, unique, prompt, digest, write
from facts import parse_log
from targeted import latest
from answer import batch


def run():
    log = unique(W / "targeted-pred.jsonl")
    jobs = []
    for i, ctx in enumerate(source()):
        facts = parse_log(latest(ctx["context"]))
        for j, q in enumerate(ctx["questions"]):
            k = f"Conflict_Resolution.{i}.{j}"
            r = log[k]
            text = prompt(q, [facts[n] for n in r["top"]])
            assert digest(text) == r["request"]
            jobs.append((k, text, 20, {}))
    assert len(jobs) == 800
    batch(jobs, W / "repeat-pred.jsonl")
    assert all(not r.get("error") for r in unique(W / "repeat-pred.jsonl").values())


def check():
    from audit import audited, score

    before = unique(W / "targeted-pred.jsonl")
    repeat = unique(W / "repeat-pred.jsonl")
    result = []
    for k, t in audited().items():
        ref = "Conflict_Resolution." + k
        a = before[ref]
        b = repeat[ref]
        assert a["request"] == b["request"]
        result.append(
            dict(
                key=k,
                same=a["prediction"] == b["prediction"],
                old=score(a["prediction"], t)["hit"],
                new=score(b["prediction"], t)["hit"],
                request=b["request"],
                response=digest(b["prediction"]),
            )
        )
    write(W / "repeat.graded", result)
    print(
        len(result),
        "changed responses",
        sum(not r["same"] for r in result),
        "changed scores",
        sum(r["old"] != r["new"] for r in result),
    )


if __name__ == "__main__":
    run()
    check()
