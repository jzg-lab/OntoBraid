"""Real resolved dependencies, no network/metadata access or execution."""

import tomllib, hashlib
from collections import defaultdict, Counter
from lab import W, write, digest
from walk import execute


def load():
    p = W / "embedded/node-rs/Cargo.lock"
    data = tomllib.loads(p.read_text())["package"]
    ids = defaultdict(list)
    for i, r in enumerate(data, 1):
        ids[r["name"]].append(i)
        ids[r["name"] + " " + r["version"]].append(i)
    edges = []
    for i, r in enumerate(data, 1):
        for d in r.get("dependencies", []):
            candidates = ids[d]
            if len(candidates) != 1:
                raise ValueError("ambiguous dependency identity")
            edges.append([len(edges) + 1, i, 1, candidates[0]])
    return data, edges, hashlib.sha256(p.read_bytes()).hexdigest()


def run():
    data, edges, h = load()
    n = len(data)
    # Independent transitive closure, shortest hop count independent of BFS order.
    distance = [[0 if i == j else n + 1 for j in range(n)] for i in range(n)]
    for _, i, _, j in edges:
        distance[i - 1][j - 1] = 1
    for k in range(n):
        for i in range(n):
            if distance[i][k] >= n:
                continue
            for j in range(n):
                distance[i][j] = min(distance[i][j], distance[i][k] + distance[k][j])
    queries = [[i, 64, rev] for rev in (0, 1) for i in range(1, n + 1)]
    report = execute(n, edges, queries)
    out = []
    for q, path in zip(queries, report["paths"], strict=True):
        i, _, rev = q
        got = {}
        for d, e in path:
            k = edges[e - 1][1 if rev else 3]
            if k != i:
                got[k] = min(got.get(k, n), d)
        want = {
            j + 1: v
            for j in range(n)
            if 0 < (v := distance[j][i - 1] if rev else distance[i - 1][j]) < n
        }
        assert got == want
        out.append(
            dict(
                root=i,
                direction=rev,
                direct=sum(d == 1 for d in got.values()),
                all=len(got),
                max_depth=max(got.values(), default=0),
                digest=digest(sorted(got.items())),
            )
        )
    counts = Counter(r["name"] for r in data)
    crate = next(i for i, r in enumerate(data) if r["name"] == "clusterpilot-node")
    result = dict(
        source=h,
        size=n,
        edges=len(edges),
        parallel_names=sum(v > 1 for v in counts.values()),
        primary=out[crate],
        queries=out,
    )
    write(W / "dependency.graded", [result])
    print(
        n,
        len(edges),
        out[crate],
        len(out),
        max(x["max_depth"] for x in out),
        sum(x["all"] for x in out) // 2,
    )


if __name__ == "__main__":
    run()
