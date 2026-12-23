"""Continual Learning Bench. Only visible observations are passed to the notebook.
No model calls, no reference files, stage labels, seed access or prompt metadata IDs.
"""

from shared import NEW, OLD, W, digest, json, re, subprocess
from statistics import mean, median, stdev
import math
import sys

sys.path.insert(0, str(W / "cl"))
from src.interface import ContinualLearningSystem, Response
from src.runs.benchmark import run_benchmark_runs
from src.tasks.blind_spectrum_monitoring.task import BlindSpectrumMonitoringTask


class Reader(ContinualLearningSystem):
    name = "portable_local"
    supports_baseline = True
    parallel_safe = False

    def __init__(self, persist=True):
        self.persist = persist
        self.ps = []

    def reset(self):
        for p in self.ps:
            p.stdin.close()
            p.stdout.close()
            if p.wait(timeout=10):
                raise ValueError("history process failed")
        self.ps = []

    def history(self, topic, obs):
        if not self.persist:
            return [obs]
        if not self.ps:
            self.ps = [
                subprocess.Popen(
                    [p / "notebook"], stdout=subprocess.PIPE, stdin=subprocess.PIPE
                )
                for p in (OLD, NEW)
            ]
        for p in self.ps:
            p.stdin.write(json.dumps(dict(topic=topic, value=obs)).encode() + b"\n")
            p.stdin.flush()
        a, b = [p.stdout.readline() for p in self.ps]
        if not a or a != b:
            raise ValueError("graph engines disagree")
        return json.loads(a)

    def __del__(self):
        self.reset()


class Occupancy(Reader):
    def respond(self, query):
        peaks = [
            list(map(float, p))
            for p in re.findall(
                r"freq: ([-.0-9]+) MHz \| power: ([-.0-9]+) dBm \| width: ([.0-9]+) MHz",
                query.prompt,
            )
        ]
        if not peaks and "no peaks detected" not in query.prompt:
            raise ValueError("unknown observation")
        history = self.history("band", peaks)
        tracks = []
        for n, scan in enumerate(history):
            for f, p, w in scan:
                near = []
                for i, track in enumerate(tracks):
                    if track[-1][-1] == n:
                        continue
                    width = median(t[2] for t in track)
                    distance = abs(f - median(t[0] for t in track))
                    if distance <= max(0.75, 0.30 * min(w, width)) and max(
                        w, width
                    ) < 2.1 * min(w, width):
                        near.append((distance, i))
                if near:
                    tracks[min(near)[1]].append((f, p, w, n))
                else:
                    tracks.append([(f, p, w, n)])
        reports = []
        for t in tracks:
            if len(history) > 3 and len(t) < 2:
                continue
            reports.append(
                dict(
                    center_freq=median(x[0] for x in t),
                    bandwidth=median(x[2] for x in t),
                    estimated_power=median(x[1] for x in t),
                    currently_active=t[-1][-1] == len(history) - 1,
                )
            )
        return Response(action=query.response_schema(transmitters=reports))


def play(task, system, name, persist, count, out):
    batch, traces = run_benchmark_runs(
        task_class=task,
        task_params={"schedule": "default"},
        system_class=system,
        system_params=dict(persist=persist),
        runs=5,
        max_workers=1,
        system_name=system.name,
        task_name=name,
        run_group_id="breadth-" + out,
    )
    rows = []
    for i, (r, t) in enumerate(zip(batch.results, traces, strict=True)):
        assert (
            len(r.instance_outcomes) == count
            and t["status"] == "completed"
            and t["execution"]["run_index"] == i
        )
        rewards = [o.reward for o in r.instance_outcomes]
        assert all(math.isfinite(v) for v in rewards)
        rows.append(
            dict(
                rewards=rewards,
                score=sum(rewards),
                ids=digest([o.instance_id for o in r.instance_outcomes]),
                interactions=len(t["interactions"]),
            )
        )
    assert len(rows) == 5
    scores = [r["score"] for r in rows]
    result = dict(
        task=name,
        persist=persist,
        runs=rows,
        mean=mean(scores),
        sem=stdev(scores) / math.sqrt(5),
    )
    with (W / (out + ".json")).open("x") as f:
        json.dump(result, f, indent=2)
    print(out, result["mean"], result["sem"], flush=True)


if __name__ == "__main__":
    for keep in (False, True):
        play(
            BlindSpectrumMonitoringTask,
            Occupancy,
            "blind_spectrum_monitoring",
            keep,
            90,
            "band-" + str(int(keep)),
        )
