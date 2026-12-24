"""Apply the pre-announced secondary replication gates, without touching primary selection."""

from pathlib import Path
import argparse
from scoreboard import HERE, p, metrics, totals, check, counts


def grid(root, tag):
    folder = root / tag
    protocol = p.read(folder / "protocol.json")
    spec = protocol["plan"]
    check(
        not protocol["smoke"]
        and p.read(folder / "finish.json")["runs"] == 5 * len(spec["arms"]),
        "incomplete development grid",
    )
    for item in spec["arms"]:
        paths = [folder / f"{item['name']}-{i}.json.gz" for i in range(5)]
        stats = []
        for i, path in enumerate(paths):
            run = p.read(path)
            check(
                run["arm"] == item["name"]
                and run["index"] == i
                and len(run["rows"]) == 40,
                "method identity",
            )
            for r in run["rows"]:
                if r["automatic"]:
                    final = r["checks"][-1]
                    check(
                        final["reason"] == "ok"
                        and final["sql"] == r["queries"][-1]["sql"],
                        "submission",
                    )
            stats.append(metrics(counts(run["rows"])))
        yield dict(
            tag=tag, arm=item, rollouts=[p.sha(path) for path in paths], **totals(stats)
        )


def gate(root, batch, save=False):
    check(batch in (6, 7), "gate")
    tag = f"round{batch}"
    config = p.read(root / tag / "protocol.json")
    eligible = list(grid(root, tag))
    if batch == 6:
        threshold = [p.read(HERE / "selection.json")["methods"][0]]
        label = "challenge"
    else:
        threshold = [item for k in (4, 5, 6) for item in grid(root, f"round{k}")]
        label = "alternate"
    bars = {k: max(r[k] for r in threshold) for k in ("correct", "mean")}
    passed = [r for r in eligible if all(r[k] > bars[k] for k in bars)]
    best = max(passed, key=lambda r: (r["correct"], r["mean"])) if passed else None
    outcome = dict(
        experiment=tag,
        plan_sha=config["plan_sha"],
        minimum_exclusive=bars,
        candidates=eligible,
        winner=best["arm"]["name"] if best else None,
    )
    pairs = [(label + ".json", outcome)]
    if best:
        pairs.append(
            (
                "r" + label + ".json",
                dict(
                    design=f"Replicate {tag}/{best['arm']['name']} with the same configuration in five fresh runs. Do not mix with the primary confirmation.",
                    workers=5,
                    arms=[dict(best["arm"], name=label)],
                    modules=config["plan"]["modules"],
                ),
            )
        )
    for name, value in pairs:
        if save:
            p.write(HERE / name, value)
        check(p.read(HERE / name) == value, "changed decision " + name)
    return outcome


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("batch", type=int, choices=[6, 7])
    ap.add_argument("root", type=Path, nargs="?", default=HERE)
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    print(gate(args.root, args.batch, args.save)["winner"])
