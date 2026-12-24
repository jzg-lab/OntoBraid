"""Reuse the precise visible choices, preserving model uncertainty and invalid outputs."""

import re
import sys
from documents import data, record, Pair, W

# isort: split
from memory import choose, passages
from shared import digest


def parse(q):
    text = q.split("Now Answer the Question:")[-1].strip().split("Output:")[0].strip()
    markers = list(re.finditer(r"(?m)^[ \t]*([A-D])[ \t]*[.):]", text))
    assert [m[1] for m in markers] == list("ABCD")
    labels = {
        m[1]: text[
            m.start() : markers[i + 1].start() if i + 1 < len(markers) else None
        ].strip()
        for i, m in enumerate(markers)
    }
    return text[: markers[0].start()].strip(), labels


def collect():
    rust = Pair()
    n = 0
    paths = {
        name: (W / (name + ".jobs")).open("x")
        for name in ["verbatim", "letter", "balanced"]
    }
    for name, source, raw, questions in data("Long_Range_Understanding"):
        if source != "detective_qa":
            continue
        chunks = passages(raw)
        old = choose(rust, raw, questions, source)
        for j, (q, (prior, limit, loc)) in enumerate(zip(questions, old, strict=True)):
            stem, labels = parse(q)
            key = f"{name}.{j}"
            record(paths["verbatim"], key, prior, limit, labels=labels, loc=loc)
            queries = [stem] + [stem + " " + s[2:] for s in labels.values()]
            ranks = rust.rank(chunks, queries, 8)
            mixed = []
            for _, ids in ranks[1:]:
                pick = next((i for i in ids if i not in mixed), None)
                if pick is not None:
                    mixed.append(pick)
            mixed = list(dict.fromkeys(mixed + ranks[0][1] + loc))[:4]
            for mode, ids in [("letter", loc), ("balanced", mixed)]:
                content = "\n".join(chunks[i][:720] for i in ids)
                prompt = (
                    "Use these excerpts to choose the best answer. Reply with only A, B, C, or D.\n"
                    + content
                    + "\nQuestion: "
                    + stem
                    + "\n"
                    + "\n".join(labels.values())
                    + "\nChoice:"
                )
                record(paths[mode], key, prompt, 8, labels=labels, loc=ids)
            n += 1
    assert n == 71
    rust.close()
    for f in paths.values():
        f.close()


def evaluate():
    from measure import predictset, byid, previous, base, archive, scores

    arms = ("verbatim", "letter", "balanced")
    jobs, preds = predictset("mystery", arms)
    score = scores("Long_Range_Understanding")
    old = byid(previous("breadth", "mab-grade"))
    rows = []
    for key in jobs["letter"]:
        assert old[key]["request"] == jobs["verbatim"][key]["request"]
        out = {}
        assert jobs["letter"][key]["loc"] == jobs["verbatim"][key]["loc"]
        for a in arms:
            job = jobs[a][key]
            p = preds[job["request"]]
            text = p["prediction"]
            ok = True
            if a != "verbatim":
                match = re.fullmatch(
                    r"(?i)(?:choice[ :]+)?\(?([A-D])[.)]?\s*", text.strip()
                )
                ok = bool(match)
                text = job["labels"][match[1].upper()] if match else ""
            _, q, v = score(key, text, "exact_match")
            out[a] = base(p) | dict(
                hit=int(v), valid=ok, answer=digest(text), view=digest(job["loc"])
            )
        rows.append(dict(key=key, question=q, out=out))
    assert len(rows) == 71
    archive("mystery", rows)
    for a in arms:
        print(
            a,
            sum(r["out"][a]["hit"] for r in rows),
            sum(r["out"][a]["valid"] for r in rows),
        )


if __name__ == "__main__":
    {"prepare": collect, "grade": evaluate}[sys.argv[1]]()
