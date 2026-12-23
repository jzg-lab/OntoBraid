"""Avoid reinferring identical prompts across the paired model comparisons."""

from lab import W, unique, write
from infer import infer

if __name__ == "__main__":
    batches = [
        ("lexical", ["history", "current"]),
        ("relation", ["anchor", "linked", "shuffled"]),
        ("focus", ["compact", "ordered"]),
    ]
    previous = {}
    for batch, arms in batches:
        dest = W / (batch + "-pred.jsonl")
        if not dest.exists():
            required = {
                r["request"] for a in arms for r in unique(W / (a + ".jobs")).values()
            }
            write(dest, [r for h, r in previous.items() if h in required])
        infer(batch, arms)
        previous.update(unique(dest))
    print("unique requests", len(previous))
