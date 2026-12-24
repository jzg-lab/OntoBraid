"""Freeze counts, hashes and actual billed-by-token equivalents for local inference only."""

import gzip
import json
from statistics import mean, stdev

from measure import W, UP, HERE, put, predictset, byid, sha

BATCHES = {
    "polarity": ["inverted", "binary"],
    "listwise": ["listwise"],
    "turn-index": ["turn-index"],
    "turns": ["own", "wide", "date", "brief", "linked", "joined", "merged", "computed"],
    "ten": ["ten_plain", "ten_date", "ten_merged", "ten_computed"],
    "rank-small": ["rank-small"],
    "rank-medium": ["rank-medium"],
    "minimal": ["minimal"],
    "extract": ["extract"],
    "form": ["form"],
    "repeat": ["repeat"],
    "projected": ["projected"],
    "rotate": ["rotate"],
    "crossing": ["crossing"],
    "binding": ["attribution", "speakers", "calendar", "opinion"],
    "chronological": ["chronological"],
    "dialogues": ["direct", "hybrid", "nearby", "dated"],
    "nonlinear": ["nonlinear"],
    "controls": ["controls"],
    "second": ["second"],
    "recheck": ["closed", "loose"],
    "retrieval": ["fragment", "record", "both", "link"],
    "mystery": ["verbatim", "letter", "balanced"],
    "observations": ["notes", "sources"],
    "named": ["personal", "grounded"],
    **{
        "answer-" + name: [name]
        for name in ["small-qa", "medium-qa", "conversational", "narrative"]
    },
}


def describe(tag, arms):
    inputs, outs = predictset(tag, arms)
    records = list(outs.values())
    limits = {}
    for group in inputs.values():
        for job in group.values():
            key = job["request"]
            limit = job.get("limit", 20)
            assert limits.setdefault(key, limit) == limit
    cap = 16384 if tag in ("answer-narrative", "listwise") else 4096
    log = W / (tag + "-server.log")
    assert "n_ctx_slot = " + str(cap) in log.read_text()
    for r in records:
        u = r["usage"]
        assert u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"]
        assert u["prompt_tokens"] + limits[r["request"]] <= cap
        assert u["completion_tokens"] <= limits[r["request"]]
        assert r["finish"] in ("stop", "length") and r["ms"] >= 0
    return dict(
        jobs={a: len(x) for a, x in inputs.items()},
        unique=len(outs),
        total_tokens=sum(r["usage"]["total_tokens"] for r in records),
        generated=sum(r["usage"]["completion_tokens"] for r in records),
        elapsed_requests_ms=sum(r["ms"] for r in records),
        capacity=cap,
        maximum=max(r["usage"]["total_tokens"] for r in records),
        empty=sum(not r["prediction"].strip() for r in records),
        length=sum(r["finish"] == "length" for r in records),
        input_hashes=json.loads((W / (tag + "-inputs.json")).read_text()),
        predictions=sha(W / (tag + "-pred.jsonl")),
    )


