"""Check geometry on matched counterexamples and new orderings of the frozen corpus."""

import json
import random

from recurring import Repeat, describe

# isort: split
from lists import ListHistory
from streams import BlindSpectrumMonitoringTask, W, play


class Plain(ListHistory, Repeat):
    mode = "fill"


def stress():
    rng = random.Random(773)
    results = []
    for i in range(100):
        width = rng.uniform(4, 12)
        stride = rng.uniform(1.8, 3) * width
        origin = rng.uniform(12, 21)
        n = rng.randint(6, 10)
        centers = [origin + k * stride for k in range(n)]
        missing = rng.randrange(1, n - 1)
        visible = [k for k in range(n) if k != missing]
        history = []
        for t in range(24):
            history.append(
                [
                    [
                        centers[k] + rng.gauss(0, width * 0.012),
                        -50.0,
                        width * rng.uniform(0.93, 1.07),
                    ]
                    for k in (
                        visible
                        if t < 2
                        else rng.sample(visible, rng.randint(2, len(visible)))
                    )
                ]
            )
        new = history + [
            [[centers[missing] + rng.gauss(0, width * 0.012), -50.0, width]]
            for _ in range(3)
        ]

        def seen(items, policy, center=centers[missing], radius=width / 2):
            return any(
                abs(r["center_freq"] - center) < radius for r in describe(items, policy)
            )

        results.append(
            {
                policy: {"early": seen(history, policy), "late": seen(new, policy)}
                for policy in ("spacing", "fill")
            }
        )
    with (W / "counterexamples.json").open("x") as f:
        json.dump(results, f)
    print(
        "synthetic",
        [
            (p, sum(r[p]["early"] for r in results), sum(r[p]["late"] for r in results))
            for p in ("spacing", "fill")
        ],
    )


class ExtraRuns(BlindSpectrumMonitoringTask):
    def prepare_run(self, run_index):
        super().prepare_run(run_index + 5)


if __name__ == "__main__":
    stress()
    play(
        BlindSpectrumMonitoringTask,
        Plain,
        "blind_spectrum_monitoring",
        True,
        90,
        "interval-list",
    )
    orig = json.loads((W / "interval-fill.json").read_text())
    plain = json.loads((W / "interval-list.json").read_text())
    assert orig == plain
    for mode in ("average", "spacing", "fill"):
        Plain.mode = mode
        play(ExtraRuns, Plain, "blind_spectrum_monitoring", True, 90, "reserve-" + mode)
