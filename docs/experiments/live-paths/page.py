"""Refresh the one local data block in comparison.html from checked aggregates."""

from pathlib import Path
import argparse
import json
import re

import report

ROOT = Path(__file__).resolve().parent
BLOCK = re.compile(
    r'(<script type="application/json" id="observations">).*?(</script>)', re.S
)


def payload():
    data, walks, before, after, natural, example, comp = report.audit(ROOT / "results")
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

    def group(name):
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

    return dict(
        example=example,
        arms=report.ARMS,
        checks=checks,
        project=project(before),
        published=project(after),
        transfer={k: group(k) for k in ("all", "bridge", "comparison")},
        stable=len(comp["groups"]["stable_pass"]),
        critical=len(comp["critical"]),
    )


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
