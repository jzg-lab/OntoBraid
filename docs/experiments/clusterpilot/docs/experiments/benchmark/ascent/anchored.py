"""Narrow the read-only context only when the current data supports a label.
Never grant access from category evidence. Applies only to the lab's generated/public catalogs.
"""

from collections import defaultdict
import re
import json
from agent import check, sha, readonly
from checked import run
from scope import describe, names, families, infer, mentioned
from brief import BRIEF
from profiles import ddl_tables, parse_profile
from calibrate import MARK, split, plan as formats
from field_notes import render, notes
from guide import instructions

LABELS = names(BRIEF)


def evidence_sql(schema, labels):
    if (
        not labels
        or len(labels) > 6
        or not all(re.fullmatch(r"[a-z0-9 ]+", label) for label in labels)
    ):
        return ""
    raw = describe(schema)[0]
    pieces = {}
    with_hierarchy = set()
    for t, ddl in raw.items():
        cols = ddl_tables(ddl).get(t, {})

        def field(pattern):
            return next((x for x in cols if re.fullmatch(pattern, x, re.I)), None)

        level = field(r".*(?:lvl|level|depth)")
        branch = field(r"(?:cat|category|class)_(?:nm|name|label)")
        direct = field("main_cat(?:egory)?")
        fk = re.search(
            r'FOREIGN KEY\s*\(\s*"?(\w+)"?\s*\)\s*REFERENCES\s+"?(\w+)"?\s*\(\s*"?(\w+)"?\s*\)',
            ddl,
            re.I,
        )
        if level and branch and fk and fk[2] in raw:
            key, parent, ref = fk.groups()
            with_hierarchy.add(parent)
            # At most one vote from each item for a unique root. Ambiguous items abstain.
            population = f'(SELECT count(*) FROM "{parent}")'
            source = f"""(SELECT CASE WHEN count(DISTINCT r."{branch}")=1 THEN min(r."{branch}") END value
            FROM "{t}" r JOIN "{parent}" p ON p."{ref}"=r."{key}"
            WHERE r."{level}"=(SELECT min("{level}") FROM "{t}") GROUP BY r."{key}")"""
            kind = "roots"
        elif direct:
            source = f'(SELECT "{direct}" value FROM "{t}")'
            population = "count(*)"
            kind = "domain"
        else:
            continue
        votes = ",".join(
            f"count(CASE WHEN lower(trim(value))='{label}' THEN 1 END)"
            for label in labels
        )
        pieces[t, kind] = (
            f"SELECT '{t}.{kind}' AS field,json_array({population},{votes}) AS checks FROM {source}"
        )
    return " UNION ALL ".join(
        sql
        for (t, kind), sql in pieces.items()
        if not (kind == "domain" and t in with_hierarchy)
    )


def match(schema, extra, labels):
    # A single row attribute is weaker than a declared hierarchy. Never fill a gap by elimination.
    candidates = defaultdict(list)
    for group in families(describe(schema)[0]):
        for kind in ("roots", "domain"):
            observed = [
                extra[t + "." + kind] for t in sorted(group) if t + "." + kind in extra
            ]
            if observed:
                break
        if len(observed) != 1:
            continue
        record = observed[0]
        if len(record) != len(labels) + 1 or any(
            type(v) != int or v < 0 for v in record
        ):
            continue
        total, *votes = record
        if total < 1 or sum(votes) > total:
            continue
        for label, n in zip(labels, votes):
            if n * 3 > total * 2:
                candidates[label].append(sorted(group))
    return {
        label: groups[0] for label, groups in candidates.items() if len(groups) == 1
    }


def plan(schema):
    old = formats(schema)
    extra = evidence_sql(schema, LABELS)
    merged = " UNION ALL ".join(x for x in (old, extra) if x)
    # One JSON pair per measurement avoids the cost of a padded, two-column
    # table in the fixed 1,800 character observation window. Keep the row cap.
    if not merged:
        return ""
    compact = f"SELECT json_array(field,json(checks)) AS measurement FROM ({merged})"
    return compact if readonly(compact) and merged.count(" UNION ALL ") < 50 else old


def enrich(schema, answer):
    if answer.startswith("ERROR") or len(answer) >= 1800:
        return schema
    try:
        if answer.startswith("measurement"):
            pairs = [json.loads(line) for line in answer.splitlines()[2:]]
            rows = dict(pairs)
            if not rows or len(pairs) != len(rows):
                return schema
        else:
            rows = parse_profile(answer)
        if not all(
            re.fullmatch(r"\w+\.(?:hierarchy|units|clock|dates|domain|roots)", k)
            and isinstance(v, (dict, list))
            for k, v in rows.items()
        ):
            return schema
        return schema + MARK + json.dumps(rows, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        return schema


def context(agent):
    original, extra = split(agent.schema)
    tables, obs, heading = describe(original)
    covered = match(original, extra, LABELS)
    previous = infer(tables, obs, LABELS)
    agent.row.update(
        supported=len(covered),
        scope_hash=sha(covered),
        sample_agreement=(previous == covered),
    )
    if covered and previous == covered:
        return render(agent)
    wanted = [label for label in LABELS if mentioned(agent.question, label)]
    if (
        agent.errors
        or not wanted
        or re.search(
            r"\ball (?:three |the )?(?:groups|datasets|departments)\b",
            agent.question,
            re.I,
        )
    ):
        wanted = LABELS
    limited = bool(wanted) and all(label in covered for label in wanted)
    selected = [
        t for t in tables if not limited or any(t in covered[k] for k in wanted)
    ]
    agent.row.update(
        families=len(covered), selected=len(wanted) if limited else len(LABELS)
    )
    # A partial or conflicting assignment must not remove potentially useful tables.
    projected = [tables[t] for t in selected]
    observed = {t: obs[t] for t in selected if t in obs}
    facts = [
        f"Observed dataset {k} covers all rows of {', '.join(g)}."
        for k, g in covered.items()
        if not limited or k in wanted
    ]
    if not limited:
        facts.append(
            "Scope is incomplete. Check applicability using observations; do not infer membership by elimination."
        )
    cols = ddl_tables("\n".join(projected))
    return "\n".join(
        facts
        + projected
        + [heading]
        + [f"{t} — {v}" for t, v in observed.items()]
        + [instructions(cols, observed, extra), notes(cols, observed, extra)]
    )


def decide(agent):
    if agent.row["cold"] and not agent.row.get("calibration"):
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
