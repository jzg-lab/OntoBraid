"""Paired backend benchmark. Warm full-result walks, front and back, no model."""

from lab import W, write, digest
from walk import execute, METHODS


def fixture(size):
    # Twin branches, local merges, a ring and an occasional self-loop.
    # Larger sizes add disconnected workspaces without changing the searched area.
    edges = []
    for i in range(size):
        base = i // 64 * 64
        for kind, d in ((1, 1), (2, 3)):
            target = base + (i + d) % 64
            edges.append([len(edges) + 1, i + 1, kind, target + 1])
        if i % 16 == 0:
            edges.append([len(edges) + 1, i + 1, 3, i + 1])
    queries = [[1 + ((31 * i) % 256), 1 + (i % 4), (i // 4) % 2] for i in range(48)]
    updates = []
    for edge in [e for e in edges if e[2] == 1 and (e[1] - 1) % 8 == 0][:32]:
        serial, node, k, target = edge
        updates.append([serial, node, k, (node - 1) // 64 * 64 + (node + 11) % 64 + 1])
    return edges, queries, updates


def main():
    output = []
    ref = None
    for size in [512, 4096, 32768]:
        edges, queries, updates = fixture(size)
        for seed in range(4):
            # Rotate construction and execution order to balance cache warmth.
            methods = METHODS[seed:] + METHODS[:seed]
            result = execute(size, edges, queries, methods, 5, updates)
            mark = digest([result["paths"], result["after"]])
            if ref is None:
                ref = mark
            if ref != mark or result["paths"] == result["after"]:
                raise ValueError("inconsistent paths")
            output.append(
                dict(
                    nodes=size,
                    edges=len(edges),
                    queries=len(queries),
                    updates=len(updates),
                    methods=methods,
                    seed=seed,
                    digest=mark,
                    found=sum(map(len, result["paths"])),
                    changed=sum(
                        a != b
                        for a, b in zip(result["paths"], result["after"], strict=True)
                    ),
                    timings=result["timings"],
                )
            )
            print(size, seed, flush=True)
    write(W / "scale.graded", output)


if __name__ == "__main__":
    main()
