"""Compare message windows before any label join. The budget measures message characters."""

from collections import Counter
import ijson
from measure import W, OUT, archive, byid, load
from sessions import FILES, terms, snippet, representations
from dual import CUE


def allocate(h, w, top, asks, budget, show=None):
    candidates = []
    for i in top:
        pairs = []
        for j, t in enumerate(h[i]):
            if t["role"] != "user":
                continue
            ask = t["content"]
            reply = (
                h[i][j + 1]["content"]
                if j + 1 < len(h[i]) and h[i][j + 1]["role"] == "assistant"
                else ""
            )
            a = sum(w.get(k, 0) for k in sorted(set(terms(ask))))
            b = sum(w.get(k, 0) for k in sorted(set(terms(reply))))
            pairs.append((a + 0.28 * b, j, ask, reply))
        for rank, (value, j, text, answer) in enumerate(
            sorted(pairs, reverse=True)[:5]
        ):
            if text:
                candidates.append((value, rank, i, j, text, False))
            if answer and rank < (2 if asks else 1):
                candidates.append((value, rank, i, j + 1, answer, True))
    first = min(84, budget // max(1, len(candidates)))
    portions = [min(len(t[4]), first) for t in candidates]
    remaining = budget - sum(portions)

    def cost(k):
        v, rank, _, _, t, a = candidates[k]
        residual = max(0, len(t) - portions[k])
        return (
            (1.5 if a and not asks else 1.0)
            * (1 + rank / 4)
            * (residual + 30) ** 0.80
            / (1 + v)
        )

    for k in sorted(range(len(candidates)), key=cost):
        extra = min(remaining, len(candidates[k][4]) - portions[k])
        remaining -= extra
        portions[k] += extra
        if not remaining:
            break
    chars = 0
    kept = {}
    for size, (_, _, i, j, t, assistant) in zip(portions, candidates, strict=True):
        s = snippet(t, w, size) if size >= 2 else t[:size]
        if show is not None and s:
            assert s in t and (i, j) not in show
            show[i, j] = s
        if s and not assistant:
            kept.setdefault(i, {})[j] = t == s
        chars += len(s)
    assert chars <= budget
    return kept, chars


def run(tag):
    control = byid(OUT / ("delivered-" + tag + ".jsonl.gz"))
    index = load(OUT / (tag + ".jsonl.gz"))
    totals = Counter()
    result = []
    with (W / FILES[tag]).open("rb") as f:
        for i, (r, meta) in enumerate(zip(ijson.items(f, "item"), index, strict=True)):
            if str(i) not in control:
                continue
            budget = control[str(i)]["views"]["actual"]["chars"]
            top = meta["arms"]["mixed"]["top"][:5]
            history = [
                [dict(role=t["role"], content=t["content"]) for t in seq]
                for seq in r["haystack_sessions"]
            ]
            w = representations(r["question"], history)[3]
            flag = bool(CUE.search(r["question"]))
            windows = {
                arm: allocate(history, w, top, flag, n)
                for arm, n in [("adaptive", budget), ("larger", budget * 3 // 2)]
            }
            expected = {
                k: {
                    j
                    for j, t in enumerate(r["haystack_sessions"][k])
                    if t["role"] == "user" and t.get("has_answer")
                }
                for k in meta["evidence"]
            }
            out = {}
            for arm, (views, chars) in windows.items():
                some = all(
                    any(j in views.get(k, {}) for j in ids)
                    for k, ids in expected.items()
                )
                intact = all(
                    any(views.get(k, {}).get(j) for j in ids)
                    for k, ids in expected.items()
                )
                out[arm] = dict(some=some, intact=intact, chars=chars)
                totals[arm] += some
                totals[arm + "-intact"] += intact
                totals[arm + "-chars"] += chars
            result.append(dict(key=str(i), views=out))
    assert len(result) == 419
    archive("adaptive-" + tag, result)
    print(tag, dict(totals), flush=True)


if __name__ == "__main__":
    for mode in ("small", "medium"):
        run(mode)
