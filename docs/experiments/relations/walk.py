"""Fresh directed BFS through the actual Store and three equivalent implementations."""

from collections import Counter, defaultdict
from pathlib import Path
import json, os, random, subprocess
from lab import HERE, source, write, W
from facts import current, parse_log, Anchors
from rank import Lexical, make_job

METHODS = ["csr", "sql", "keys", "scan"]


def execute(nodes, edges, queries, methods=METHODS, repeats=0, replacements=()):
    exe = Path(
        os.environ.get(
            "RELATION_BIN", HERE.parents[2] / "target/release/relation-bench"
        )
    )
    body = json.dumps(
        dict(
            nodes=nodes,
            edges=edges,
            queries=queries,
            methods=methods,
            repeats=repeats,
            replacements=replacements,
        )
    ).encode()
    out = subprocess.run([exe], input=body, capture_output=True)
    if out.returncode:
        raise ValueError(out.stderr.decode())
    return json.loads(out.stdout)


def graph(facts, roots, shuffle=None, methods=METHODS):
    names = sorted({s for f in facts if f.subject for s in (f.subject, f.value)})
    ids = {s: i + 1 for i, s in enumerate(names)}
    types = {s: i + 1 for i, s in enumerate(sorted({f.attribute for f in facts}))}
    degree = Counter(f.subject for f in facts if f.subject)
    target = ids.copy()
    if shuffle is not None:
        rng = random.Random(shuffle)
        groups = defaultdict(list)
        for s in sorted(degree):
            groups[degree[s]].append(s)
        for group in groups.values():
            if len(group) > 1:
                rng.shuffle(group)
                for a, b in zip(group, group[1:] + group[:1], strict=True):
                    target[a] = ids[b]
    edges = [
        [f.serial + 1, ids[f.subject], types[f.attribute], target[f.value]]
        for f in facts
        if f.subject
    ]
    qs = [[ids[r], 4, 0] for r in roots if r]
    if not qs:
        return [[] for _ in roots]
    response = execute(len(ids), edges, qs, methods)
    it = iter(response["paths"])
    return [[(n, e - 1) for n, e in next(it)] if r else [] for r in roots]


def order(paths, lexical, limit):
    by_distance = defaultdict(list)
    for d, i in paths:
        if d <= limit:
            by_distance[d].append(i)
    rank = {e: j for j, e in enumerate(lexical)}
    preferred = []
    for d in sorted(by_distance):
        preferred.extend(
            sorted(by_distance[d], key=lambda i: (rank.get(i, len(rank)), -i))
        )
    return list(dict.fromkeys(preferred + lexical))


def main():
    arms = {k: [] for k in ("anchor", "linked", "shuffled")}
    audit = []
    for i, r in enumerate(source()):
        log = parse_log(r["context"])
        live = current(log)
        idx = Lexical(live)
        finder = Anchors(live)
        roots = [finder.find(q) for q in r["questions"]]
        paths = graph(live, roots)
        shuffled = graph(live, roots, 20261223)
        print(
            i,
            len(log),
            len(live),
            sum(bool(x) for x in roots),
            max(map(len, paths)),
            flush=True,
        )
        for j, (q, normal, broken) in enumerate(
            zip(r["questions"], paths, shuffled, strict=True)
        ):
            assert [e for d, e in normal if d == 1] == [e for d, e in broken if d == 1]
            lex = idx.rank(q)
            orders = dict(
                current=lex,
                anchor=order(normal, lex, 1),
                linked=order(normal, lex, 4),
                shuffled=order(broken, lex, 4),
            )
            for arm in arms:
                arms[arm].append(make_job(arm, i, j, q, idx.by_id, orders[arm]))
            audit.append(
                dict(
                    key=f"{i}.{j}",
                    orders={k: v[:16] for k, v in orders.items()},
                    paths=normal,
                    wrong=broken,
                )
            )
    for a, r in arms.items():
        assert all(len(t["ids"]) == 8 for t in r)
        write(W / (a + ".jobs"), r)
    write(W / "paths.jsonl", audit)


if __name__ == "__main__":
    main()
