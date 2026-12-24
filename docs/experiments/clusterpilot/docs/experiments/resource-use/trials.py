"""Schedule paired trials. A failed attempt is never replaced by a retry."""

import importlib
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from workspace import write

DATA = Path(__file__).resolve().parent / "evidence"
HALT = {"HTTP 401", "HTTP 403", "HTTP 429", "HTTP 402"}
RETRY = {
    "timeout",
    "TimeoutError",
    "ConnectionResetError",
    "RemoteDisconnected",
    "HTTP 502",
    "HTTP 503",
    "HTTP 504",
    "IncompleteRead",
}


def batch(send, group, tag, a, b):
    if not re.fullmatch("[a-z0-9-]{1,32}", tag):
        raise ValueError("invalid tag")
    retry = group == "retry"
    if retry:
        if not re.fullmatch("[a-z0-9-]{1,32}", a):
            raise ValueError("invalid source tag")
        group = b
    if group not in ("pages", "copies"):
        raise ValueError("invalid experiment")
    module = importlib.import_module(group)
    if retry:
        jobs = []
        for path in sorted((DATA / a).glob("*.json")):
            row = json.loads(path.read_text())
            assert row["experiment"] == group and "retry_of" not in row["job"]
            if row["status"] in RETRY:
                jobs.append(dict(row["job"], retry_of=f"{a}/{path.name}"))
        if not jobs:
            print("No eligible failures")
            return
    else:
        jobs = module.jobs([a] if b == "single" else [a, b])
    random.Random(5539).shuffle(jobs)
    used = {str(json.loads(p.read_text())["prefix"]) for p in DATA.glob("*/*.json")}
    prefixes = random.SystemRandom().sample(
        [str(i) for i in range(1000, 10000) if str(i) not in used], len(jobs)
    )
    out = DATA / tag
    out.mkdir(parents=True, exist_ok=False)

    def one(i):
        job = jobs[i]
        row = module.run(send, job, prefixes[i])
        row.update(experiment=group, job=job, index=i)
        write(out / f"{i:03}.json", row)
        return i, job["model"], job["case"], row["status"], row["tools"]

    print(len(jobs), "scheduled", flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(one, i) for i in range(len(jobs))]
        try:
            for task in as_completed(tasks):
                result = task.result()
                print(*result, flush=True)
                if result[3] in HALT:
                    break
        finally:
            for task in tasks:
                task.cancel()
