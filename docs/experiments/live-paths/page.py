"""Refresh the one local data block in comparison.html from checked aggregates."""

import argparse
import json
import re
from pathlib import Path

import articles
import hints
import maintenance
import measurements
import reading_report
import report

ROOT = Path(__file__).resolve().parent
BLOCK = re.compile(
    r'(<script type="application/json" id="observations">).*?(</script>)', re.DOTALL
)


def payload():
    data, _, before, after, natural, example, comp = report.audit(ROOT / "results")
    checks = []
    for r in data:
        attrs = []
        for key in report.ARMS:
            item = r["out"][key]
            flags = (
                item["hit"]
                + 2 * item["strict"]
                + 4 * int(item["coverage"])
                + 8 * int(item["request"] is None)
            )
            attrs.append([flags, item["count"], item["tokens"]])
        checks.append([r["key"], r["audit"], r["selected"]["focused"], attrs])

    def project(rows):
        return [
            [
                r["task"],
                r["pending"],
                *[
                    sum(x["exact"] for x in r["modes"][mode])
                    for mode in ("registered", "checked", "strict")
                ],
            ]
            for r in rows
        ]

    def training_summary(name):
        part = [r for r in natural if name == r["group"] or name == "all"]
        return {
            a: [
                len(part),
                sum(r["out"][a]["em"] for r in part),
                sum(r["out"][a]["coverage"] for r in part),
                round(sum(r["out"][a]["f1"] for r in part) * 100 / len(part), 2),
            ]
            for a in report.NATURAL
        }

    root = ROOT / "results"
    records = articles.verify_all(root)
    trials = reading_report.verified(root, records)
    full = articles.sections(records)
    for group, metrics in full.items():
        items = (
            records if group == "all" else [r for r in records if r["group"] == group]
        )
        changes = [
            r["out"]["connected"]["em"] - r["out"]["lexical"]["em"] for r in items
        ]
        metrics["direct"] = [changes.count(1), changes.count(-1)]
    return {
        "validation": full,
        "reading": reading_report.sections(trials["reading"], reading_report.READ),
        "pointers": {
            part: reading_report.sections(trials[part], reading_report.POINTERS)
            for part in ("dev", "held")
        },
        "management": maintenance.audit(root),
        "hints": {k: v["total"] for k, v in hints.combined(root).items()},
        "starts": articles.start_counts(root, records),
        "exposure": articles.exposure(root, records),
        "meaning": report.semantic(root),
        "scale": measurements.audit(root),
        "paths": report.topology(root),
        "example": example,
        "arms": report.ARMS,
        "checks": checks,
        "project": project(before),
        "published": project(after),
        "transfer": {k: training_summary(k) for k in ("all", "bridge", "comparison")},
        "stable": len(comp["groups"]["stable_pass"]),
        "critical": len(comp["critical"]),
    }


def render(page):
    data = json.dumps(payload(), ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    content, count = BLOCK.subn(lambda m: m[1] + data + m[2], page)
    if count != 1:
        raise ValueError("expected one observation block")
    return content


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--write", action="store_true")
    options = args.parse_args()
    path = ROOT / "comparison.html"
    page = path.read_text()
    content = render(page)
    if options.write:
        path.write_text(content)
    elif content != page:
        raise ValueError("refresh the local report with --write")
    print("page data verified")
