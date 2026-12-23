"""Bind the program, committed judge and private sources without bundling originals."""

import hashlib, json
from lab import W, HERE


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tree(p):
    return {
        str(f.relative_to(p)): sha(f)
        for f in sorted((p / "src").rglob("*"))
        if f.is_file()
    } | {"Cargo.toml": sha(p / "Cargo.toml")}


def provenance():
    src = tree(HERE.parents[2])
    assert src == tree(W / "host/node-rs/vendor/oh-my-brain")
    pairs = [
        "Conflict_Resolution.parquet",
        "hotpot.parquet",
        "hotpot-extra.parquet",
        "hpcode/hotpot_evaluate_v1.py",
        "mab/utils/audit_factconsolidation.py",
        "mab/utils/eval_other_utils.py",
        "mquake/datasets/MQuAKE-CF.json",
        "mquake/datasets/MQuAKE-CF-3k-v2.json",
        "cl/data/database_exploration/questions.json",
        "cl/data/database_exploration/questions_post_drift.json",
        "control/selection.json",
        "model.onnx",
        "tokenizer.json",
    ]
    return dict(
        files={k: sha(W / k) for k in pairs},
        engine=src,
        driver={
            tag: sha(W / (tag + "-driver.py"))
            for tag in ("validity1", "validity2", "validity3")
        },
    )


if __name__ == "__main__":
    (W / "inputs-public.json").write_text(
        json.dumps(provenance(), indent=2, sort_keys=True) + "\n"
    )
