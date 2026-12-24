"""Generate or check the portable report from an already sealed result."""

import json
from audit import HERE, ARMS, p, check, seal


def render(folder):
    check(seal(folder) == (folder / "evidence.sha256").read_text(), "evidence hashes")
    table = {}
    for arm in ARMS:
        records = []
        for i in range(5):
            rows = p.read(folder / f"{arm}-{i}.json.gz")["rows"]
            for row in rows:
                t = row["turns"]
                error = next((x["error"] for x in t if "error" in x), None)
                status = (
                    "timeout"
                    if row["timeout"]
                    else error
                    or row.get("stopped")
                    or ("scalar" if row["automatic"] else "answer")
                )

                def refs(k):
                    return [rows[n - 1]["qid"] for n in row[k]]

                records.append(
                    [
                        row["qid"],
                        int(row["correct"]),
                        row["reward"],
                        len(row["queries"]),
                        len(t),
                        sum(x.get("tokens") or 0 for x in t),
                        status,
                        refs("hits"),
                        refs("warnings"),
                    ]
                )
        table[arm] = records
    payload = json.dumps(table, separators=(",", ":")).replace("<", "\\u003c")
    return (HERE / "view.template").read_text().replace("/*RECORDS*/", payload)


if __name__ == "__main__":
    body = render(HERE / "official02")
    page = HERE / "comparison.html"
    if not page.exists():
        with page.open("x") as out:
            out.write(body)
    check(page.read_text() == body, "report differs")
    print("Verified offline report")
