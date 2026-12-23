"""Score only after every model output and sentence pointer has been recorded."""

import ast
import io
import json
import math
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

from validation import METHODS

# isort: split
from lab import W, digest, unique
from transfer import from_shard

from grade import archive, sha


def ratio(tp, predicted, target):
    p = tp / predicted if predicted else 0.0
    r = tp / target if target else 0.0
    return p, r


def f1(p, r):
    return 2 * p * r / (p + r) if p + r else 0.0


def scores(pred, expected, chosen, want, normalize):
    a, b = normalize(pred), normalize(expected)
    hit = float(a == b)
    overlap = sum((Counter(a.split()) & Counter(b.split())).values())
    if a != b and ({a, b} & {"yes", "no", "noanswer"}):
        overlap = 0
    ap, ar = ratio(overlap, len(a.split()), len(b.split()))
    s, t = set(map(tuple, chosen)), set(map(tuple, want))
    sp, sr = ratio(len(s & t), len(s), len(t))
    exact = float(s == t)
    return {
        "em": hit,
        "f1": f1(ap, ar),
        "prec": ap,
        "recall": ar,
        "sp_em": exact,
        "sp_f1": f1(sp, sr),
        "sp_prec": sp,
        "sp_recall": sr,
        "joint_em": hit * exact,
        "joint_f1": f1(ap * sp, ar * sr),
        "joint_prec": ap * sp,
        "joint_recall": ar * sr,
    }


def evaluate(methods, plans, predictions, *, held_out=False):
    """Every trial uses the same upstream scorer with all its planned tasks."""
    scorer_root = W / "hpcode"
    rev = subprocess.check_output(
        ["git", "-C", scorer_root, "rev-parse", "HEAD"], text=True
    ).strip()
    assert rev == "3635853403a8735609ee997664e1528f4480762a"
    file = scorer_root / "hotpot_evaluate_v1.py"
    assert file.read_bytes() == subprocess.check_output(
        ["git", "-C", scorer_root, "show", rev + ":" + file.name]
    )
    sys.path.insert(0, str(scorer_root))
    import hotpot_evaluate_v1 as hp

    gold = []
    rows = []
    split = "unseen" if held_out else "dev"
    strategies = ("selected",) if held_out else ("selected", "first")
    for i, t in enumerate(
        from_shard(split, ["id", "type", "answer", "supporting_facts"])
    ):
        if held_out and str(i) not in plans:
            continue
        support = t["supporting_facts"]
        facts = list(zip(support["title"], support["sent_id"], strict=True))
        gold.append({"_id": t["id"], "answer": t["answer"], "supporting_facts": facts})
        record = plans[str(i)]
        rows.append(
            {
                "key": str(i),
                "question": record["question"],
                "group": t["type"],
                "out": {},
            }
        )
    assert (
        len(gold)
        == len(plans)
        == len({t["_id"] for t in gold})
        == (1200 if held_out else 7405)
    )
    actual = {}
    with tempfile.TemporaryDirectory() as temp:
        g = Path(temp) / "gold.json"
        p = Path(temp) / "answer.json"
        g.write_text(json.dumps(gold))
        for name in methods:
            actual[name] = {}
            for strategy in strategies:
                sums = Counter()
                submission = {"answer": {}, "sp": {}}
                for t, row in zip(gold, rows, strict=True):
                    info = plans[row["key"]]["out"][name]
                    pred = predictions[info["request"]]
                    text = pred["prediction"]
                    support = info[strategy]
                    submission["answer"][t["_id"]] = text
                    submission["sp"][t["_id"]] = support
                    m = scores(
                        text,
                        t["answer"],
                        support,
                        t["supporting_facts"],
                        hp.normalize_answer,
                    )
                    sums.update(m)
                    if strategy == "selected":
                        row["out"][name] = dict(
                            request=info["request"],
                            response=digest(text),
                            support=digest(support),
                            count=len(support),
                            finish=pred["finish"],
                            tokens=pred["usage"]["total_tokens"],
                            coverage={f[0] for f in t["supporting_facts"]}
                            <= set(info["titles"]),
                            **{
                                k: m[k]
                                for k in (
                                    "em",
                                    "f1",
                                    "sp_em",
                                    "sp_f1",
                                    "joint_em",
                                    "joint_f1",
                                )
                            },
                        )
                    else:
                        row["out"][name]["first"] = {
                            k: m[k] for k in ("sp_em", "sp_f1", "joint_em", "joint_f1")
                        }
                p.write_text(json.dumps(submission))
                with redirect_stdout(io.StringIO()) as buf:
                    hp.eval(str(p), str(g))
                result = ast.literal_eval(buf.getvalue())
                assert result.keys() == sums.keys()
                for key, value in result.items():
                    assert math.isclose(
                        value, sums[key] / len(gold), rel_tol=0.0, abs_tol=1e-12
                    ), (
                        key,
                        value,
                        sums[key] / len(gold),
                    )
                actual[name][strategy] = result
                print(
                    name,
                    strategy,
                    {
                        k: round(v * 100, 3)
                        for k, v in result.items()
                        if "f1" in k or "em" in k
                    },
                    flush=True,
                )
    return rows, {
        "upstream": rev,
        "scorer": sha(file),
        "shard": sha(W / ("hotpot-extra.parquet" if held_out else "hotpot.parquet")),
        "metrics": actual,
    }


def run(dest):
    assert not (W / "port").exists()
    plans = unique(W / "dev-support.jsonl")
    predictions = unique(W / "validation-pred.jsonl")
    assert len(plans) == 7405 and len(predictions) == 9348
    assert set(predictions) == {
        x["request"] for r in plans.values() for x in r["out"].values()
    }
    assert all(
        not v.get("error") and v["key"] == v["request"] for v in predictions.values()
    )
    manifests = json.loads((W / "validation-inputs.json").read_text())
    assert manifests == json.loads(
        Path(__file__).with_name("validation-inputs.json").read_text()
    )
    for name in METHODS:
        tag = "dev-" + name
        assert manifests[tag] == sha(W / (tag + ".jobs"))
        jobs = unique(W / (tag + ".jobs"))
        assert jobs.keys() == plans.keys()
        for key, job in jobs.items():
            assert (
                job["request"]
                == digest(job["prompt"])
                == plans[key]["out"][name]["request"]
            )
    rows, summary = evaluate(METHODS, plans, predictions)
    archive(dest, "validation", rows)
    with (dest / "validation.json").open("x") as f:
        json.dump(
            dict(
                **summary,
                unique=len(predictions),
                source=manifests,
                predicted=sha(W / "validation-pred.jsonl"),
                support=sha(W / "dev-support.jsonl"),
            ),
            f,
            sort_keys=True,
            indent=2,
        )
        f.write("\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
