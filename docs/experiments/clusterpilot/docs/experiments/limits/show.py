"""Look up a recorded trial by its n field. Never sends a request."""

import argparse
import json

from audit import (
    BUNDLES,
    COPIES,
    FRONT,
    LINKS,
    PROBES,
    TASKS,
    check_bundles,
    check_copies,
    check_front,
    check_links,
    raw,
    source_for,
)
from common import ROOT, read, replay_turn
from diagnose import check
from stats import task_score

SUPPLEMENT = {
    "next-local": "base",
    "next-wording": "wording",
    "next-multi": "multi",
    "next-readout": "readout",
    "next-statuses": "statuses",
}
CONTROLS = ("control-field", "control-order")


def get(tag, n):
    if tag in CONTROLS:
        rows = read(ROOT / "controls" / (tag[8:] + ".jsonl"))
    elif tag in SUPPLEMENT:
        rows = read(ROOT / "next-read" / (tag[5:] + ".jsonl"))
    else:
        rows = raw(tag)
    for row in rows:
        if row["n"] == n:
            return row
    raise SystemExit("n is not present in this batch")


def grade(tag, n):
    if tag in CONTROLS:
        rows = json.loads((ROOT / "controls/metrics.json").read_text())[tag[8:]]
        return next(q for q in rows if q["n"] == n)
    if tag in SUPPLEMENT:
        rows = json.loads((ROOT / "next-read/metrics.json").read_text())[
            SUPPLEMENT[tag]
        ]
        return next(q for q in rows if q["n"] == n)
    for tags, score in (
        (TASKS, task_score),
        (BUNDLES, check_bundles),
        (LINKS, check_links),
        (FRONT, check_front),
        (COPIES, check_copies),
        (PROBES, check),
    ):
        if tag in tags:
            return next(q for q in score(tag) if q["n"] == n)
    raise ValueError(tag)


def supplement_input(tag, saved):
    import next_read
    import next_result
    import next_status
    import next_words

    j = saved["job"]
    if tag in ("next-local", "next-multi"):
        next_read.play(
            j, saved=saved, display=next_words.display if tag == "next-multi" else None
        )
    elif tag == "next-readout":
        next_result.run(j, saved=saved)
    elif tag == "next-statuses":
        replay_turn(
            saved, 0, *next_status.prompt(j, next_status.material()), next_read.LIMIT
        )
    else:
        msg, options, _ = next_words.prompt(j, next_words.material())
        replay_turn(saved, 0, msg, options, next_read.LIMIT)


def inspect_input(tag, row, number):
    """Rebuild the selected input without sending it or including the grade."""
    if not 1 <= number <= len(row["turns"]):
        raise SystemExit(f"Choose a turn from 1 to {len(row['turns'])}.")
    if not __debug__:
        raise SystemExit("Input verification requires enabled assertions.")
    j = row["job"]
    saved = dict(row, inspect_turn=number - 1)
    if tag in CONTROLS:
        import control_trial

        mode = tag[8:]
        inputs = control_trial.prepare(mode)
        replay_turn(
            saved, 0, *control_trial.prompt(mode, j, inputs), control_trial.LIMIT
        )
    elif tag in SUPPLEMENT:
        supplement_input(tag, saved)
    elif tag in PROBES:
        source = source_for(tag)
        replay_turn(saved, 0, *source.request(j), source.LIMIT)
    else:
        source_for(tag).run(j, saved=saved)
    messages, settings, limit = saved["inspected"]
    return {
        "input": row["turns"][number - 1]["input"],
        "model": j["model"],
        "messages": messages,
        "settings": settings,
        "max_tokens": limit,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "tag",
        choices=(
            *PROBES,
            *TASKS,
            *LINKS,
            *BUNDLES,
            *FRONT,
            *COPIES,
            *SUPPLEMENT,
            *CONTROLS,
        ),
    )
    cli.add_argument("n", type=int)
    view = cli.add_mutually_exclusive_group()
    view.add_argument(
        "--raw", action="store_true", help="include all stored actions and tool replies"
    )
    view.add_argument(
        "--input",
        type=int,
        metavar="TURN",
        help="verify and show input to turn 1, 2, ...",
    )
    args = cli.parse_args()
    row = get(args.tag, args.n)
    if args.input is not None:
        result = inspect_input(args.tag, row, args.input)
    elif args.raw:
        result = row
    else:
        result = grade(args.tag, args.n)
    print(json.dumps(result, ensure_ascii=False, indent=2))
