"""Recreate the synthetic cases without any model. No test-set rows are shipped in the results."""

from pathlib import Path
from collections import Counter
import argparse
import tempfile
import shutil
from fixtures import generate
from scoreboard import HERE, p, check, check_run, seal


def audit(folder, simulation=False):
    cfg = p.read(folder / "protocol.json")
    seeds = cfg["seeds"]
    check(
        cfg["smoke"] == simulation
        and (simulation or len(seeds) == cfg["plan"]["seeds"])
        and len(set(seeds)) == len(seeds),
        "hold-out seeds",
    )
    check(p.read(folder / "finish.json")["runs"] == 2 * len(seeds), "incomplete")
    for name, h in cfg["ascent"].items():
        check(p.sha(HERE / name) == h, "transfer source changed " + name)
    proof = p.read(folder / "readback.json")
    arms = {"wide": [], "selected": []}
    figures = []
    for i, seed in enumerate(seeds):
        ref = []
        with tempfile.TemporaryDirectory() as tmp:
            for stage in (0, 1):
                _, _, cases, rows, mapping = generate(seed, stage, Path(tmp))
                figures.append(
                    dict(
                        trial=i,
                        stage=stage,
                        rows=p.fingerprint(rows),
                        cases=p.fingerprint(cases),
                        assignment=p.fingerprint(mapping),
                    )
                )
                ref.extend(
                    dict(
                        qid=c["question_id"],
                        question=p.fingerprint(c["question"]),
                        tag=c["difficulty"],
                    )
                    for c in cases
                )
        for name in arms:
            lab = f"{name}-{i}"
            run = p.read(folder / (lab + ".json.gz"))
            check(
                proof[lab]["matched"] == run["queries"]
                and not proof[lab].get("no_table_read")
                and not proof[lab].get("unreproduced_submission"),
                "transfer audit",
            )
            spec = dict(cfg["selected"], name=name)
            entries = check_run(
                run, spec, i, ref, proof[lab], {}, simulation=simulation
            )
            arms[name].extend(dict(r, topic=q["tag"]) for r, q in zip(entries, ref))
    check(figures == cfg["fixtures"], "generator drift")

    def count(rows):
        return dict(
            count=len(rows),
            correct=sum(r["correct"] for r in rows),
            queries=sum(len(r["queries"]) for r in rows),
            empty=sum(not r["automatic"] for r in rows),
        )

    summary = {}
    for name, rows in arms.items():
        turns = [t for r in rows for t in r["turns"]]
        summary[name] = dict(
            **count(rows),
            model_calls=len(turns),
            total_tokens=sum(t.get("total_tokens", 0) for t in turns),
            missing_usage=sum("total_tokens" not in t for t in turns),
            errors=dict(Counter(t["error"] for t in turns if "error" in t)),
            before=count([r for r in rows if r["n"] <= 20]),
            after=count([r for r in rows if r["n"] > 20]),
            runs=[count(rows[i : i + 40]) for i in range(0, len(rows), 40)],
            by_topic={
                k: count([r for r in rows if r["topic"] == k])
                for k in cfg["plan"]["labels"]
            },
        )

    def compare(pairs):
        return dict(
            n=len(pairs),
            improved=sum(a["correct"] and not b["correct"] for a, b in pairs),
            regressed=sum(b["correct"] and not a["correct"] for a, b in pairs),
        )

    pairs = list(zip(arms["selected"], arms["wide"]))
    return dict(
        arms=summary,
        paired=compare(pairs),
        by_topic={
            k: compare([z for z in pairs if z[0]["topic"] == k])
            for k in cfg["plan"]["labels"]
        },
    )


def run(folder, smoke=False, publish=False):
    outcome = audit(folder, smoke)
    if smoke:
        print("synthetic pipeline checked")
        return
    if publish:
        p.write(folder / "results.json", outcome)
        with (folder / "evidence.sha256").open("x") as f:
            f.write(seal(folder))
        target = HERE / "shifted"
        expected = {"protocol.json", "finish.json", "readback.json", "results.json"}
        expected |= {f"{arm}-{i}.json.gz" for arm in outcome["arms"] for i in range(3)}
        check(
            expected == {f.name for f in folder.glob("*.json*")}, "unrecognized files"
        )
        target.mkdir()
        for name in expected | {"evidence.sha256"}:
            shutil.copyfile(folder / name, target / name)
        return run(target)
    check(
        p.read(folder / "results.json") == outcome
        and (folder / "evidence.sha256").read_text() == seal(folder),
        "generated result changed",
    )
    for key, v in outcome["arms"].items():
        print(key, v["correct"], v["count"], v["queries"], v["total_tokens"])
    return outcome


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path, nargs="?", default=HERE / "shifted")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    run(a.folder, a.smoke, a.publish)
