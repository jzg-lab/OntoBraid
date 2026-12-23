"""Known causal perturbations. Compare read sets for high fan-out and long paths."""

from lab import digest, write, W
from walk import execute


def independent(edges, root, depth, reverse):
    seen = {root}
    layer = {root}
    answer = []
    for step in range(1, depth + 1):
        candidates = {}
        for i, a, _, b in edges:
            s, t = (b, a) if reverse else (a, b)
            if s in layer:
                candidates[i] = t
        answer.extend([step, i] for i in sorted(candidates))
        layer = set(candidates.values()) - seen
        if not layer:
            break
        seen |= layer
    return answer


def main():
    results = []
    for kind in ["chain", "hub", "merge", "cycle"]:
        for n in (32, 256, 2048):
            nodes = n + 2
            if kind == "chain":
                pairs = [(i, i + 1) for i in range(1, nodes)]
            if kind == "hub":
                pairs = [(1, i) for i in range(2, nodes + 1)]
            if kind == "merge":
                pairs = [(1, i) for i in range(2, nodes)] + [
                    (i, nodes) for i in range(2, nodes)
                ]
            if kind == "cycle":
                pairs = [(i, i % nodes + 1) for i in range(1, nodes + 1)]
            triples = [[i + 1, a, 1, b] for i, (a, b) in enumerate(pairs)]
            queries = [
                [start, d, r]
                for start, r in [(1, 0), (nodes, 1), (1, 1), (nodes, 0)]
                for d in [1, 2, 4, 8, 16, 32, 64]
            ]
            sample = execute(nodes, triples, queries)
            for q, actual in zip(queries, sample["paths"], strict=True):
                assert independent(triples, *q) == actual
                results.append(
                    dict(
                        kind=kind, size=n, query=q, n=len(actual), digest=digest(actual)
                    )
                )
    write(W / "shapes.graded", results)
    print("matched independent oracle", len(results))


if __name__ == "__main__":
    main()
