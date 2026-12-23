"""Restricted to scoring, after predictions are frozen. Never imported by a retriever."""

from collections import Counter
import gzip, sys
import pyarrow.parquet as pq
from lab import W, BREADTH, rows, write, unique, prompt, digest
from facts import parse_log
from targeted import latest

sys.path.insert(0, str(W / "mab"))
from utils.eval_other_utils import post_process


def audited():
    tests = pq.read_table(W / "Conflict_Resolution.parquet").to_pylist()
    verified = rows(W / "gold-audit.private.jsonl")
    assert len(verified) == 800
    out = {}
    for i, t in enumerate(tests):
        for j, (answer, q, identifier) in enumerate(
            zip(t["answers"], t["questions"], t["metadata"]["qa_pair_ids"], strict=True)
        ):
            record = verified[i * 100 + j]
            assert record["qa_pair_id"] == identifier and record["gold"] == answer
            out[f"{i}.{j}"] = dict(
                dataset=t["metadata"]["source"],
                answer=answer,
                serials=record["fact_ids"],
                status=record["status"],
                latest=record["latest"],
            )
    return out


def score(prediction, truth):
    metrics, _ = post_process(
        dict(output=prediction), truth["answer"], dict(sub_dataset=truth["dataset"])
    )
    return dict(
        hit=int(metrics["substring_exact_match"]), strict=int(metrics["exact_match"])
    )


def grade(a):
    shots = unique(W / (a + ".jobs"))
    assert len(shots) == 800
    predictions = {}
    for batch in ("lexical", "relation", "focus", "ablation", "mask"):
        p = W / (batch + "-pred.jsonl")
        if p.exists():
            predictions.update(unique(p))
    tests = audited()
    results = []
    for k, t in tests.items():
        job = shots[k]
        ids = job["ids"]
        r = predictions[job["request"]]
        assert (
            r["request"] == job["request"]
            and not r.get("error")
            and r["key"] == job["request"]
        )
        results.append(
            dict(
                key=k,
                arm=a,
                group=t["dataset"],
                audit=t["status"],
                steps=len(t["serials"]),
                coverage=t["status"] != "missing_edge"
                and set(t["serials"]).issubset(ids),
                count=len(ids),
                request=job["request"],
                response=digest(r["prediction"]),
                tokens=r["usage"]["total_tokens"],
                input=r["usage"]["prompt_tokens"],
                finish=r["finish"],
                **score(r["prediction"], t),
            )
        )
    write(W / (a + ".graded"), results)
    return results


def previous():
    # Public archive contains digests, check every private answer before diagnosis.
    tests = audited()
    prior = {}
    for arm in ("mab", "targeted"):
        public = [
            r
            for r in map(
                __import__("json").loads,
                gzip.decompress(
                    (BREADTH / f"results/{arm}-grade.jsonl.gz").read_bytes()
                ).splitlines(),
            )
            if r["key"].startswith("Conflict_Resolution.")
        ]
        predictions = unique(W / (arm + "-pred.jsonl"))
        contexts = pq.read_table(
            W / "Conflict_Resolution.parquet", columns=["context", "questions"]
        ).to_pylist()
        facts = [
            parse_log(latest(d["context"]) if arm == "targeted" else d["context"])
            for d in contexts
        ]
        assert len(public) == 800
        prior[arm] = {}
        for ref in public:
            key = ref["key"]
            r = predictions[key]
            _, i, j = key.split(".")
            k = i + "." + j
            selected = [facts[int(i)][n] for n in r["top"]]
            rebuilt = prompt(contexts[int(i)]["questions"][int(j)], selected)
            assert digest(rebuilt) == r["request"] == ref["request"]
            assert (
                digest(r["prediction"]) == ref["response"]
                and digest(r["top"]) == ref["context"]
            )
            t = tests[k]
            check = score(r["prediction"], t)
            assert check["hit"] == ref["score"] and check["strict"] == int(ref["exact"])
            ids = [x.serial for x in selected]
            all_ids = {x.serial for x in facts[int(i)]}
            truth = set(t["serials"])
            prior[arm][k] = dict(
                **check,
                complete=truth.issubset(ids),
                survived=truth.issubset(all_ids),
                count=len(ids),
                last=bool(t["serials"]) and t["serials"][-1] in ids,
            )
    out = []
    for k, t in tests.items():
        old, new = [prior[arm][k] for arm in ("mab", "targeted")]
        if t["status"] != "match":
            kind = t["status"]
        elif not new["survived"]:
            kind = "removed"
        elif old["complete"] and not new["complete"]:
            kind = "displaced"
        elif new["complete"]:
            kind = "visible"
        else:
            kind = "both_partial"
        out.append(
            dict(
                key=k,
                group=t["dataset"],
                audit=t["status"],
                steps=len(t["serials"]),
                before=old,
                after=new,
                kind=kind,
            )
        )
    print("audit", Counter(r["audit"] for r in out))
    for hop in ("sh", "mh"):
        lost = [
            r
            for r in out
            if f"_{hop}_" in r["group"] and r["before"]["hit"] and not r["after"]["hit"]
        ]
        print(
            hop,
            len(lost),
            Counter(r["kind"] for r in lost),
            "strict before",
            sum(r["before"]["strict"] for r in lost),
        )
    write(W / "previous.graded", out)
    return out


if __name__ == "__main__":
    for a in sys.argv[1:]:
        if a == "previous":
            previous()
            continue
        results = grade(a)
        for t in ("sh", "mh"):
            part = [r for r in results if f"_{t}_" in r["group"]]
            print(
                a,
                t,
                len(part),
                *[
                    sum(r[k] for r in part)
                    for k in ("hit", "strict", "coverage", "input")
                ],
            )
