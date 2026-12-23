"""Synthetic, typed control for an append-only log. No permission is inferred."""

from collections import defaultdict, Counter
from dataclasses import dataclass
import random
from lab import W, write, digest


@dataclass(frozen=True)
class Event:
    number: int
    scope: str
    subject: str
    field: str
    value: str
    start: int
    learned: int
    end: int | None = None
    retires: tuple = ()

    @property
    def key(self):
        return self.scope, self.subject, self.field


class Timeline:
    """Explicit validity and supersession only. No implicit last-write-wins."""

    def __init__(self, events):
        self.index = defaultdict(list)
        self.ids = {}
        for e in events:
            if e.end is not None and e.end <= e.start:
                raise ValueError("empty interval")
            if not all(e.key) or e.number <= 0:
                raise ValueError("incomplete identity")
            if e.number in self.ids:
                if e != self.ids[e.number]:
                    raise ValueError("conflicting receipt")
                continue
            self.index[e.key].append(e)
            self.ids[e.number] = e
        for e in self.ids.values():
            for n in e.retires:
                if n not in self.ids or self.ids[n].key != e.key or n >= e.number:
                    raise ValueError("invalid lineage")

    def at(self, key, day, known, mode="one"):
        if mode not in ("one", "set"):
            raise ValueError("unset relation semantics")
        facts = [
            e for e in self.index.get(key, ()) if e.learned <= known and e.start <= day
        ]
        retired = {n for e in facts for n in e.retires}
        active = [
            e
            for e in facts
            if e.number not in retired and (e.end is None or day < e.end)
        ]
        values = {e.value for e in active if e.value}
        state = (
            "conflict"
            if mode == "one" and len(values) > 1
            else "known"
            if values
            else "unknown"
        )
        return (
            state,
            tuple(sorted(values)),
            tuple(sorted(e.number for e in active)),
            len(self.index.get(key, ())),
        )


def fixtures(seed):
    rng = random.Random(seed)
    t = rng.randrange(10, 10000)
    scope, subject, field = (
        "s" + str(rng.randrange(100)),
        str(seed),
        str(rng.randrange(10)),
    )
    a, b, c = [str(x) for x in rng.sample(range(100000), 3)]
    key = (scope, subject, field)

    def event(n, value, start=0, learned=0, end=None, ret=()):
        return Event(
            n,
            *key,
            value,
            t + start,
            t + learned,
            None if end is None else t + end,
            ret,
        )

    def case(name, events, values=(), day=3, known=3, multi=False, conflict=False):
        other = Event(50, scope + "x", subject, field, c, t, t)
        events = [*events, other, events[0]]
        rng.shuffle(events)
        return (
            name,
            key,
            events,
            t + day,
            t + known,
            "set" if multi else "one",
            (
                "conflict" if conflict else "known" if values else "unknown",
                tuple(sorted(values)),
            ),
        )

    first = event(1, a)
    yield case("current", [first], (a,))
    yield case("past", [first, event(2, b, 4, 1, ret=(1,))], (a,))
    yield case("at_start", [first, event(2, b, 3, 1, ret=(1,))], (b,))
    yield case("at_expiry", [event(1, a, end=3)])
    yield case("late_unseen", [first, event(2, b, 1, 5, ret=(1,))], (a,))
    yield case("late_seen", [first, event(2, b, 1, 5, ret=(1,))], (b,), known=5)
    yield case("retired_no_revival", [first, event(2, b, 1, 1, end=2, ret=(1,))])
    yield case("withdrawn", [first, event(2, "", 2, ret=(1,))])
    yield case("two_values", [first, event(2, b, 2)], (a, b), multi=True)
    yield case(
        "removed_member", [first, event(2, b), event(3, "", ret=(1,))], (b,), multi=True
    )
    yield case("conflict", [first, event(2, b)], (a, b), conflict=True)
    yield case("same_value", [first, event(2, a)], (a,))
    yield case(
        "partial_retraction",
        [first, event(2, b, 1), event(3, c, 2, ret=(1,))],
        (b, c),
        conflict=True,
    )
    yield case(
        "correction", [first, event(2, b, 1, ret=(1,)), event(3, c, 2, ret=(2,))], (c,)
    )
    yield case("future_only", [event(1, a, 4)])
    yield case("temporal_exception", [event(1, a, end=4), event(2, b, 4)], (a,))
    yield case("expired_exception", [first, event(2, b, 1, end=2)], (a,))


def basic(facts, mode):
    values = tuple(sorted({f.value for f in facts if f.value}))
    return (
        "conflict"
        if len(values) > 1 and mode == "one"
        else "known"
        if values
        else "unknown",
        values,
    )


def run():
    outputs = []
    for seed in range(128):
        for name, key, events, day, known, mode, gold in fixtures(3719 + seed):
            timeline = Timeline(events)
            exact = [e for e in timeline.index[key] if e.learned <= known]
            visible = [
                e for e in exact if e.start <= day and (e.end is None or day < e.end)
            ]
            last = sorted(exact, key=lambda e: e.number)[-1:]
            filtered = sorted(visible, key=lambda e: e.number)[-1:]
            projected = timeline.at(key, day, known, mode)
            fields = {
                "latest": basic(last, mode),
                "latest_active": basic(filtered, mode),
                "active": basic(visible, mode),
                "lineage": projected[:2],
            }
            assert projected == Timeline(reversed(events)).at(key, day, known, mode)
            assert projected[3] == len({x.number for x in events if x.key == key})
            outputs.append(
                dict(
                    seed=seed,
                    family=name,
                    **{m: r == gold for m, r in fields.items()},
                    receipt=digest(projected[2]),
                )
            )
    write(W / "time.graded", outputs)
    print(len(outputs), {k: sum(row[k] for row in outputs) for k in fields})
    print(
        [
            k
            for k, v in Counter(
                row["family"] for row in outputs if not row["lineage"]
            ).items()
        ]
    )


if __name__ == "__main__":
    run()
