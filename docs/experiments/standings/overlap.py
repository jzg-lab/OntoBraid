"""Audit shared slots and visible timestamps, after all three original reads. No QA grading."""

import ast
from datetime import datetime
import json

import ijson
import pyarrow.parquet as pq
from measure import OUT, W, UP, archive, byid, digest, sha


def as_time(t):
    result = datetime.strptime(t, "%Y/%m/%d (%a) %H:%M")
    return result


def key(turns):
    return digest([(t["role"], t["content"]) for t in turns])


def index():
    groups = {}
    for i, block in enumerate(
        pq.ParquetFile(W / "Accurate_Retrieval.parquet").iter_batches(
            batch_size=1,
            columns=[
                "context",
                "questions",
                "metadata.source",
                "metadata.haystack_sessions",
                "metadata.question_ids",
                "metadata.question_dates",
            ],
        )
    ):
        row = block.to_pylist()[0]
        metadata = row["metadata"]
        if metadata["source"] != "longmemeval_s*":
            continue
        context = ast.literal_eval(row["context"])
        assert len(context) % 2 == 0
        bodies = set()
        times = {}
        for stamp, h in zip(context[::2], context[1::2], strict=True):
            token = key(h)
            bodies.add(token)
            assert stamp.startswith("Chat Time: ")
            times[token] = as_time(stamp.removeprefix("Chat Time: "))
        assert len(times) == len(bodies) == len(context) // 2
        for j, (h, t, item, q) in enumerate(
            zip(
                metadata["haystack_sessions"],
                metadata["question_dates"],
                metadata["question_ids"],
                row["questions"],
                strict=True,
            )
        ):
            assert item not in groups and q.startswith("Current Date: " + t)
            groups[item] = dict(
                key=f"Accurate_Retrieval.{i}.{j}",
                stamp=t,
                full=q,
                metadata=set(map(key, h)),
                bodies=bodies,
                times=times,
            )
    assert len(groups) == 300
    return groups


def compare():
    hashes = json.loads((UP / "breadth/results/inputs.json").read_text())
    for name in ("Accurate_Retrieval.parquet", "long-s-mirror.json", "long-m.json"):
        assert sha(W / name) == hashes[name]
    assert len(byid(OUT / "answer-conversational.jsonl.gz")) == 300
    recorded = byid(OUT / "dual-small.jsonl.gz")
    shared = index()
    compressed = {}
    with (W / "long-s-mirror.json").open("rb") as f:
        for i, r in enumerate(ijson.items(f, "item")):
            title = r["question_id"]
            if title not in shared:
                continue
            src = shared[title]
            q = r["question"]
            assert src["full"].endswith(q) and recorded[str(i)]["question"] == digest(q)
            turns = r["haystack_sessions"]
            targets = set(r["answer_session_ids"])
            required = {
                key(h): t
                for k, h, t in zip(
                    r["haystack_session_ids"], turns, r["haystack_dates"], strict=True
                )
                if k in targets
            }
            assert set(required) == src["metadata"]
            included = required.keys() & src["bodies"]
            a = as_time(r["question_date"])
            b = as_time(src["stamp"])
            pairs = [(as_time(required[k]), src["times"][k]) for k in included]
            same = sum(x == y for x, y in pairs)
            calendar = sum(x.date() == y.date() for x, y in pairs)
            delta = sum(a.date() - x.date() == b.date() - y.date() for x, y in pairs)
            compressed[title] = dict(
                key=str(i),
                mab=src["key"],
                question=digest(q),
                skip=title.endswith("_abs"),
                small=len(turns),
                combined=len(src["bodies"]),
                targets=len(required),
                present=len(included),
                same_target_time=same,
                same_date=calendar,
                same_offset=delta,
                same_day=a.date() == b.date(),
                same_time=a == b,
                earlier=b < a,
                temporal=r["question_type"] == "temporal-reasoning",
            )
    assert compressed.keys() == shared.keys()
    seen = set()
    with (W / "long-m.json").open("rb") as f:
        for i, r in enumerate(ijson.items(f, "item")):
            item = r["question_id"]
            if item in compressed:
                t = compressed[item]
                assert item not in seen and digest(r["question"]) == t["question"]
                seen.add(item)
                t["medium_key"] = str(i)
                t["same_mab_in_medium"] = shared[item]["stamp"] == r["question_date"]
    assert seen == shared.keys()
    records = list(compressed.values())
    archive("overlap", records)
    for name in [
        "same_day",
        "same_time",
        "earlier",
        "same_mab_in_medium",
        "temporal",
        "targets",
        "present",
        "same_target_time",
    ]:
        print(name, sum(x[name] for x in records))


if __name__ == "__main__":
    compare()
