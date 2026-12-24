"""Synthetic CL-Bench only. Infer repeated interval geometry from visible history."""

import re
import sys
from pathlib import Path
from statistics import mean, median

sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "breadth"))
from streams import BlindSpectrumMonitoringTask, Reader, Response, play

PEAK = re.compile(
    r"freq: ([-.0-9]+) MHz \| power: ([-.0-9]+) dBm \| width: ([.0-9]+) MHz"
)


def groups(history):
    tracks = []
    for t, scan in enumerate(history):
        for x, p, w in scan:
            close = []
            for i, g in enumerate(tracks):
                if g[-1][3] == t:
                    continue
                width = median(r[2] for r in g)
                distance = abs(x - median(r[0] for r in g))
                if distance <= max(0.75, 0.30 * min(w, width)) and max(
                    w, width
                ) < 2.1 * min(w, width):
                    close.append((distance, i))
            if not close:
                tracks.append([])
            k = min(close)[1] if close else -1
            tracks[k].append((x, p, w, t))
    return [g for g in tracks if len(g) >= 2 or len(history) <= 3]


def classes(tracks):
    buckets = []
    for g in sorted(tracks, key=lambda g: median(r[2] for r in g)):
        if not buckets or median(r[2] for r in g) > 1.65 * median(
            r[2] for group in buckets[-1] for r in group
        ):
            buckets.append([])
        buckets[-1].append(g)
    return buckets


def fit_axis(values, width):
    # Estimate a shared spacing from independent, nearby, recurring intervals.
    if len(values) < 3:
        return {}
    gaps = [b - a for a, b in zip(values, values[1:])]
    guesses = []
    for dx in gaps:
        if dx < width * 0.85:
            continue
        ticks = [round((x - values[0]) / dx) for x in values]
        if len(set(ticks)) < len(ticks):
            continue
        a, b = mean(ticks), mean(values)
        scale = sum(
            (k - a) * (x - b) for k, x in zip(ticks, values, strict=True)
        ) / sum((k - a) ** 2 for k in ticks)
        fitted = [b + (k - a) * scale for k in ticks]
        loss = max(abs(x - y) for x, y in zip(values, fitted, strict=True))
        if loss > max(0.8, 0.11 * width) or ticks[-1] > 2 * (len(values) - 1):
            continue
        guesses.append((loss, ticks[-1], b - a * scale, scale, ticks))
    if not guesses:
        return {}
    _, last, offset, scale, ticks = min(guesses)
    return {
        i: (offset + i * scale, ticks.index(i) if i in ticks else None)
        for i in range(last + 1)
    }


def describe(history, mode):
    if mode == "window":
        history = history[-12:]
    result = []

    def emit(x, p, w, active):
        result.append(
            dict(center_freq=x, estimated_power=p, bandwidth=w, currently_active=active)
        )

    for bucket in classes(groups(history)):
        data = sorted(
            (
                mean(r[0] for r in g),
                mean(r[1] for r in g),
                mean(r[2] for r in g),
                g[-1][3] == len(history) - 1,
            )
            for g in bucket
        )
        width = mean(r[2] for g in bucket for r in g)
        axis = (
            fit_axis([r[0] for r in data], width) if mode in ("spacing", "fill") else {}
        )
        if axis:
            for center, i in axis.values():
                if i is None:
                    if mode == "fill":
                        emit(center, median(r[1] for r in data), width, False)
                else:
                    emit(center, data[i][1], width, data[i][3])
        else:
            for x, p, w, active in data:
                emit(x, p, width if mode not in ("window", "average") else w, active)
    return result


class Repeat(Reader):
    def respond(self, query):
        peaks = [list(map(float, p)) for p in PEAK.findall(query.prompt)]
        assert peaks or "no peaks detected" in query.prompt
        return Response(
            action=query.response_schema(
                transmitters=describe(self.history("band", peaks), self.mode)
            )
        )


if __name__ == "__main__":
    for mode in ["window", "average", "pool", "spacing", "fill"]:
        Repeat.mode = mode
        play(
            BlindSpectrumMonitoringTask,
            Repeat,
            "blind_spectrum_monitoring",
            True,
            90,
            "interval-" + mode,
        )
