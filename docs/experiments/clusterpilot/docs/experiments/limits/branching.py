"""Follow-up to the repeated lookup behaviour. No forced report."""

import sys

from common import LOCAL, local, run_batch, schedule
from link_trial import LABELS
from staged import FREE, run


def jobs(on_device=True):
    assert on_device
    return schedule(
        [{"case": k, "method": m} for m in FREE[1:] for k in LABELS], (LOCAL,), 1, 7182
    )


if __name__ == "__main__":
    run_batch(sys.argv[1], jobs(), run, local, 1)
