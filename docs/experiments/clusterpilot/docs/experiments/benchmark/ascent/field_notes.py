"""Explore concise tool notes derived from observed coverage. Uses no question IDs or reference values."""

from __future__ import annotations
import re
from scope import describe, project
from profiles import ddl_tables
from calibrate import split
from guide import instructions
from checked import run


def notes(tables, observed, checks):
    out = []
    for table, cols in tables.items():

        def find(pattern):
            return next((k for k in cols if re.fullmatch(pattern, k, re.I)), None)

        def add(msg):
            out.append(table + " — " + msg)

        cost = find(r"(?:price|prc|cost|amount)")
        if cost:
            versions = [k for k in cols if re.fullmatch(re.escape(cost) + r"_v\d+", k)]
            current = (
                max(versions, key=lambda k: int(k.rsplit("_v", 1)[1]))
                if versions
                else cost
            )
            if re.search(
                r"\b" + re.escape(current) + r": [^;]*\(\d+/\d+ present\)",
                observed.get(table, ""),
            ):
                add(
                    f"{current} has missing prices. A comparison needs a known price. For the proportion above/below a price, use AVG({current} > threshold) over eligible rows to leave unknowns out of the denominator unless the question explicitly includes all or asks about missingness. Never mistake unknown for zero."
                )
        key = find(r"attr(?:ibute)?_key")
        val = find(r"attr(?:ibute)?_val(?:ue)?")
        if key and val:
            if not re.search(r"(?:legacy|archiv|history)", table, re.I):
                add(
                    f"properties are key/value rows. Look for the requested property in {key} and group or filter using {val}. A store or vendor is not necessarily the manufacturer or brand."
                )
            flag = checks.get(table + ".dates")
            if flag and flag[0]:
                start = "-4" if flag[0] == "suffix-YYYY" else "1"
                add(
                    f"date attribute year can be read with CAST(substr(trim({val}),{start},4) AS INTEGER) for the measured format. Validate four digits instead of parsing non-ISO values with date()."
                )
        clock = find(r"ts|timestamp|event_time|created_at|review_time")
        if clock:
            stats = checks.get(table + ".clock")
            if (
                stats
                and isinstance(stats[0], str)
                and re.match(r"^\d{4}-\d\d-\d\d", stats[0])
            ):
                add(f"{clock} is ISO date text. substr({clock},1,7) gives YYYY-MM.")
        if find("uid|reviewer_id|author_id"):
            add(
                "when counting users, start with the requested user population. Inner joins to optional metadata can drop users even when they must be counted in a denominator."
            )
    return "\n".join(out)


def render(agent, compact=False):
    original, checks = split(agent.schema)
    scope, selected, mapping = project(
        original, agent.question, expand=bool(agent.errors)
    )
    agent.row.update(families=len(mapping), selected=len(selected))
    raw, observed, _ = describe(scope)
    tables = ddl_tables("\n".join(raw.values()))
    advice = instructions(tables, observed, checks)
    extra = notes(tables, observed, checks)
    if compact:
        scope = scope.partition("Observed formats")[0].strip()
        # Keep domain observations but do not expose unneeded aggregate ranges.
        for k, text in observed.items():
            facts = [
                v
                for v in text.split("; ")
                if ("mean" not in v and "present" not in v)
                or v.startswith(("status:", "verified_status:", "attr_key:"))
            ]
            if facts:
                scope += "\n" + k + " values: " + "; ".join(facts)
        advice = "\n".join(x for x in advice.splitlines() if "observed full" not in x)
    return (
        scope
        + "\nField guide derived from this database (check applicability):\n"
        + advice
        + "\nUsage notes. The stated population always takes precedence.\n"
        + extra
    )


def decide(agent):
    return run(agent, body=render)
