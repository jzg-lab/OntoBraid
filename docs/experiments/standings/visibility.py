"""Is the reference answer present in the actual evidence? No re-selection or re-generation."""

import json
import re
import sys

import pyarrow.parquet as pq
from references import soup
from measure import UP, W, OUT, sha, put, archive, byid, digest, previous

sys.path.insert(1, str(UP / "relations"))
from lab import INSTRUCTIONS
from audit import audited
from utils.eval_other_utils import normalize_answer

PREFIX = "Use the excerpts to answer. Give a short phrase, no explanation.\n"


def evidence(text, gold):
    value = normalize_answer(text)
    targets = {normalize_answer(t) for t in gold}
    assert targets and "" not in targets
    return dict(
        visible=any(t in value for t in targets),
        phrase=any((" " + t + " ") in (" " + value + " ") for t in targets),
        context=digest(text),
        characters=len(text),
    )


def paper():
    hashes = json.loads((OUT / "references.json").read_text())["hashes"]
    assert sha(W / "sources/2612.13756.html") == hashes["sea"]
    content = " ".join(soup("2612.13756").find(id="A4.T11").stripped_strings)
    compared = {}
    for group, task in [
        ("doc_single", "SH-QA"),
        ("fc_single", "FC-SH"),
        ("fc_multi", "FC-MH"),
    ]:
        compared[group] = {}
        for reference in [
            "SeaMem",
            "w/o source-derived structure",
            "w/o Planner",
            "Top-10 records",
            "BM25-45k",
            "Long-context",
        ]:
            found = re.findall(
                re.escape(task + " " + reference)
                + r" ([\d.]+) ([\d.]+) ([\d.]+|n\.a\.) (\d+) / (\d+) ([\d,]+)",
                content,
            )
            ((d, p, n, miss, wrong, tokens),) = found
            compared[group][reference] = dict(
                visible=float(d),
                conditional=float(p),
                other=None if n == "n.a." else float(n),
                not_offered=int(miss),
                wrong=int(wrong),
                tokens=int(tokens.replace(",", "")),
            )
    return compared


def documents():
    full = byid(OUT / "documents.jsonl.gz")
    sets = {a: byid(W / (a + ".jobs")) for a in ("fragment", "record", "both", "link")}
    blocks = pq.read_table(
        W / "Accurate_Retrieval.parquet",
        columns=["questions", "answers", "metadata.source"],
    ).to_pylist()
    for i, block in enumerate(blocks):
        if block["source"] != "ruler_qa1_197K":
            continue
        for j, (question, answers) in enumerate(
            zip(block["questions"], block["answers"], strict=True)
        ):
            key = f"Accurate_Retrieval.{i}.{j}"
            assert full[key]["question"] == digest(question)
            suffix = (
                "\nQuestion: "
                + question.split("Now Answer the Question:")[-1].strip()
                + "\nAnswer:"
            )
            out = {}
            for a, jobs in sets.items():
                job = jobs[key]
                prompt = job["prompt"]
                assert prompt.startswith(PREFIX) and prompt.endswith(suffix)
                assert (
                    digest(prompt) == job["request"] == full[key]["out"][a]["request"]
                )
                out[a] = evidence(prompt[len(PREFIX) : -len(suffix)], answers) | dict(
                    direct=False
                )
            yield dict(key=key, group="doc_single", out=out)


def facts():
    full = byid(OUT / "facts.jsonl.gz")
    old = byid(previous("live-paths", "questions"))
    sets = {a: byid(W / (a + ".jobs")) for a in ("live", "priority", "focused")}
    for key, record in audited().items():
        if not record["dataset"].endswith("_262k"):
            continue
        out = {}
        for a in ("live", "priority", "loose", "closed"):
            program = a in ("closed", "loose")
            current = full[key]["out"][a] if program else old[key]["out"][a]
            direct = current["request"] is None
            original = ("terminal" if direct else "priority") if program else a
            before = old[key]["out"][original]
            assert all(
                before[k] == current[k]
                for k in ("hit", "strict", "response", "request")
            )
            job = sets["focused" if direct else original][key]
            assert before["context"] == digest(job["ids"])
            if not direct:
                assert job["request"] == current["request"]
            prompt = job["prompt"]
            assert digest(prompt) == job["request"] and prompt.startswith(INSTRUCTIONS)
            body, question = prompt[len(INSTRUCTIONS) :].rsplit("\nQuestion: ", 1)
            assert digest(question.removesuffix("\nAnswer:")) == old[key]["question"]
            out[a] = evidence(body, record["answer"]) | dict(
                direct=direct, covered=before["coverage"]
            )
        label = "fc_multi" if "_mh_" in record["dataset"] else "fc_single"
        yield dict(key="Conflict_Resolution." + key, group=label, out=out)


if __name__ == "__main__":
    ref = paper()
    rows = [*documents(), *facts()]
    assert len(rows) == len({r["key"] for r in rows}) == 300
    archive("visibility", rows)
    put("delivery-paper", ref)
