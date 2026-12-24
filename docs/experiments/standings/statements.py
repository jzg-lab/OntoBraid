"""Use published LoCoMo observations as a read-only index. Raw references stay local."""

import re
import sys
import json
from dialogue import W, Pair, digest, rows


def owner(q, people):
    named = [p for p in people if re.search(r"\b" + re.escape(p) + r"\b", q, re.I)]
    return named[0] if len(named) == 1 else None


def make(personal=False):
    import numpy as np

    sys.path.insert(1, str(W / "host/docs/experiments/benchmark/official"))
    from recall import MiniLM

    embed = MiniLM(W).embed
    rust = Pair()
    names = ("personal", "grounded") if personal else ("notes", "sources")
    files = {a: (W / (a + ".jobs")).open("x") for a in names}
    n = 0
    data = json.loads((W / "locomo10.json").read_text())
    for ep, (turns, questions) in zip(data, rows(), strict=True):
        index = {t[0]: i for i, t in enumerate(turns)}
        notes = []
        owners = []
        for key, by_person in ep["observation"].items():
            session = key.removesuffix("_observation")
            for person, items in by_person.items():
                for text, refs in items:
                    links = re.findall(r"D\d+:\d+", str(refs))
                    if not links or not all(
                        i in index and turns[index[i]][1] == session for i in links
                    ):
                        continue
                    when = ep["conversation"][session + "_date_time"]
                    notes.append((when + " " + person + ": " + text, links))
                    owners.append(person)
        docs = [k for k, _ in notes]
        dense = (
            np.array([embed(q) for q in questions])
            @ np.array([embed(s) for s in docs]).T
        )
        for j, (q, (_, lex)) in enumerate(
            zip(
                questions,
                rust.rank(docs, questions, len(docs) if personal else 35),
                strict=True,
            )
        ):
            person = owner(q, sorted(set(owners))) if personal else None
            scores = {}
            for pool in [lex, np.argsort(-dense[j], kind="stable").tolist()]:
                order = [v for v in pool if not person or owners[v] == person][:35]
                for r, i in enumerate(order):
                    scores[i] = scores.get(i, 0) + 1 / (10 + r)
            top = sorted(scores, key=lambda i: -scores[i])[:5]
            refs = list(dict.fromkeys(t for i in top for t in notes[i][1]))
            assert refs
            excerpts = "\n".join(docs[i][:420] for i in sorted(top))
            exact = "\n".join(
                turns[i][2][:520] for i in sorted(index[t] for t in refs[:6])
            )
            for name in files:
                lead = (
                    "Use only the dated dialogue. Resolve relative dates from the speakers’ dates. "
                    "Answer in a short phrase or comma-separated list, no explanation. "
                    'If evidence is insufficient answer "Not mentioned".\n'
                )
                ctx = "Conversation notes:\n" + excerpts
                if name in ("sources", "grounded"):
                    ctx += "\nReferenced dialogue:\n" + exact
                prompt = lead + ctx + "\nQuestion: " + q + "\nAnswer:"
                record = dict(
                    key=f"loco.{n}.{j}",
                    prompt=prompt,
                    request=digest(prompt),
                    limit=48,
                    refs=refs,
                    read=refs[:6] if name in ("sources", "grounded") else [],
                )
                print(json.dumps(record, ensure_ascii=False), file=files[name])
        print(n, len(questions), len(notes), flush=True)
        n += 1
    rust.close()
    for f in files.values():
        f.close()


if __name__ == "__main__":
    make(sys.argv[1:] == ["personal"])
