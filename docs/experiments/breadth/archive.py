"""Build a public evidence bundle from a completed private experiment directory."""

from pathlib import Path
import json, gzip, hashlib, os, shutil

W = Path(os.environ["BENCH_ROOT"])
B = W / "host/docs/experiments/benchmark"
out = Path(os.environ["EVIDENCE_OUT"])
out.mkdir(parents=True, exist_ok=False)


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(name, v):
    (out / name).write_text(json.dumps(v, indent=2, sort_keys=True) + "\n")


def pack(p, name):
    (out / (name + ".gz")).write_bytes(gzip.compress(p.read_bytes(), mtime=0))


for name in ["small", "medium", "mab-grade", "loco-grade", "targeted-grade"]:
    p = W / (name + ".jsonl")
    for r in map(json.loads, p.read_text().splitlines()):
        assert not set(r) & {
            "question",
            "answer",
            "prediction",
            "prompt",
            "messages",
            "text",
        }
        assert not r.get("error")
    pack(p, p.name)
for key in ["study", "band", "cards"]:
    for suffix in ["0", "1", "list"]:
        p = W / f"{key}-{suffix}.json"
        shutil.copy(p, out)
for name in ["flat.json", "paired-vendor.json", "paired-408.json", "selection.json"]:
    shutil.copy(W / name, out)
for label in ["embedded01", "extracted01", "vendored01"]:
    for name in ["metrics.json", "protocol.json", "finish.json", "evidence.sha256"]:
        pack(B / "runs" / label / name, label + "-" + name)
board = json.loads((W / "cl-board.json").read_text())
tasks = board["task_summary"]
leaders = {}
for task in {x["task"] for x in tasks}:
    best = max((x for x in tasks if x["task"] == task), key=lambda x: x["reward_mean"])
    leaders[task] = {
        k: best[k]
        for k in ["run_name", "n_runs", "n_instances", "reward_mean", "reward_se"]
    }
save(
    "reference.json",
    dict(date=board["last_updated"], leaders=leaders, overall=board["leaderboard"][0]),
)
db = json.loads((B / "ascent/summary.json").read_text())


def locate(x):
    if isinstance(x, dict):
        if (
            "challenge" in x
            and isinstance(x["challenge"], dict)
            and "scores" in x["challenge"]
        ):
            return x["challenge"]
        for v in x.values():
            if found := locate(v):
                return found


save(
    "historical.json",
    {
        k: locate(db)[k]
        for k in ["batch", "scores", "mean", "sem", "correct", "model_calls"]
    },
)
inputs = [
    W / x
    for x in [
        "long-s-mirror.json",
        "long-m.json",
        "cl-board.json",
        "loco/data/locomo10.json",
        "model.onnx",
        "tokenizer.json",
        "entity2id.json",
    ]
] + sorted(W.glob("*.parquet"))
hashes = {p.name: sha(p) for p in inputs}
hashes["model.gguf"] = sha(Path(os.environ["LOCAL_GGUF"]))
save("inputs.json", hashes)
(out / "SHA256SUMS").write_text(
    "".join(f"{sha(p)}  {p.name}\n" for p in sorted(out.iterdir()))
)
