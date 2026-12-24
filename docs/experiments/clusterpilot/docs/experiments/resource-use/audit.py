"""Replay all frozen records, never calling a model. --write only updates derived reports."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from online import ROOT

# isort: split
import client
import copy_check
import delivery
import intent_check
import local_checks
import page_check
from trials import RETRY
from view import javascript

DATA = ROOT / "evidence"
LOCAL = ROOT / "local"
FROZEN = {
    "copy-first": 46,
    "copy-guided": 23,
    "copy-local": 23,
    "page-first": 36,
    "page-second": 18,
    "page-local": 18,
    "page-json": 18,
    "page-crowd-sol": 9,
    "page-crowd-astra": 9,
    "page-crowd-retry": 2,
    "entry-local": 40,
    "gate-local": 60,
    **{
        f"{group}-{model}": n
        for group, n in [("intent", 12), ("holdout", 8), ("menu", 20)]
        for model in ("local", "sol", "astra")
    },
}


def load(path):
    return json.loads(path.read_text())


def score(path, full=True):
    r = load(path)
    assert r["model"] == r["job"]["model"] and r["case"] == r["job"]["case"]
    assert path.stem == f"{r['index']:03}"
    assert not any(
        x in path.read_text()
        for x in ("sk-", "Bearer ", "reasoning_content", "/Users/")
    )
    tokens = Counter()
    for t in r["turns"]:
        u = t["usage"]
        assert u["served"] == r["model"]
        assert u["total_tokens"] == u["completion_tokens"] + u["prompt_tokens"]
        tokens.update(
            {k: u[k] for k in ("total_tokens", "prompt_tokens", "completion_tokens")}
        )
    if "retry_of" in r["job"]:
        old = load(DATA / r["job"]["retry_of"])
        assert old["status"] in RETRY and r["job"] == dict(
            old["job"], retry_of=r["job"]["retry_of"]
        )
        assert old["task"] != r["task"]
    group = r["job"].get("interface", r["experiment"])
    if group == "pages":
        result = page_check.verify_page(r) if full else page_check.citations(r)
    elif group == "entry":
        result = page_check.check_entry(r, full)
    elif group == "copies":
        result = copy_check.replay(r) if full else copy_check.score(r)
        result["rejected"] = sum(
            t.get("reply", {}).get("error") == "outside_request" for t in r["turns"]
        )
        assert result["rejected"] == result["wrong_read"]
    else:
        result = intent_check.verify(r, full)
    return {
        "file": str(path.relative_to(ROOT)),
        "batch": path.parent.name,
        "group": group,
        "model": r["model"],
        "local": bool(r.get("local")),
        "case": r["case"],
        "seed": r["job"]["seed"],
        "shape": r["job"].get("shape"),
        "status": r["status"],
        "calls": len(r["turns"]),
        "input": tokens["prompt_tokens"],
        "output": tokens["completion_tokens"],
        "tokens": tokens["total_tokens"],
        "ms": r["elapsed_ms"],
        "bytes": r["bytes"],
        "tools": r["tools"],
        "scans": r.get("scans", r.get("plan", {}).get("scans", 0)),
        "delivery_ms": r.get("delivery_ms"),
        "raw_links": r.get("raw_links"),
        "shown_links": r.get("shown_links"),
        **result,
    }


def migration_checks():
    ack = load(LOCAL / "client.json")
    assert client.verify(client.simulate(client.cases()), ack["browser_ack"]) == ack
    assert sum(r["native"] for r in page_check.archived()) == 44
    records = delivery.replay()
    assert len(records) == 8 and records == load(LOCAL / "delivery.json")
    for r in records:
        final = r["program_continuation"]
        if final["status"] == "not_started":
            assert r["source"] == "full-A-2.json"
            continue
        assert final["status"] == "complete"
        out = final["result"]
        names = {o[0]: o[2] for o in out["objects"]}
        edges = {ref: (names[s], names[d]) for ref, s, k, d in out["links"]}
        targets = dict(page_check.EXPECTED["small"])
        if r["source"].startswith("limited"):
            targets.pop("展厅预览")
            assert "展厅预览" not in names.values()
        assert {x["project"] for x in out["answer"]} == targets.keys()
        for item in out["answer"]:
            chain = [item["project"], *targets[item["project"]], "归档库"]
            assert [edges[ref] for ref in item["via"]] == list(zip(chain, chain[1:]))
    assert local_checks.checks() == load(LOCAL / "checks.json")
    assert intent_check.alternatives(ROOT) == load(LOCAL / "typed-replay.json")


def scans(path):
    rows = load(path)
    assert len(rows) == 290 and all(row["us"] >= 0 for row in rows)
    return [{k: v for k, v in r.items() if k != "us"} for r in rows]


def hashes():
    entries = (ROOT / "evidence.sha256").read_text().splitlines()
    archived = {
        f"evidence/{tag}/{index:03}.json"
        for tag, count in FROZEN.items()
        for index in range(count)
    }
    archived.update(
        str(p.relative_to(ROOT)) for p in (ROOT / "availability/routes").glob("*.json")
    )
    archived.update(
        f"local/{name}.json"
        for name in ("scan", "scan-edge-set", "checks", "delivery", "typed-replay")
    )
    archived.update(("local/client.json", "local/client.png"))
    assert len(entries) == len(archived) == 434
    for line in entries:
        digest, path = line.split("  ", 1)
        archived.remove(path)
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path


def audit(full):
    hashes()
    assert scans(LOCAL / "scan-edge-set.json") == scans(LOCAL / "scan.json")
    if full:
        migration_checks()
    result = []
    for tag, count in FROZEN.items():
        files = sorted((DATA / tag).glob("*.json"))
        assert len(files) == count, tag
        metrics = [score(f, full) for f in files]
        print(tag, sum(x["correct"] for x in metrics), "/", count, flush=True)
        result.extend(metrics)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--batch", help="verify a new batch instead of the archived series"
    )
    parser.add_argument(
        "--scan", type=Path, help="compare a new scan file ignoring timing"
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions required")
    if args.batch:
        folder = (DATA / args.batch).resolve()
        assert folder.parent == DATA and folder.is_dir()
        files = sorted(folder.glob("*.json"))
        assert files, folder
        for file in files:
            print(file.name, score(file)["correct"])
        return
    if args.scan:
        assert scans(args.scan) == scans(LOCAL / "scan.json")
        print("All 290 scan records agree apart from timing.")
        return
    rows = audit(True)
    from render import markdown

    follow = page_check.followups(rows)
    assert len(follow) == 110
    pairs = copy_check.pairs(ROOT, rows)
    for path, value in [
        (ROOT / "results.md", markdown(rows, pairs)),
        (LOCAL / "pairs.json", json.dumps(pairs, ensure_ascii=False, indent=2) + "\n"),
        (ROOT / "records.js", javascript(rows, follow)),
        (
            LOCAL / "follow.json",
            json.dumps(follow, ensure_ascii=False, indent=2) + "\n",
        ),
        (LOCAL / "metrics.json", json.dumps(rows, ensure_ascii=False, indent=2) + "\n"),
    ]:
        if args.write:
            path.write_text(value)
        else:
            assert path.read_text() == value, path
    print(
        "Verified",
        len(rows),
        "model sessions; all receipt, delivery and traversal checks passed.",
    )


if __name__ == "__main__":
    main()
