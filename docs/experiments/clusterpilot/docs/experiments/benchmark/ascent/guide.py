"""Build field-level usage notes from the observed schema. Everything is reconstructed from the current graph."""

from __future__ import annotations
import re
from profiles import ddl_tables
from brief import BRIEF, request
from scope import project, describe
from calibrate import split


def instructions(tables, observations, extra):
    notes = []
    for table, columns in tables.items():

        def find(pattern):
            return next((k for k in columns if re.fullmatch(pattern, k, re.I)), None)

        def note(msg):
            notes.append(table + ": " + msg)

        obs = observations.get(table, "")

        def evidence(name):
            return extra.get(table + "." + name)

        levels = evidence("hierarchy")
        if levels:
            order = sorted((int(k), n) for k, n in levels.items() if k.isdigit())
            varying = [k for k, (n, share) in order if n > 1 and share < 95]
            if varying:
                note(
                    f"(level,[distinct names, largest share %]) = {order}. The first branching level for top-level subcategories appears to be {varying[0]}. Distinguish a dataset root from its subcategories."
                )
        if evidence("dates") and evidence("dates")[0]:
            note("observed date-like attributes include " + evidence("dates")[0])
        price = find(r"(?:prc|price|cost|amount)")
        usd = find(r"(?:prc|price|cost|amount)_usd")
        if price and usd:
            ver = sorted(
                (int(k.rsplit("_v", 1)[1]), k)
                for k in columns
                if re.fullmatch(re.escape(price) + "_v[0-9]+", k)
            )
            use = ver[-1][1] if ver else price
            why = ""
            scale = (
                columns[price].upper() == "INTEGER" and columns[usd].upper() == "REAL"
            )
            check = evidence("units")
            if check:
                n, converted, by100, by1 = check
                if converted and by100 is not None and by1 is not None:
                    scale = by100 > 0.9 * converted and by100 > by1
                    why = f" ({n} prices, {converted} conversions, {by100} match the 100:1 ratio)"
                if converted >= n:
                    why += "; check whether both are complete"
            if scale:
                note(
                    f"use {use}/100.0 in dollars for current products. Keep monetary comparisons in the same units. {usd} is a derived conversion that may omit prices{why}."
                )
        clock = find(r"(?:ts|timestamp|event_time|created_at|review_time)")
        if clock:
            info = evidence("clock")
            sample = re.search(r"\b" + clock + r": (\d+)\.\.", obs)
            scale = info[0] if info else int(sample[1]) if sample else None
            if isinstance(scale, (int, float)) and scale > 100000000:
                unit, expr = (
                    ("milliseconds", clock + "/1000.0")
                    if scale >= 100000000000
                    else ("seconds", clock)
                )
                note(
                    f"{clock} is Unix {unit}. For calendar dates use date({expr},'unixepoch') or compare with strftime('%s', ISO_date) converted to the same integer units. Avoid hand-calculated epochs."
                )
                if info and info[1] > (
                    253402300799000 if unit == "milliseconds" else 253402300799
                ):
                    note(
                        f"some timestamps exceed SQLite calendar limits. Use raw {clock} compared to a CAST(strftime('%s',bound) AS INTEGER) boundary scaled to {unit}, to include outliers."
                    )
            if info:
                note(
                    f"observed full {clock} range {info[0]} to {info[1]}, {info[2]} of {info[3]} populated."
                )
        year, month = find(r".*year"), find(r".*month")
        if year and month and clock:
            note(
                f"{year} and {month} give calendar dates including rows without {clock}. Use printf('%04d-%02d',{year},{month}) for a year-month."
            )
        status = find(r"verified_status|verification_status")
        if status:
            note(
                f"{status} can be missing. Distinguish explicit label, missing label, and actual boolean. Do not drop missing labels from calculations on all records."
            )
        flag = find(r"vrf|verified|is_verified")
        if flag:
            boolean = (
                "'true'" if columns[flag] == "TEXT" and "true" in obs.lower() else "1"
            )
            note(f"original verification is {flag}={boolean}.")
        if find("rtg|rating") and find("uid|reviewer_id|author_id"):
            note(
                "one row per review. Aggregate actual ratings and counts here, using the declared product key for product-level review statistics."
            )
        if (
            find("status")
            and re.search(r"\bactive\b", obs)
            and re.search(r"\barchived\b", obs)
        ):
            note(
                "when restricted to active products, use status='active' on products including when counting their reviews. Otherwise follow the requested population."
            )
    return "\n".join(notes)


def context(agent):
    original, extra = split(agent.schema)
    schema, scopes, mapping = project(
        original, agent.question, expand=bool(agent.errors)
    )
    agent.row.update(families=len(mapping), selected=len(scopes))
    tables, observations, _ = describe(schema)
    usage = instructions(ddl_tables("\n".join(tables.values())), observations, extra)
    return (
        schema
        + "\nField guide derived from this database (check applicability):\n"
        + usage
    )


def decide(agent):
    return request(agent, BRIEF, context(agent))
