"""A reversible projection of visible FactConsolidation statements, never its answers."""

import re
from collections import defaultdict
from dataclasses import dataclass

# Map surface frames in this source to subject, attribute and object.
# The source really uses "univeristy" and "origianl". These frames are not
# a policy for free text or other sources that allow multiple current values.
FRAMES = {
    "headquarters": "The headquarters of {} is located in the city of ",
    "education": "The univeristy where {} was educated is ",
    "music": "The type of music that {} plays is ",
    "government": "The name of the current head of the {} government is ",
    "head_state": "The name of the current head of state in {} is ",
    "producer": "The company that produced {} is ",
    "birth": "{} was born in the city of ",
    "death": "{} died in the city of ",
    "work": "{} worked in the city of ",
    "continent": "{} is located in the continent of ",
    "founded_in": "{} was founded in the city of ",
    "created_in": "{} was created in the country of ",
    "language": "{} was written in the language of ",
    "faith": "{} is affiliated with the religion of ",
    "sport": "{} is associated with the sport of ",
    "citizen": "{} is a citizen of ",
    "spouse": "{} is married to ",
    "position": "{} plays the position of ",
    "speaks": "{} speaks the language of ",
    "employer": "{} is employed by ",
    "notable": "{} is famous for ",
    "occupation": "{} works in the field of ",
    "child": "{}'s child is ",
    "creator": "{} was created by ",
    "developer": "{} was developed by ",
    "founder": "{} was founded by ",
    "performer": "{} was performed by ",
}
for name in (
    "author",
    "origianl broadcaster",
    "official language",
    "capital",
    "chairperson",
    "head coach",
    "chief executive officer",
    "director",
    "original language",
):
    FRAMES[name] = "The " + name + " of {} is "
FRAMES["officeholder"] = "The {} is "


@dataclass(frozen=True)
class Fact:
    serial: int
    text: str
    subject: str = ""
    attribute: str = ""
    value: str = ""


def parse(line):
    n, body = line.split(". ", 1)
    if not body.endswith("."):
        return Fact(int(n), line)
    body = body[:-1]
    for key, frame in FRAMES.items():
        before, after = frame.split("{}")
        if body.startswith(before):
            subject, sep, obj = body[len(before) :].partition(after)
            if sep and subject and obj:
                return Fact(int(n), line, subject, key, obj)
    return Fact(int(n), line)


def parse_log(text):
    facts = [parse(line) for line in text.splitlines() if re.match(r"^\d+\. ", line)]
    if len({x.serial for x in facts}) != len(facts):
        raise ValueError("ambiguous sequence")
    return sorted(facts, key=lambda x: x.serial)


def current(facts, as_of=None):
    winners = {}
    for f in facts:
        if as_of is not None and f.serial > as_of:
            continue
        key = (f.subject, f.attribute) if f.subject else ("unknown", f.serial)
        if key not in winners or winners[key].serial < f.serial:
            winners[key] = f
    return sorted(winners.values(), key=lambda x: x.serial)


def canonical(text):
    return re.sub(r"\s+", " ", text.casefold().replace("’", "'").strip())


class Anchors:
    def __init__(self, facts):
        self.names = defaultdict(set)
        self.max_length = 0
        for f in facts:
            if f.subject:
                name = canonical(f.subject)
                self.max_length = max(self.max_length, len(name))
                self.names[name].add(f.subject)

    def find(self, text):
        # Only one visible unambiguous name is used. Skip substring matches
        # inside words and avoid joining subjects on normalized spelling.
        q = canonical(text)
        spans = [
            i
            for i in range(len(q) + 1)
            if i == 0 or i == len(q) or not (q[i].isalnum() and q[i - 1].isalnum())
        ]
        found = []
        for i in spans:
            for j in spans:
                if j <= i or j - i > self.max_length:
                    continue
                s = q[i:j]
                if s in self.names and len(self.names[s]) == 1:
                    found.append((j - i, i, next(iter(self.names[s]))))
        if found:
            return max(found)[2]
        return None
