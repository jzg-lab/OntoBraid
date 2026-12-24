"""Hold the observation projection constant and vary only the response contract."""

import sys

import bundle_trial
from common import LOCAL, local, run_batch, schedule


def jobs(on_device=True):
    assert on_device
    cases = [
        dict(j, method=m)
        for j in bundle_trial.jobs(True)
        for m in ("hintless", "keys", "keys-note")
    ]
    return schedule(cases, (LOCAL,), 1, 8659)


if __name__ == "__main__":
    run_batch(sys.argv[1], jobs(), bundle_trial.run, local, 1)
