"""Independent audit of published outputs. Never imported from a selection stage.

Source and ordinal are checked where a question ID is missing. Do not equate
that with matching text hashes. Never use public reports to label our answers.
"""

import collections
import io
import json
import re
import sys
from contextlib import redirect_stdout

import pyarrow.parquet as pq
from measure import UP, W, archive, byid, digest, load, previous, put, sha

sys.path.insert(1, str(W / "mab"))
from utils.eval_other_utils import post_process

S = W / "sources"
PUBLIC = {
    "loomcr": "3e646ff1d1cad141085254a651b6ee671bdc5dde068cd3651e9df9567b398ac5",
    "loomr": "79ac87eaede26d41dc6955946bc619a4c4a1ad5db0a24421299df4ea3cd7051a",
    "loomttl": "be250852041e275c4a7ff5d71c9269ceba9caa277a9f25651f08885c8dc8292a",
    "loomsrc": "3c6db61aff2ab529b1be8e6bab47d57f30d5d26c5eff1b56b4a49d7532a1113d",
    "loomreport": "7c04225af41188bbf8f3f53cd3373e78aad63f83b94b713fe7e932638aa0e9e7",
    "longsha": "faa2b703d59569971b297b7f49b1950cc6066922f728cd05425d11c05c59cb1f",
}
LONG = {
    "longjudgments": "predictions_and_judgments.sanitized.jsonl",
    "longlock": "RUN_LOCK.sanitized.json",
    "longreport": "FINAL_REPORT.sanitized.json",
}
# Explicit 262k identifiers in the publisher's correction on issue 28.
CONTEXT = {
    "mab-cr-1119edcd": "factconsolidation_sh_262k",
    "mab-cr-30807543": "factconsolidation_mh_262k",
    "mab-ar-db1fcc32": "ruler_qa1_197K",
    "mab-ttl-539d1102": "icl_banking77_5900shot_balance",
}


def source(name):
    return S / ("extra-" + name + ".txt")


def verify_inputs():
    assert all(sha(source(k)) == v for k, v in PUBLIC.items())
    manifest = dict(
        line.split("  ")[::-1] for line in source("longsha").read_text().splitlines()
    )
    verified = dict(PUBLIC)
    for k, v in LONG.items():
        h = sha(source(k))
        assert h == manifest["memoryagentbench/" + v]
        verified[k] = h
    assert (
        json.loads(source("longreport").read_text())["canonical_conventions"][
            "population"
        ]
        == 2071
    )
    return verified


def questions():
    rows = collections.defaultdict(list)
    inputs = json.loads((UP / "breadth/results/inputs.json").read_text())
    for name in (
        "Accurate_Retrieval",
        "Test_Time_Learning",
        "Long_Range_Understanding",
        "Conflict_Resolution",
    ):
        path = W / (name + ".parquet")
        assert sha(path) == inputs[path.name]
        table = pq.read_table(path, columns=["metadata.source", "questions", "answers"])
        for i, block in enumerate(table.to_pylist()):
            for j, (q, gold) in enumerate(
                zip(block["questions"], block["answers"], strict=True)
            ):
                rows[block["source"]].append((f"{name}.{i}.{j}", digest(q), gold))
    return rows


def published():
    items = collections.defaultdict(list)
    seen = set()
    for t in load(source("longjudgments")):
        assert t["item_id"] not in seen
        seen.add(t["item_id"])
        if t["sub_source"].startswith(("longmemeval", "infbench")):
            continue
        assert t["judge_model"] == "deterministic"
        items["long", t["sub_source"]].append((t["prediction"], t["judge_score"]))
    assert len(seen) == 2071
    for name in ["loomcr", "loomr", "loomttl"]:
        part = load(source(name))
        assert len(part) == (800 if name == "loomcr" else 100)
        for t in part:
            if t["context_id"] not in CONTEXT:
                assert name == "loomcr" and t["chunks"] < 508
                continue
            group = CONTEXT[t["context_id"]]
            records = items["loom", group]
            assert t["question_idx"] == len(records)
            records.append(
                (t["prediction"], t["accuracy" if name == "loomttl" else "sub_em"])
            )
    return items


def score():
    data = verify_inputs()
    raw = questions()
    base = byid(previous("breadth", "mab-grade"))
    labels = byid(W / "letter.jobs")
    archive_rows = []
    for (team, group), entries in published().items():
        for (text, reported), (key, q, gold) in zip(entries, raw[group], strict=True):
            orig = base[key]
            assert orig["group"] == group
            metric = orig["metric"]

            def grade(answer):
                with redirect_stdout(io.StringIO()):
                    stats, _ = post_process(
                        {"output": answer}, gold, {"sub_dataset": group}
                    )
                return stats

            primary = grade(text)
            values = dict(raw=float(primary[metric]), reported=float(reported))
            if team == "loom":
                # Strip inline provenance exactly as their script does.
                plain = re.sub(r"\[[^\]\n]+\]", " ", text)
                scored = grade(plain)
                values.update(
                    clean=float(scored[metric]),
                    contained=float(scored["substring_exact_match"]),
                    exact=float(scored["exact_match"]),
                )
            elif group.startswith("icl"):
                match = re.fullmatch(r"label: (\d+)", text)
                assert match
                values.update(field=float(grade(match[1])[metric]))
            elif group == "detective_qa":
                answer = json.loads(text)["answer"]
                assert re.match(r"^[A-D]\. ", answer)
                option = labels[key]["labels"][answer[0]]
                values.update(
                    field=float(grade(answer)[metric]),
                    expanded=float(grade(option)[metric]),
                )
            elif group.startswith("recsys"):
                values["ten"] = float(primary["recsys_recall@10"])
            else:
                values["exact"] = float(primary["exact_match"])
            archive_rows.append(
                dict(
                    key=team + "." + key,
                    group=group,
                    question=q,
                    metric=metric,
                    values=values,
                )
            )
        print(
            team,
            group,
            {
                k: round(sum(t["values"][k] for t in archive_rows[-len(entries) :]), 4)
                for k in values
            },
            flush=True,
        )
    assert len(archive_rows) == 1671 + 400
    archive("published", archive_rows)
    put("published-files", data)


if __name__ == "__main__":
    score()
