"""Scope program and row filters separately by aligning dataset labels with measured table families."""

from __future__ import annotations
from itertools import permutations
import re
from brief import BRIEF, request


def names(brief):
    match = re.search(r"categories:\s*([^.]+)\.", brief, re.I)
    if not match:
        return []
    return [
        x.strip().lower()
        for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", match[1])
        if x.strip()
    ]


def describe(schema):
    ddl, separator, profile = schema.partition("Observed formats")
    tables = {}
    for line in ddl.splitlines():
        m = re.match(r'CREATE TABLE\s+["\x60]?([\w]+)["\x60]?\s*\(', line, re.I)
        if m:
            tables[m[1]] = line
    observations = {
        k: v
        for line in profile.splitlines()
        if " — " in line
        for k, v in [line.split(" — ", 1)]
    }
    return tables, observations, (separator + profile.split("\n")[0])


def families(tables):
    # Declared joins first. Place otherwise disconnected satellite tables
    # only if they share a unique family identifier in their table name.
    links = {t: {t} for t in tables}
    for t, ddl in tables.items():
        for fk in re.findall(r'REFERENCES\s+["\x60]?(\w+)', ddl, re.I):
            if fk in links:
                component = links[fk] | links[t]
                for member in component:
                    links[member] = component
    groups = sorted({tuple(sorted(x)) for x in links.values() if len(x) > 1})
    result = [set(g) for g in groups]
    for t, g in links.items():
        if len(g) > 1:
            continue
        tokens = set(t.lower().split("_"))
        hits = [
            i
            for i, f in enumerate(groups)
            if any(
                re.search(r"\d", k) and all(k in v.lower().split("_") for v in f)
                for k in tokens
            )
        ]
        if len(hits) == 1:
            result[hits[0]].add(t)
        else:
            result.append({t})
    return result


def infer(tables, observations, labels):
    groups = families(tables)
    if len(labels) != len(groups) or len(labels) > 6 or not labels:
        return {}

    def affinity(label, group):
        weight = 0
        for t in group:
            data = observations.get(t, "").lower()
            for item in data.split("; "):
                column, _, domain = item.partition(": ")
                if not re.search("cat|class|department|group|section", column):
                    continue
                values = [s.strip() for s in domain.split(",")]
                if label in values:
                    # Hierarchies carry evidence about the root. A product category
                    # field alone may contain labels from several datasets.
                    hierarchical = bool(re.search(r"level|lvl|depth", data))
                    weight += (
                        6
                        if hierarchical and label == values[0]
                        else (3 if hierarchical else 1)
                    )
        return weight

    rankings = sorted(
        (sum(affinity(label, g) for label, g in zip(order, groups)), order)
        for order in permutations(labels)
    )
    if rankings[-1][0] < len(groups) or (
        len(rankings) > 1 and rankings[-1][0] <= rankings[-2][0]
    ):
        return {}
    return {label: sorted(g) for label, g in zip(rankings[-1][1], groups)}


def mentioned(text, label):
    pattern = (
        r"\b"
        + r"\s+".join(
            re.escape(x[:-1]) + r"s?"
            if x.endswith("s") and len(x) > 3
            else re.escape(x)
            for x in label.split()
        )
        + r"\b"
    )
    return re.search(pattern, text, re.I) is not None


def project(schema, question, brief=BRIEF, expand=False):
    tables, obs, heading = describe(schema)
    mapping = infer(tables, obs, names(brief))
    if not mapping:
        return schema, [], {}
    scopes = [name for name in mapping if mentioned(question, name)]
    if (
        not scopes
        or expand
        or re.search(
            r"\ball (?:three |the )?(?:groups|datasets|departments)\b", question, re.I
        )
    ):
        scopes = list(mapping)
    chosen = [t for t in tables if any(t in mapping[k] for k in scopes)]
    show_facets = expand or re.search(
        r"\bmain[_ ]cat|\bprimary category\b", question, re.I
    )
    lines = [
        "Dataset scope inferred from live categories and table relationships. A dataset name selects its ENTIRE table family. Do not filter rows by this name, or require a taxonomy join for membership. Filter only explicitly named subcategories, properties or status."
    ]
    lines += [
        "Dataset " + k + " = ALL rows in " + ", ".join(mapping[k]) for k in scopes
    ]
    for t in chosen:
        ddl = tables[t]
        if not show_facets:
            ddl = re.sub(r",\s*main_cat(?:egory)?\s+TEXT\b", "", ddl, flags=re.I)
        lines.append(ddl)
    lines.append(heading)
    for t in chosen:
        fields = [
            v
            for v in obs.get(t, "").split("; ")
            if show_facets or not re.match(r"main_cat(?:egory)?:", v, re.I)
        ]
        if any(fields):
            lines.append(t + " — " + "; ".join(fields))
    return "\n".join(lines), scopes, mapping


def decide(agent):
    schema, scopes, mapping = project(
        agent.schema, agent.question, expand=bool(agent.errors)
    )
    agent.row["families"] = len(mapping)
    agent.row["selected"] = len(scopes)
    return request(agent, BRIEF, schema)
