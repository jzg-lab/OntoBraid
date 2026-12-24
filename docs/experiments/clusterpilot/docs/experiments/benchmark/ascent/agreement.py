"""Post-score diagnostics. No new answers, combined runs, or leaderboard scores."""

import argparse
from collections import Counter

from scoreboard import HERE, OLD, TARGET, check, p, seal, verify


def load(folder, name, count):
    d = HERE / folder
    check(seal(d) == (d / "evidence.sha256").read_text(), "changed inputs")
    result = {}
    for index in range(count):
        run = p.read(d / f"{name}-{index}.json.gz")
        check((run["arm"], run["index"]) == (name, index), "wrong arm or order")
        check(len(run["rows"]) == 40, "incomplete run")
        if folder.startswith("round"):
            expected = p.read(OLD / f"official02/graph-{index}.json.gz")["rows"]
            check(
                [(r["qid"], r["question"]) for r in run["rows"]]
                == [(r["qid"], r["question"]) for r in expected],
                "official order",
            )
        for n, row in enumerate(run["rows"], 1):
            check(n == row["n"] and row["notice"] == (n == 21), "order")
            check(
                row["automatic"] == (row["submitted"] != p.fingerprint(""))
                and (row["automatic"] or not row["correct"]),
                "empty response",
            )
            result[index, n] = row
    check(len(result) == count * 40, "incomplete")
    return result


def signal(rows):
    # Only observations available before scoring. Do not use reference values or labels.
    if not all(r["automatic"] for r in rows):
        return "incomplete"
    if len({r["submitted"] for r in rows}) != 1:
        return "different"
    if len({r["queries"][-1]["sql"] for r in rows}) == 1:
        return "same_value_same_sql"
    return "same_value_different_sql"


def compare(*runs, stage=None):
    check(len(runs) >= 2 and all(r.keys() == runs[0].keys() for r in runs), "pairing")
    counts = Counter()
    wrong_ids = Counter()
    details = {}
    for index, n in sorted(runs[0]):
        if stage is not None and (n - 1) // 20 != stage:
            continue
        rows = [r[index, n] for r in runs]
        check(len({(r["qid"], r["question"]) for r in rows}) == 1, "different task")
        label = signal(rows)
        tally = details.setdefault(label, Counter())
        first = rows[0]
        ok = [r["correct"] for r in rows]
        tally.update(positions=1, primary_correct=int(ok[0]), all_correct=int(all(ok)))
        tally.update(none_correct=int(not any(ok)))
        counts.update(
            positions=1,
            primary_missing=int(not first["automatic"]),
            primary_wrong=int(first["automatic"] and not ok[0]),
        )
        if label.startswith("same_value_"):
            check(len(set(ok)) == 1, "same submission with different grade")
            counts.update(equal=1, equal_wrong=int(not ok[0]))
            if not ok[0]:
                wrong_ids[str(first["qid"])] += 1
        elif label == "different":
            counts.update(
                different=1,
                different_primary_wrong=int(not ok[0]),
                different_all_correct=int(all(ok)),
            )
        else:
            counts.update(incomplete=1)
    check(
        counts["positions"]
        == counts["equal"] + counts["different"] + counts["incomplete"],
        "signal accounting",
    )
    return {
        **{
            k: counts[k]
            for k in (
                "positions",
                "primary_missing",
                "primary_wrong",
                "equal",
                "equal_wrong",
                "different",
                "different_primary_wrong",
                "different_all_correct",
                "incomplete",
            )
        },
        "equal_wrong_ids": dict(sorted(wrong_ids.items())),
        "details": {k: dict(v) for k, v in sorted(details.items())},
    }


def concentration(primary):
    top = verify(p.read(TARGET))
    gains, accuracy, repetitions = Counter(), Counter(), Counter()
    for (index, n), row in primary.items():
        ref = top["runs"][index]["positions"][n - 1]
        qid = row["qid"]
        repetitions[qid] += 1
        accuracy[qid] += int(row["correct"]) - ref[0]
        gains[qid] += (15 - len(row["queries"])) * int(row["correct"]) - (
            15 - ref[1]
        ) * ref[0]
    check(
        len(repetitions) == 40 and set(repetitions.values()) == {5}, "question repeats"
    )

    def signs(c):
        return dict(
            ahead=sum(v > 0 for v in c.values()),
            tied=sum(v == 0 for v in c.values()),
            behind=sum(v < 0 for v in c.values()),
        )

    return dict(
        correct_per_question=signs(accuracy),
        reward_per_question=signs(gains),
        full_delta=round(sum(gains.values()) / 75, 6),
        # Remove all five appearances of the same item. Keep original histories and denominator.
        min_delta_without_one=round(
            (sum(gains.values()) - max(gains.values())) / 75, 6
        ),
        max_delta_without_one=round(
            (sum(gains.values()) - min(gains.values())) / 75, 6
        ),
        min_correct_delta_without_one=sum(accuracy.values()) - max(accuracy.values()),
    )


def compute():
    primary = load("roundchallenge", "challenge", 5)
    variants = {
        "notes": load("round6", "notes", 5),
        **{
            name: load("round7", name, 5)
            for name in ("flash1017", "pro0813", "flash0731")
        },
    }
    paired = {name: compare(primary, other) for name, other in variants.items()}
    paired["all_four_models"] = compare(
        primary, variants["flash1017"], variants["pro0813"], variants["flash0731"]
    )
    synthetic = {}
    for folder, left, right in (
        ("shifted", "selected", "wide"),
        ("counter", "notes", "anchored"),
        ("retest", "anchored", "consistent"),
    ):
        pair = (load(folder, left, 3), load(folder, right, 3))
        synthetic[folder] = {
            "primary": left,
            "other": right,
            "parts": [compare(*pair, stage=stage) for stage in (0, 1)],
        }
    return dict(
        design="Retrospective. Exact nonempty value digests only. Different histories. No new run or vote.",
        primary="challenge",
        concentration=concentration(primary),
        paired=paired,
        synthetic=synthetic,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    data = compute()
    dest = HERE / "agreement.json"
    if args.save:
        p.write(dest, data)
    check(data == p.read(dest), "agreement report changed")
    print(data["concentration"])
    for name, result in data["paired"].items():
        print(
            name,
            result["equal"],
            result["equal_wrong"],
            result["different"],
            result["incomplete"],
        )
