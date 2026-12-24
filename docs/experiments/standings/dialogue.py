"""Compare locally grounded snippets. Retrieval never sees QA labels or evidence."""

import sys
from pathlib import Path
import re
import json
import hashlib

ROOT = Path(__file__).resolve().parent
sys.path.insert(1, str(ROOT.parent / "breadth"))
from shared import Pair, W, digest
from answer import dialogues


def rows():
    for ep in json.loads((W / "locomo10.json").read_text()):
        turns = []
        for k, ts in ep["conversation"].items():
            if not re.fullmatch(r"session_\d+", k):
                continue
            date = ep["conversation"][k + "_date_time"]
            for t in ts:
                text = t["speaker"] + ": " + t["text"] + " " + t.get("blip_caption", "")
                turns.append((t["dia_id"], k, date + " " + text, text))
        yield turns, [q["question"] for q in ep["qa"]]


def make():
    import numpy as np

    sys.path.insert(1, str(W / "host/docs/experiments/benchmark/official"))
    from recall import MiniLM

    manifest = json.loads((ROOT.parent / "breadth/results/inputs.json").read_text())
    for name in ["locomo10.json", "model.onnx", "tokenizer.json"]:
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == manifest[name]
    embed = MiniLM(W).embed
    old = Pair()
    frozen = {k: digest(p) for k, p, _, _ in dialogues(old)}
    old.close()
    rust = Pair()
    files = {
        a: (W / (a + ".jobs")).open("x")
        for a in ["direct", "hybrid", "nearby", "dated"]
    }
    n = 0
    for ix, (turns, questions) in enumerate(rows()):
        refs, sessions, docs, clean = zip(*turns, strict=True)
        vec = np.array([embed(s) for s in clean])
        cos = np.array([embed(q) for q in questions]) @ vec.T
        ranked = rust.rank(docs, questions, 35)
        for j, (q, (_, lex)) in enumerate(zip(questions, ranked, strict=True)):
            key = f"loco.{ix}.{j}"
            dense = np.argsort(-cos[j], kind="stable")[:35].tolist()
            scores = {}
            for order in [lex, dense]:
                for r, i in enumerate(order):
                    scores[i] = scores.get(i, 0) + 1 / (10 + r)
            top = sorted(scores, key=lambda i: -scores[i])[:5]
            neighbors = top.copy()
            for i in top:
                for p in (i - 1, i + 1):
                    if (
                        0 <= p < len(docs)
                        and sessions[i] == sessions[p]
                        and p not in neighbors
                    ):
                        neighbors.append(p)
            for mode, ids in [
                ("direct", lex[:5]),
                ("hybrid", top),
                ("nearby", neighbors[:11]),
                ("dated", neighbors[:11]),
            ]:
                ctx = "\n".join(docs[i][:1000] for i in sorted(ids))
                lead = (
                    "Use only the dated dialogue. Resolve relative dates from the speakers’ dates. "
                    "Answer in a short phrase or comma-separated list, no explanation. "
                    'If evidence is insufficient answer "Not mentioned".\n'
                )
                if mode == "dated":
                    lead = (
                        "Each entry begins with its timestamp and speaker. Use their words as evidence. "
                        "Distinguish what happened from what was planned, and who it happened to. "
                        "For when questions, use the speaker’s timestamp to convert relative times to dates. "
                        "Combine relevant details across entries. Return just a short answer, using commas for a list. "
                        'If unsupported, answer "Not mentioned".\n'
                    )
                prompt = lead + ctx + "\nQuestion: " + q + "\nAnswer:"
                if mode == "direct":
                    assert frozen[key] == digest(prompt)
                record = dict(
                    key=key,
                    request=digest(prompt),
                    prompt=prompt,
                    limit=48,
                    refs=[refs[i] for i in ids],
                )
                print(json.dumps(record, ensure_ascii=False), file=files[mode])
            n += 1
        print("conversation", ix, n, flush=True)
    assert n == 1986
    rust.close()
    for f in files.values():
        f.close()


if __name__ == "__main__":
    make()
