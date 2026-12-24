"""After scoring, compare two context policies with *identical* successful histories, without invoking a model."""

from collections import Counter
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3
import argparse
from trial import setup
from graph import HERE


class Captured(Exception):
    pass


def read_notes(folder, stage):
    db = folder / str(stage) / "kernel.sqlite"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        entries = [
            json.loads(r[0])["fact"]
            for r in conn.execute("select body from cognition_fact")
        ]
    return {v["object"]: json.loads(v["text"]) for v in entries if v["type"] == "wiki"}


def check_prompts(root):
    import client, anchored, field_notes
    from agent import check, sha, p, base
    from calibrate import split, MARK

    def reject(payload):
        raise Captured(sha(payload))

    client.send = reject
    _, _, groups = base.pinned(root)
    tasks = {
        item["question_id"]: item["question"].strip()
        for phase in groups
        for item in phase
    }

    def take(method, question, catalog, examples):
        # Start at the first model request, i.e. immediately after charged measurements.
        mock = SimpleNamespace(
            row={"cold": False, "turns": []},
            question=question,
            errors=[],
            good=examples,
            schema=catalog,
            record_usage_event=lambda event: None,
        )
        try:
            method.decide(mock)
        except Captured as event:
            return event.args[0]
        raise AssertionError("no model prompt generated")

    out = {}
    for name, batch in [
        ("notes", "round6"),
        ("challenge", "roundchallenge"),
        ("anchored", "round9"),
    ]:
        result = Counter()
        sources = []
        for i in range(5):
            label = f"{name}-{i}"
            packed = root / batch / (label + ".json.gz")
            run = p.read(packed)
            sources.append(p.sha(packed))
            for stage in (1, 2):
                notes = read_notes(root / batch / label, stage)
                short = read_notes(root / "round6" / f"notes-{i}", stage)[2]
                full = read_notes(root / "round9" / f"anchored-{i}", stage)[2]
                basic, a = split(short)
                base2, b = split(full)
                check(
                    basic == base2
                    and MARK in full
                    and MARK in short
                    and all(b.get(k) == v for k, v in a.items()),
                    "catalog drift",
                )
                for row in run["rows"][20 * (stage - 1) : 20 * stage]:
                    q = tasks[row["qid"]]
                    check(
                        sha(q) == row["question"] and row["schema"] == sha(notes[2]),
                        "catalog",
                    )
                    previous = []
                    for hit in row["hits"]:
                        item = notes[100 + hit]
                        check(
                            item["ok"] and 20 * (stage - 1) < hit < row["n"],
                            "example source",
                        )
                        previous.append([item["question"], item["sql"]])
                    x = take(field_notes, q, short, previous)
                    y = take(anchored, q, full, previous)
                    check(
                        (y if name == "anchored" else x) == row["turns"][0]["request"],
                        "initial payload mismatch",
                    )
                    result.update(
                        positions=1,
                        same_request=int(x == y),
                        different_request=int(x != y),
                        original_request_verified=1,
                    )
        out[name] = dict(**result, files=sources)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("--save", action="store_true")
    opts = ap.parse_args()
    work = opts.work.resolve()
    setup(work)
    import protocol as p

    result = check_prompts(work)
    dst = HERE / "isolation.json"
    if opts.save:
        p.write(dst, result)
    p.check(p.read(dst) == result, "context comparison changed")
    for name, r in result.items():
        print(name, r["positions"], r["same_request"])
