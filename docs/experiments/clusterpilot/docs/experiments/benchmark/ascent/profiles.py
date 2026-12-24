"""Derive compact evidence from DDL and a charged aggregate. No task file access."""

from __future__ import annotations
import re
import json


def ddl_tables(schema):
    tables = {}
    for m in re.finditer(
        r'CREATE TABLE\s+["`]?([a-zA-Z_0-9]+)["`]?\s*\(', schema, re.I
    ):
        t = m[1]
        if t.lower().startswith("sqlite_"):
            continue
        end = schema.find("CREATE TABLE", m.end())
        body = (
            schema[m.end() : end if end != -1 else len(schema)]
            .strip()
            .rstrip(";")
            .rstrip(")")
        )
        cols = dict(
            re.findall(
                r'(?:^|,)\s*["`]?([a-zA-Z_0-9]+)["`]?\s+(INTEGER|BIGINT|REAL|TEXT|NUMERIC|FLOAT|VARCHAR|TIMESTAMP)\b',
                body,
                re.I,
            )
        )
        if cols:
            tables[t] = cols
    return tables


def probe(schema):
    # One format profile per table. Only public field types, small bounded domains and numeric ranges.
    pieces = []
    for t, cols in list(ddl_tables(schema).items())[:45]:
        parts = ["'n',count(*)"]
        for key, typ in cols.items():
            c = f'"{key}"'
            if re.search(
                r"(^id$|_id$|uid|email|address|customer|user|body|desc|title|ttl|content|reviewer|author|password|token|name$|phone|image|feature|feat_lst|attr_val)",
                key,
                re.I,
            ):
                continue
            if re.search(
                "(^|_)(cat|categor|status|type|vrf|verif|flag|attr_key|active|state|currency|unit|deleted)",
                key,
                re.I,
            ):
                value = f"json_array(count({c}),substr(group_concat(distinct substr({c},1,38)),1,84))"
            elif (
                re.search(
                    r"(^ts$|date|time|year|month|prc|price|_usd|cost|amount|rating|rtg|^avg_|_ct$|_v[0-9]+$)",
                    key,
                    re.I,
                )
                and typ != "TEXT"
            ):
                value = f"json_array(count({c}),min({c}),max({c}),round(avg({c}),3))"
            elif re.search(r"(^ts$|date|time)", key, re.I):
                value = f"json_array(count({c}),substr(min({c}),1,28),substr(max({c}),1,28))"
            else:
                continue
            parts.append(f"'{key}',{value}")
        if len(parts) < 2:
            continue
        pieces.append(
            f"""SELECT '{t}' AS source,json_object({",".join(parts[:24])}) AS summary FROM (SELECT * FROM "{t}" LIMIT 3000)"""
        )
    if not pieces:
        raise ValueError("empty profile")
    return " UNION ALL ".join(pieces)


def parse_profile(obs):
    result = {}
    for line in obs.splitlines()[2:]:
        key, sep, doc = line.partition(" | ")
        if not sep:
            raise ValueError("profile layout")
        result[key.strip()] = json.loads(doc)
    return result


def catalog(ddl, obs):
    data = parse_profile(obs)
    compact = "\n".join(
        " ".join(line.split())
        for line in ddl.split("\n\n")
        if "sqlite_sequence" not in line
    )
    notes = []
    for table, values in data.items():
        fields = []
        for name, item in values.items():
            if name == "n":
                continue
            seen, *sample = item
            count = "" if seen == values["n"] else f" ({seen}/{values['n']} present)"
            if seen == 0:
                fields.append(name + " all NULL in sample")
            elif len(sample) == 3:
                fields.append(
                    f"{name}: {sample[0]}..{sample[1]} mean {sample[2]}{count}"
                )
            else:
                fields.append(f"{name}: {'..'.join(str(v) for v in sample)}{count}")
        if fields:
            notes.append(table + " — " + "; ".join(fields))
    return (
        compact
        + "\nObserved formats from up to 3000 rows per table (not exhaustive):\n"
        + "\n".join(notes)
    )
