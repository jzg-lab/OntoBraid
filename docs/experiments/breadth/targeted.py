"""Opt-in latest-value view for a source whose contract explicitly orders updates."""

from shared import Pair, W, re
from memory import choose, data, batch

PREDICATE = re.compile(
    r"^(.+?\s(?:was born in the city of|died in the city of|is associated with the sport of|was founded by|is married to|is a citizen of|was performed by|plays the position of|is located in the (?:city|continent|country) of|was written in|is headquartered in|is named after|was created by|is a member of|was developed by|is owned by|is part of|was published by|was directed by|worked in the city of|was educated at|was produced by|is located in|plays for|was born in|died in|is the capital of|was created in|is native to|was established in|was formed in|was formed by|is based in|is written in|is a subclass of)) (.+)$"
)
NOMINAL = re.compile(
    r"^(The .+? of .+? is) (?!located |associated |married |a citizen |a member |part |based |named |owned )(.+)$"
)


def latest(context):
    seen = {}
    for line in context.splitlines():
        number, sep, body = line.partition(". ")
        if not sep or not number.isdigit():
            continue
        m = PREDICATE.match(body) or NOMINAL.match(body)
        key = ("typed", m[1]) if m else ("line", number)
        if key not in seen or int(number) > seen[key][0]:
            seen[key] = (int(number), line)
    return "\n".join(line for _, line in sorted(seen.values()))


def main():
    test = "1. S is married to A.\n3. S is married to B.\n2. S is a citizen of C.\n4. An observation."
    assert (
        latest(test)
        == "2. S is a citizen of C.\n3. S is married to B.\n4. An observation."
    )
    pair = Pair()
    jobs = []
    for name, row in data():
        if not name.startswith("Conflict_Resolution."):
            break
        context = latest(row["context"])
        source = row["metadata"]["source"]
        print(
            name,
            len(row["context"].splitlines()) - 1,
            len(context.splitlines()),
            flush=True,
        )
        for j, (prompt, limit, idx) in enumerate(
            choose(pair, context, row["questions"], source)
        ):
            jobs.append(
                (name + "." + str(j), prompt, limit, dict(source=source, top=idx))
            )
    pair.close()
    assert len(jobs) == 800
    batch(jobs, W / "targeted-pred.jsonl")


if __name__ == "__main__":
    main()
