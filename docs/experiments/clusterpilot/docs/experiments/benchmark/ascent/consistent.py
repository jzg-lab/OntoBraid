"""Preserve the distinction between a table family and an optional row attribute after correction."""

from __future__ import annotations
import re
from checked import run
from anchored import context as measured, LABELS

RULE = (
    "Use the complete indicated table family for a dataset. Never filter individual rows by the dataset name or require a taxonomy join for membership. "
    "A primary category field may conflict with the dataset. Only filter it when explicitly requested. "
    "A requested subcategory, property or status may still require a row filter."
)


def context(agent):
    text = measured(agent)
    if agent.row["sample_agreement"] or agent.row["supported"] != len(LABELS):
        return text
    explicit = bool(
        re.search(r"\bmain[_ ]cat|\bprimary category\b", agent.question, re.I)
    )
    if not explicit and not agent.errors:
        lines = []
        for line in text.splitlines():
            if re.match(r"CREATE TABLE\b", line, re.I):
                line = re.sub(
                    r",\s*main_cat(?:egory)?\s+TEXT(?=\s*[,)])", "", line, flags=re.I
                )
            elif " — " in line:
                table, values = line.split(" — ", 1)
                parts = [
                    piece
                    for piece in values.split("; ")
                    if not re.match(r"main_cat(?:egory)?:", piece, re.I)
                ]
                if not parts:
                    continue
                line = table + " — " + "; ".join(parts)
            lines.append(line)
        text = "\n".join(lines)
    return RULE + "\n" + text


def decide(agent):
    # Use the identical charged measurements and classifier as anchored. The calibration step
    # is recorded before the very first generation, so install the presentation policy there too.
    if agent.row["cold"] and not agent.row.get("calibration"):
        from anchored import plan, enrich, MARK, check
        import json

        sql = plan(agent.schema)
        if not sql:
            agent.row["calibration"] = "none"
        elif not agent.errors:
            return dict(action="inspect", content=sql)
        else:
            q, answer = agent.errors[:2]
            check(json.loads(q["content"])["content"] == sql, "scope observation")
            text = (
                answer["content"]
                .split("Query feedback: ", 1)[1]
                .split("\nCompute one exact answer cell.", 1)[0]
            )
            agent.schema = enrich(agent.schema, text)
            agent.row["calibration"] = (
                "measured" if MARK in agent.schema else "unavailable"
            )
            del agent.errors[:2]
    return run(agent, body=context)
