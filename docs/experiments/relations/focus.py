"""Reorder or shorten the same traversal. Do not use question families or answers."""

from facts import parse_log
from lab import source, unique, W, write, prompt, digest


def main():
    jobs = {"compact": [], "ordered": []}
    paths = unique(W / "paths.jsonl")
    for i, r in enumerate(source()):
        by_id = {f.serial: f for f in parse_log(r["context"])}
        for j, q in enumerate(r["questions"]):
            k = f"{i}.{j}"
            route = paths[k]
            seen = {e for _, e in route["paths"]}
            ids = [e for e in route["orders"]["linked"] if e in seen][:8]
            if not ids:
                ids = route["orders"]["current"][:8]
            for arm, selection in [("ordered", ids), ("compact", sorted(ids))]:
                text = prompt(q, [by_id[e] for e in selection])
                jobs[arm].append(
                    dict(
                        key=k, arm=arm, prompt=text, request=digest(text), ids=selection
                    )
                )
    for a, r in jobs.items():
        write(W / (a + ".jobs"), r)


if __name__ == "__main__":
    main()
