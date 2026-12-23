"""Select evidence without gold fields or model outputs. Work only in BENCH_ROOT."""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "relations"))
from facts import Anchors, current, parse_log
from lab import W, digest, prompt, source, write
from rank import Lexical
from walk import order

HERE = Path(__file__).resolve().parent


def query(raw, roots, *flags):
    names = sorted({s for f in raw for s in (f.subject, f.value)})
    ids = {s: i + 1 for i, s in enumerate(names)}
    fields = {s: i + 1 for i, s in enumerate(sorted({f.attribute for f in raw}))}
    assert all(roots) and all(f.subject for f in raw)
    payload = {
        "roots": [ids[r] for r in roots],
        "nodes": len(ids),
        "edges": [
            [f.serial + 1, ids[f.subject], fields[f.attribute], ids[f.value]]
            for f in raw
        ],
    }
    exe = Path(
        os.environ.get("LIVE_BIN", HERE.parents[2] / "target/release/live-paths")
    )
    result = subprocess.run(
        [exe, *flags],
        input=json.dumps(payload).encode(),
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout)


def choose(paths, lexical):
    reach = {e for d, e in paths}
    assert reach
    return [e for e in order(paths, lexical, 4) if e in reach][:8]


def job(k, q, a, selection, facts):
    text = prompt(q, [facts[i] for i in selection])
    return {
        "key": k,
        "arm": a,
        "ids": selection,
        "request": digest(text),
        "prompt": text,
    }


def prepare():
    logs = []
    arms = {"live": [], "after": []}
    measures = []
    for i, row in enumerate(source()):
        assert set(row) == {"context", "questions"}
        raw = parse_log(row["context"])
        by_id = {f.serial: f for f in raw}
        active = current(raw)
        lexical = Lexical(active)
        lookup = Anchors(raw)
        roots = [lookup.find(q) for q in row["questions"]]
        outcomes = query(raw, roots)
        print(i, len(raw), len(active), len(outcomes), flush=True)
        for j, (q, root, results) in enumerate(
            zip(row["questions"], roots, outcomes, strict=True)
        ):
            k = f"{i}.{j}"
            paths = {a: r.pop("paths") for a, r in results.items()}
            assert paths["step"] == paths["checked"] == paths["strict"]
            live = paths["strict"]
            assert all(e in lexical.by_id for _, e in live)
            after = [(d, e) for d, e in paths["registered"] if e in lexical.by_id]
            ranking = lexical.rank(q)
            for a, path in [("live", live), ("after", after)]:
                selection = choose(path, ranking)
                arms[a].append(job(k, q, a, selection, by_id))
            logs.append(
                {
                    "key": k,
                    "root": root,
                    "paths": live,
                    "after": after,
                    "order": ranking,
                }
            )
            measures.append(
                {
                    "key": k,
                    "edges": len(raw),
                    "actual": len(active),
                    "live": digest(live),
                    "after": digest(after),
                    "paths": len(live),
                    "late_paths": len(after),
                    "modes": results,
                }
            )
    for arm, data in arms.items():
        assert len(data) == 800
        write(W / (arm + ".jobs"), data)
    write(W / "paths-local.jsonl", logs)
    write(W / "walks-measured.jsonl", measures)


if __name__ == "__main__":
    prepare()
