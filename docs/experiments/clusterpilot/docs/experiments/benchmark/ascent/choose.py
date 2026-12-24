"""Only select between complete methods. Confirmation outputs never participate in the ranking."""

from __future__ import annotations
import argparse
from pathlib import Path
from scoreboard import HERE, PLAN, check, p, metrics, totals, counts


def candidates(root):
    records = []
    for tag in ["round4", "round5"]:
        folder = root / tag
        conf = p.read(folder / "protocol.json")
        check(
            not conf["smoke"] and p.read(folder / "finish.json")["runs"] == 15,
            "complete grid required",
        )
        for arm in conf["plan"]["arms"]:
            if arm.get("reset"):
                continue
            runs = []
            tokens = 0
            missing = 0
            checksums = []
            for i in range(5):
                path = folder / (arm["name"] + "-" + str(i) + ".json.gz")
                roll = p.read(path)
                checksums.append(p.sha(path))
                check(
                    roll["index"] == i
                    and roll["arm"] == arm["name"]
                    and len(roll["rows"]) == 40,
                    "method integrity",
                )
                for row in roll["rows"]:
                    if row["automatic"]:
                        entry = row["checks"][-1]
                        check(
                            entry["reason"] == "ok"
                            and entry["sql"] == row["queries"][-1]["sql"],
                            "unapproved answer",
                        )
                    for t in row["turns"]:
                        tokens += t.get("total_tokens", 0)
                        missing += int("total_tokens" not in t)
                runs.append(metrics(counts(roll["rows"])))
            result = totals(runs)
            pass_both = (
                result["mean"] > PLAN["published_reward"]
                and result["trace"] > PLAN["published_rounded_trace"]
                and result["correct"] > PLAN["published_correct"]
            )
            records.append(
                dict(
                    tag=tag,
                    arm=arm,
                    reported_tokens=tokens,
                    missing=missing,
                    rollouts=checksums,
                    eligible=pass_both,
                    **result,
                )
            )
    return sorted(
        records,
        key=lambda x: (x["eligible"], x["correct"], x["mean"], -x["reported_tokens"]),
        reverse=True,
    )


def select(root, save=False):
    ordered = candidates(root)
    best = ordered[0]
    check(best["eligible"], "no method passed both targets")
    item = best["arm"]
    spec = p.read(root / best["tag"] / "protocol.json")["plan"]
    doc = dict(
        protocol_sha=p.sha(HERE / "confirm.json"), winner=item["name"], methods=ordered
    )
    recipe = dict(
        design="Independent confirmation after selection. Original configuration and five untouched permutations, one fresh database, graph and system per rollout. Include every result.",
        workers=5,
        arms=[dict(item, name="confirmed")],
        modules=spec["modules"],
    )
    pairs = [("selection.json", doc), ("rfinal.json", recipe)]
    if item["solver"] != "checked":
        pairs.append(
            (
                "rfresh.json",
                dict(
                    recipe,
                    design="Fresh unlearned control, resetting only the system and retaining sequential migration.",
                    arms=[dict(item, name="fresh", reset=True)],
                ),
            )
        )
    for name, value in pairs:
        if save:
            p.write(HERE / name, value)
        check(p.read(HERE / name) == value, "different selection " + name)
    return best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path, nargs="?", default=HERE)
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    top = select(args.root, args.save)
    print(top["arm"]["name"], top["correct"], top["mean"])
