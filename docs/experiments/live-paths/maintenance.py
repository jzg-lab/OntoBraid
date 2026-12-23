"""Recompute the cost of deferring administrative writes on a fixed snapshot."""

from collections import Counter
from pathlib import Path

from report import load, require, table

MODES = {
    "retain": 0,
    "local": 1,
    "source": 0,
    **{f"batch{n}": n for n in (4, 8, 16, 32, 100)},
}
COLUMNS = ("scans", "blocked", "sample", "partial", "edits")


def check_plan(plan, ref, workspace, mode):
    """Check all reads against the non-mutating reader, in both directions."""
    require((plan["workspace"], plan["mode"]) == (workspace, mode), "plan order")
    seed = ref[f"{workspace}.0"]
    superseded = seed["edges"] - seed["actual"]
    initial = superseded if mode == "source" else 0
    require(
        plan["superseded"] == superseded and plan["initial"] == initial,
        "superseded records",
    )
    require(len(plan["rows"]) == 200 and plan["original"] > seed["edges"], "history")
    running = initial
    interval = MODES[mode]
    batch_max = batch_sum = 0
    totals = [Counter(), Counter()]
    seen = {}
    for step, row in enumerate(plan["rows"]):
        phase, j = divmod(step, 100)
        n = j if not phase else 99 - j
        key = f"{workspace}.{n}"
        require((row["pass"], row["n"], row["key"]) == (phase, n, key), "task order")
        stored = ref[key]
        prior = stored["modes"]["strict"]
        require(row["digest"] == stored["live"], key + " changed path")
        require(
            stored["edges"] - stored["actual"] == superseded, "registration history"
        )
        b, sample, edits = (row[k] for k in ("blocked", "sample", "edits"))
        require(
            row["calls"] == prior["calls"] == 1
            and row["scans"] == prior["confirmed"] + b
            and 0 <= b <= prior["blocked"],
            key + " scan",
        )
        if phase:
            require(b <= seen[n], key + " second pass")
        seen[n] = b
        require(
            0 <= sample <= min(8, b)
            and bool(sample) == bool(b)
            and isinstance(row["partial"], bool)
            and (not row["partial"] or (b > 8 and sample == 8)),
            key + " sample",
        )
        if mode == "retain":
            require(b == prior["blocked"], key + " retained")
        if mode == "source":
            require(not b, key + " remaining blockage")
        if interval:
            batch_max = max(batch_max, sample)
            batch_sum += sample
        if interval and ((j + 1) % interval == 0 or j == 99):
            require(batch_max <= edits <= batch_sum, key + " batch size")
            batch_max = batch_sum = 0
        else:
            require(edits == 0, key + " unscheduled commit")
        running += edits
        require(running <= superseded, "edit bound")
        totals[phase].update({k: row[k] for k in COLUMNS})
        totals[phase]["batches"] += edits > 0
    require(running == plan["changed"] and not batch_sum, "reconciliation")
    return totals


def audit(root):
    ref = table(root, "walks")
    require(
        set(ref) == {f"{i}.{j}" for i in range(8) for j in range(100)}, "walk coverage"
    )
    all_modes = list(MODES)
    totals = {
        m: {"initial": 0, "changed": 0, "passes": [Counter(), Counter()]}
        for m in all_modes
    }
    originals = {}
    for source, modes in [("upkeep", all_modes[:3]), ("batches", all_modes[3:])]:
        expected = [(i, m) for i in range(8) for m in modes]
        for plan, (i, m) in zip(load(root, source), expected, strict=True):
            counts = check_plan(plan, ref, i, m)
            require(
                originals.setdefault(i, plan["original"]) == plan["original"],
                "different workspaces",
            )
            item = totals[m]
            for k in ("initial", "changed"):
                item[k] += plan[k]
            for idx, c in enumerate(counts):
                item["passes"][idx].update(c)
    return totals


def show(data):
    print(
        "Management mode, initial edits, changed, first and second pass (scans, blocked, sample, partial, edits, commits)"
    )
    for mode, counts in data.items():
        print(
            mode,
            counts["initial"],
            counts["changed"],
            *[[p[k] for k in (*COLUMNS, "batches")] for p in counts["passes"]],
        )


if __name__ == "__main__":
    show(audit(Path(__file__).resolve().parent / "results"))
