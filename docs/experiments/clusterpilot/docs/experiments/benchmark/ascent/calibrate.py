"""Optional one extra charged format check per database epoch. No question or answers in this transform."""

from __future__ import annotations
import re
import json
from profiles import ddl_tables, parse_profile

MARK = "\nAdditional checks for current catalog:\n"


def split(schema):
    ddl, _, extra = schema.partition(MARK)
    return ddl, json.loads(extra) if extra else {}


def plan(schema):
    tables = ddl_tables(schema.split("Observed formats")[0])
    checks = []
    for table, cols in tables.items():

        def first(pattern):
            return next((k for k in cols if re.fullmatch(pattern, k, re.I)), None)

        def add(label, expression, source=None):
            # Identifiers originate in ddl_tables' restricted grammar.
            sql = f"""SELECT '{table}.{label}' AS field, {expression} AS checks FROM {source or '"' + table + '"'}"""
            if len(checks) < 36 and sum(len(c) + 11 for c in checks) + len(sql) < 6100:
                checks.append(sql)

        level = first(r".*(?:lvl|level|depth)")
        label = first(r"(?:cat|category|class)_(?:nm|name|label)")
        if label and level:
            add(
                "hierarchy",
                "json_group_object(l,json_array(n,share))",
                f'(SELECT l,count(*) n,round(100.0*max(f)/sum(f),2) share FROM (SELECT "{level}" l,count(*) f FROM "{table}" WHERE "{level}" IS NOT NULL AND "{label}" IS NOT NULL GROUP BY "{level}","{label}") GROUP BY l ORDER BY l LIMIT 8)',
            )
        cost = first(r"prc|price|cost|amount")
        usd = first(r"(?:prc|price|cost|amount)_usd")
        if cost and usd:
            add(
                "units",
                f"json_array(count({cost}),count({usd}),sum(abs({cost}-100*{usd})<0.01),sum(abs({cost}-{usd})<0.01))",
            )
        clock = first(r"ts|timestamp|event_time|created_at|review_time")
        if clock:
            add(
                "clock",
                f'json_array(min("{clock}"),max("{clock}"),count("{clock}"),count(*))',
            )
        key = first(r"attr(?:ibute)?_key")
        val = first(r"attr(?:ibute)?_val(?:ue)?")
        if key and val and not re.search("legacy|archive", table, re.I):
            # Only the format of date-like attribute values, never raw product text.
            add(
                "dates",
                f"""json_array(substr(max(CASE WHEN lower("{key}") LIKE '%date%' AND length("{val}")<=32 THEN CASE WHEN "{val}" GLOB '*[12][0-9][0-9][0-9]' THEN 'suffix-YYYY' WHEN "{val}" GLOB '[12][0-9][0-9][0-9]*' THEN 'prefix-YYYY' END END),1,15))""",
            )
    return " UNION ALL ".join(checks)


def enrich(schema, answer):
    if answer.startswith("ERROR"):
        return schema
    try:
        out = parse_profile(answer)
        for k, v in out.items():
            if not re.fullmatch(
                r"\w+\.(?:hierarchy|units|clock|dates)", k
            ) or not isinstance(v, (list, dict)):
                return schema
        return schema + MARK + json.dumps(out, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        return schema


def calibrate(agent):
    if not agent.row["cold"] or agent.row.get("calibration"):
        return None
    sql = plan(agent.schema)
    if not sql:
        agent.row["calibration"] = "none"
        return None
    if not agent.errors:
        return dict(action="inspect", content=sql)
    question, observation = agent.errors[:2]
    if json.loads(question["content"])["content"] != sql:
        raise ValueError("check observation")
    output = (
        observation["content"]
        .split("Query feedback: ", 1)[1]
        .split("\nCompute one exact answer cell.", 1)[0]
    )
    agent.schema = enrich(agent.schema, output)
    agent.row["calibration"] = "measured" if MARK in agent.schema else "unavailable"
    del agent.errors[:2]
    return None
