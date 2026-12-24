"""Audit refusal errors and a fixed choice between two already generated answers."""

from dialogue import W, digest, rows
from statements import owner
from speakers import assemble
from measure import archive, predictset
from shared import words
import re, json

BASE = ("direct", "hybrid", "nearby", "dated")
ROUTES = ("repair", "confirm", "guard")


def refused(t):
    return "no information available" in t.lower() or "not mentioned" in t.lower()


def build():
    early, first = predictset("dialogues", BASE)
    memory, out = predictset("observations", ["notes", "sources"])
    scoped, alt = predictset("named", ["personal", "grounded"])
    bound, pred, _, reviews = assemble()
    source = json.loads((W / "locomo10.json").read_text())
    entries = []
    for i, ((turns, qs), ep) in enumerate(zip(rows(), source, strict=True)):
        text = {v[0]: v[2][:1000] for v in turns}
        parties = {
            v["dia_id"]: v["speaker"]
            for title, seq in ep["conversation"].items()
            if re.fullmatch(r"session_\d+", title)
            for v in seq
        }
        assert text.keys() == parties.keys()
        for j, q in enumerate(qs):
            key = f"loco.{i}.{j}"
            replies = {}
            for jobs, answers in [
                (early, first),
                (memory, out),
                (scoped, alt),
                (bound, pred),
            ]:
                for name, items in jobs.items():
                    if name == "opinion":
                        continue
                    replies[name] = (
                        reviews[key][0]
                        if name == "reviewed"
                        else answers[items[key]["request"]]["prediction"]
                    )
            person = owner(q, sorted(set(parties.values())))
            if not person:
                assert (
                    scoped["personal"][key]["request"]
                    == memory["notes"][key]["request"]
                )
                assert (
                    scoped["grounded"][key]["request"]
                    == memory["sources"][key]["request"]
                )
            new = set(words(replies["nearby"])) - set(words(q))
            held = set()
            other = set()
            job = early["nearby"][key]
            for ref in job["refs"]:
                assert text[ref] in job["prompt"]
                (held if parties[ref] == person else other).update(words(text[ref]))
            swap = bool(person and new & other and not new & held)
            flags = {k: refused(v) for k, v in replies.items()}
            choices = {}
            for strategy in ROUTES:
                refuse = flags["nearby"]
                consulted = {
                    "repair": refuse,
                    "confirm": not refuse,
                    "guard": not refuse and swap,
                }[strategy]
                use = consulted and (strategy != "confirm" or flags["grounded"])
                choices[strategy] = dict(second=consulted, use=use)
            entries.append(
                dict(
                    key=key,
                    named=person is not None,
                    flags=flags,
                    routes=choices,
                    hashes={a: digest(s) for a, s in replies.items()},
                )
            )
    assert len(entries) == len({r["key"] for r in entries}) == 1986
    archive("abstention", entries)
    print("dialogues", len(entries), "one named", sum(r["named"] for r in entries))


if __name__ == "__main__":
    build()
