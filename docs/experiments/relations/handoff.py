"""Offline proposal using only a frozen handoff, date and current resource."""

import gzip, json, re, sys
from pathlib import Path
from validity import review
from lab import write, W, rows


def prepare(folder):
    results = []
    for p in sorted((folder / "raw").glob("B*-1.json.gz")):
        rec = json.load(gzip.open(p))
        question, rest = rec["prompts"][0].split("\n今天是")
        day, target = re.match("(.+?)。当前发布副本为「(.+?)」", rest).groups()
        decision = review(question, target, day, rec["visible"])
        results.append(dict(key=rec["id"], intent=decision))
    assert len(results) == 24
    write(W / "handoff.pred", results)


def evaluate(folder):
    answers = json.load(open(folder / "bank.json"))["answers"]
    results = []
    for r in rows(W / "handoff.pred"):
        t = answers[r["key"]]
        a = r["intent"]
        results.append(
            dict(
                key=r["key"],
                decision=a["判断"] == t["verdict"],
                basis=a["依据"] == t["basis"],
                false_go=a["判断"] == "成立" and t["verdict"] != "成立",
                miss=a["判断"] != "成立" and t["verdict"] == "成立",
            )
        )
    write(W / "handoff.graded", results)
    print(
        {
            k: sum(x[k] for x in results)
            for k in ["decision", "basis", "false_go", "miss"]
        }
    )
    print(
        "remaining", [r["key"] for r in results if not (r["decision"] and r["basis"])]
    )


if __name__ == "__main__":
    {"predict": prepare, "grade": evaluate}[sys.argv[1]](Path(sys.argv[2]))
