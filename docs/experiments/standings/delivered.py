"""Audit whether the user turns within the returned sessions made it to the reader."""

from collections import Counter
import ijson
from measure import W, OUT, archive, byid, load, digest
from sessions import FILES, context, terms, representations, snippet


def select(w, source, top, mode, show=None):
    views = {}
    total = 0
    for i in sorted(top):
        h = source[i]
        candidates = []
        for j, t in enumerate(h):
            if t["role"] != "user":
                continue
            ask = t["content"]
            reply = (
                h[j + 1]["content"]
                if j + 1 < len(h) and h[j + 1]["role"] == "assistant"
                else ""
            )
            v = sum(w.get(k, 0) for k in sorted(set(terms(ask))))
            if mode == "actual":
                v += 0.28 * sum(w.get(k, 0) for k in sorted(set(terms(reply))))
            candidates.append((v, j, ask, reply))
        selected = sorted(candidates, reverse=True)[: 2 if mode == "actual" else 5]
        views[i] = {}
        for _, j, ask, reply in selected:
            text = snippet(ask, w, 285 if mode == "actual" else 185)
            total += len(text)
            if mode == "actual":
                part = snippet(reply, w, 170)
                total += len(part)
                if show is not None:
                    if text:
                        show[i, j] = text
                    if part:
                        show[i, j + 1] = part
            views[i][j] = text == ask
    return views, total


def evaluate(tag):
    jobs = byid(W / (tag + "-qa.jobs"))
    cache = load(OUT / (tag + ".jsonl.gz"))
    counts = Counter()
    out = []
    with (W / FILES[tag]).open("rb") as f:
        for index, (row, control) in enumerate(
            zip(ijson.items(f, "item"), cache, strict=True)
        ):
            dates = row["haystack_dates"]
            q = row["question"]
            clean = [
                [{k: t[k] for k in ["role", "content"]} for t in s]
                for s in row["haystack_sessions"]
            ]
            w = representations(q, clean)[3]
            top = control["arms"]["mixed"]["top"][:5]
            proof = context(q, w, dates, clean, top)
            original = jobs[str(index)]
            assert proof in original["prompt"] and original["request"] == digest(
                original["prompt"]
            )
            selected = {m: select(w, clean, top, m) for m in ("actual", "user_only")}
            # Labels only enter this audit after both sets of positions are final.
            if control["skip"]:
                continue
            actual = selected["actual"][0]
            reconstructed = []
            for i, ids in actual.items():
                lines = []
                for j in sorted(ids):
                    seq = clean[i]
                    reply = (
                        seq[j + 1]["content"]
                        if j + 1 < len(seq) and seq[j + 1]["role"] == "assistant"
                        else ""
                    )
                    lines.append(
                        "User: "
                        + snippet(seq[j]["content"], w, 285)
                        + "\nAssistant: "
                        + snippet(reply, w, 170)
                    )
                reconstructed.append(dates[i] + "\n" + "\n".join(lines))
            assert "\n\n".join(reconstructed) == proof
            record = {}
            labels = {
                i: {
                    j
                    for j, t in enumerate(row["haystack_sessions"][i])
                    if t["role"] == "user" and t.get("has_answer")
                }
                for i in control["evidence"]
            }
            assert labels and all(labels.values())
            for mode, (views, chars) in selected.items():
                some = all(
                    any(j in views.get(i, {}) for j in ids) for i, ids in labels.items()
                )
                intact = all(
                    any(views.get(i, {}).get(j) for j in ids)
                    for i, ids in labels.items()
                )
                counts[mode] += some
                counts[mode + "-intact"] += intact
                record[mode] = dict(some=some, intact=intact, chars=chars)
            out.append(
                dict(
                    key=str(index),
                    category=control["category"],
                    request=original["request"],
                    views=record,
                )
            )
    assert len(out) == 419
    archive("delivered-" + tag, out)
    print(tag, dict(counts), flush=True)


if __name__ == "__main__":
    for tag in ["small", "medium"]:
        evaluate(tag)