def database_models():
    """Check every archived model index. These calls predate this local run."""
    root = W / "host/docs/experiments/benchmark/ascent"
    summary = json.loads((root / "summary.json").read_bytes())["arms"]
    reference = None
    results = {}
    for name in ("notes", "challenge", "flash1017", "pro0813", "flash0731"):
        stats = summary[name]
        folder = root / {"notes": "round6", "challenge": "roundchallenge"}.get(
            name, "round7"
        )
        assert folder.name == stats["batch"]
        checks = dict(
            line.split("  ")[::-1]
            for line in (folder / "evidence.sha256").read_text().splitlines()
        )
        for path in ["protocol.json", *(f"{name}-{i}.json.gz" for i in range(5))]:
            assert sha(folder / path) == checks[path]
        cfg = json.loads((folder / "protocol.json").read_bytes())
        for path in ("field_notes.py", "gateway.py", "checked.py", "client.py"):
            assert cfg["ascent"][path] == sha(root / path)
        trials = [
            json.loads(gzip.decompress((folder / f"{name}-{i}.json.gz").read_bytes()))
            for i in range(5)
        ]
        rows = []
        for i, t in enumerate(trials):
            assert t["index"] == i and t["arm"] == name and len(t["rows"]) == 40
            reward = sum(r["correct"] * (1 - len(r["queries"]) / 15) for r in t["rows"])
            assert abs(reward - stats["scores"][i]) < 1e-8
            rows.extend(t["rows"])
        if reference is None:
            reference = rows
        assert len({r["question"] for r in rows}) == 40
        assert [r["question"] for r in rows] == [r["question"] for r in reference]
        calls = [c for r in rows for c in r["turns"]]
        [index] = {t["model"] for t in calls}
        assert 0 <= index < len(cfg["models"])
        assert len(calls) == stats["model_calls"]
        assert sum("error" in t for t in calls) == stats["model_errors"]
        assert sum(r["correct"] for r in rows) == stats["correct"]
        assert abs(mean(stats["scores"]) - stats["mean"]) < 1e-8
        assert abs(stdev(stats["scores"]) / 5**0.5 - stats["sem"]) < 1e-8
        results[name] = dict(
            model=cfg["models"][index],
            protocol=sha(folder / "protocol.json"),
            correct=stats["correct"],
            mean=stats["mean"],
            sem=stats["sem"],
            calls=len(calls),
            errors=stats["model_errors"],
            gained=sum(
                b["correct"] and not a["correct"]
                for a, b in zip(reference, rows, strict=True)
            ),
            lost=sum(
                a["correct"] and not b["correct"]
                for a, b in zip(reference, rows, strict=True)
            ),
        )
    return results


def run():
    schedule = {tag: describe(tag, arms) for tag, arms in BATCHES.items()}
    for lock in [
        "followup-lock.json",
        "minimal-lock.json",
        "form-lock.json",
        "repeat-lock.json",
        "retention-lock.json",
        "turn-index-lock.json",
        "turns-lock.json",
        "ten-lock.json",
        "joint-lock.json",
        "calendar-lock.json",
        "small-chunks-lock.json",
        "medium-chunks-lock.json",
    ]:
        for name, h in json.loads((HERE / lock).read_bytes()).items():
            assert sha(W / name) == h, name
    model = json.loads((UP / "relations/results/host.json").read_text())[
        "graphbaseline"
    ]["model"]
    root = W / "host/artifacts/resource-pilot/runtime"
    assert model["weights"] == sha(root / "model.gguf") and model["runtime"] == sha(
        root / "bin/llama-server"
    )
    with (root / "model.gguf").open("rb") as f:
        header = f.read(1024)
    assert b"qwen2.5-1.5b-instruct" in header
    assert (
        b"general.file_type" + (4).to_bytes(4, "little") + (15).to_bytes(4, "little")
        in header
    )
    source = json.loads((UP / "breadth/results/inputs.json").read_text())
    for p, h in source.items():
        if p == "model.gguf":
            continue
        assert sha(W / ("cl.json" if p == "cl-board.json" else p)) == h
    for p in ["events", "movies", "categories"]:
        assert (
            len(byid(W / (p + ".private")))
            == {"events": 1500, "movies": 200, "categories": 500}[p]
        )
    put(
        "inventory",
        dict(
            batches=schedule,
            model={
                k: model[k] for k in ["weights", "runtime", "version", "temperature"]
            }
            | dict(name="Qwen2.5-1.5B-Instruct", quantization="Q4_K_M"),
            historical_database=database_models(),
            seed=42,
            extras={p: sha(W / p) for p in ["paper-m.json", "second.parquet"]},
            later_sources={
                p: sha(W / "sources" / p)
                for p in [
                    "2604.02431v1.html",
                    "memoreal.html",
                    "memoreal-script.json",
                    "remem.html",
                    "extra-papr_rank.txt",
                    "extra-papr_rubric.txt",
                ]
            },
            source=source,
        ),
    )
    print(
        "local inference",
        sum(x["unique"] for x in schedule.values()),
        sum(x["total_tokens"] for x in schedule.values()),
    )


if __name__ == "__main__":
    run()
