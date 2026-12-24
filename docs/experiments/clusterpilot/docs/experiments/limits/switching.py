"""Small action schema, explicit reminder and bounded host-side reversal."""

import argparse

from common import LOCAL, REMOTE, local, remote, run_batch, schedule
from link_trial import LABELS
from staged import run


def jobs(on_device):
    cells = [
        {"case": case, "method": m}
        for case in LABELS
        for m in ("switch", "free", "hint")
    ]
    return schedule(cells, (LOCAL,) if on_device else REMOTE, 1, 8731)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument("--local", action="store_true")
    args = cli.parse_args()
    run_batch(
        args.tag,
        jobs(args.local),
        run,
        local if args.local else remote(),
        1 if args.local else 3,
    )
