"""When should obsolete relationships be removed? No labels are read here."""

import sys
from facts import current, parse_log, Anchors
from infer import infer
from lab import W, source, digest, prompt, unique, write
from rank import Lexical, make_job
from walk import graph, order

ARMS = ("raw_anchor", "raw_linked", "late", "late_ordered")


def filtered_path(path, live):
    return [(depth, edge) for depth, edge in path if edge in live]


def prepare():
    known = {
        arm: unique(W / (arm + ".jobs")) for arm in ("anchor", "linked", "ordered")
    }
    jobs = {a: [] for a in ARMS}
    stats = []
    for i, block in enumerate(source()):
        facts = parse_log(block["context"])
        live = current(facts)
        raw, valid = Lexical(facts), Lexical(live)
        resolver = Anchors(facts)
        other = Anchors(live)
        roots = [resolver.find(q) for q in block["questions"]]
        assert roots == [other.find(q) for q in block["questions"]]
        paths = graph(facts, roots)
        now = graph(live, roots)
        for j, (q, path, direct) in enumerate(
            zip(block["questions"], paths, now, strict=True)
        ):
            key = f"{i}.{j}"
            r, v = raw.rank(q), valid.rank(q)
            for name, depth in (("raw_anchor", 1), ("raw_linked", 4)):
                jobs[name].append(
                    make_job(name, i, j, q, raw.by_id, order(path, r, depth))
                )
            for name, depth in (("anchor", 1), ("linked", 4)):
                assert (
                    make_job(name, i, j, q, valid.by_id, order(direct, v, depth))
                    == known[name][key]
                )
            tail = filtered_path(path, valid.by_id)
            ranked = order(tail, v, 4)
            assert order(tail, v, 1) == order(direct, v, 1)
            jobs["late"].append(make_job("late", i, j, q, valid.by_id, ranked))
            reach = {e for _, e in direct}
            late_reach = {e for _, e in tail}
            assert reach and reach <= late_reach
            ids = [e for e in ranked if e in late_reach][:8]
            assert [e for e in order(direct, v, 4) if e in reach][:8] == known[
                "ordered"
            ][key]["ids"]
            text = prompt(q, [valid.by_id[e] for e in ids])
            jobs["late_ordered"].append(
                dict(
                    key=key,
                    arm="late_ordered",
                    prompt=text,
                    request=digest(text),
                    ids=ids,
                )
            )
            indirect = late_reach - reach
            strict = set(known["linked"][key]["ids"])
            stats.append(
                dict(
                    key=key,
                    reachable=len(reach),
                    via_expired=len(indirect),
                    introduced=len((set(jobs["late"][-1]["ids"]) - strict) & indirect),
                    exposed=len(set(ids) & indirect),
                )
            )
        print(i, "done", flush=True)
    for name in ARMS:
        assert len(jobs[name]) == 800
        if name != "late_ordered":
            assert all(len(t["ids"]) == 8 for t in jobs[name])
        write(W / (name + ".jobs"), jobs[name])
    write(W / "indirect.graded", stats)


def predict():
    frozen = {}
    for cohort in ("lexical", "relation", "focus"):
        frozen.update(unique(W / (cohort + "-pred.jsonl")))
    keys = {r["request"] for a in ARMS for r in unique(W / (a + ".jobs")).values()}
    dest = W / "ablation-pred.jsonl"
    if not dest.exists():
        write(dest, [r for h, r in frozen.items() if h in keys])
    print(
        "extra",
        len(keys - frozen.keys()),
        "reused",
        len(keys & frozen.keys()),
        flush=True,
    )
    infer("ablation", ARMS)


if __name__ == "__main__":
    {"prepare": prepare, "predict": predict}[sys.argv[1]]()
