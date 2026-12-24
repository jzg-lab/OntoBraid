"""Extract only published numeric comparison columns. No participant submissions."""

import math
import json
import re
import statistics
from bs4 import BeautifulSoup
from measure import W, sha, put, previous, load, digest, UP

WEB = W / "sources"


def soup(tag):
    return BeautifulSoup((WEB / (tag + ".html")).read_bytes(), "html.parser")


def rows(tag, section):
    box = soup(tag).find(id=section)
    return [
        [
            cell.get_text(" ", strip=True)
            for cell in row.find_all(["td", "th"], recursive=False)
        ]
        for row in box.find_all("tr")
    ]


def cl():
    d = json.loads((W / "cl.json").read_text())
    assert len(d["task_summary"]) == 72 and len(d["run_points"]) == 340
    assert {r["tasks_included"] for r in d["leaderboard"]} == {6}
    out = {}
    for r in d["task_summary"]:
        key = r["task"]
        points = [
            a
            for a in d["run_points"]
            if a["task"] == key and a["run_name"] == r["run_name"]
        ]
        raw = [p["reward"] for p in sorted(points, key=lambda x: x["run_index"])]
        assert len(raw) == r["n_runs"] and all(
            p["instance_count"] == r["n_instances"] for p in points
        )
        assert math.isclose(r["reward_mean"], statistics.mean(raw), abs_tol=1e-10)
        if len(raw) > 1:
            assert math.isclose(
                r["reward_se"],
                statistics.stdev(raw) / math.sqrt(len(raw)),
                abs_tol=1e-9,
            )
        out.setdefault(key, {})[r["run_name"]] = dict(
            values=raw, mean=r["reward_mean"], se=r["reward_se"], n=r["n_instances"]
        )
    assert len(out) == 6 and all(len(table) == 12 for table in out.values())
    return dict(
        date=d["last_updated"],
        entries=out,
        overall={
            q["display_name"]: q["normalized_reward_mean"] for q in d["leaderboard"]
        },
    )


def hotpot():
    dev = {}
    reading = False
    for row in rows("hp", "S5.T3"):
        if len(row) == 1:
            reading = row[0] == "HotpotQA"
        elif reading:
            dev[row[-3].split(" et")[0]] = [float(row[-2]), float(row[-1])]
    assert len(dev) == 7 and max(x[0] for x in dev.values()) == 97.52
    board = soup("hotpot").select("table")[0]
    rankings = []
    for r in board.select("tr")[2:]:
        cells = [c.get_text(" ", strip=True) for c in r.select("td")]
        if cells and cells[0].split()[0].isdigit():
            rankings.append(int(cells[0].split()[0]))
            if len(rankings) == 1:
                assert "Beam Retrieval" in cells[1]
                top = list(map(float, cells[-6:]))
    assert top == [72.69, 85.04, 66.25, 90.09, 50.53, 77.54]
    return dict(retrieval_dev=dev, official_test_top=top, numbered=len(rankings))


def memory():
    # Table 3 prints GPT-4o-mini again as a highlighted reference.
    table = {}
    for row in rows("mab", "S4.T3"):
        if len(row) != 16 or row[0] == "Agent Type":
            continue
        if row[0] == "GPT-4o-mini":
            assert list(map(float, row[1:-1])) == table["GPT-4o-mini (128K)"][:-1]
            continue
        table[row[0]] = list(map(float, row[1:]))
    assert len(table) == 22
    sea = {}
    text = soup("2612.13756").find(id="A4.T2").get_text(" ", strip=True)
    text = re.sub(
        r"±\s+\\pm\s+\d+\.\d+", "", text.split("Overall ", 1)[1].split("Table D.2:")[0]
    )
    for part in re.split(r"(gpt-5(?:\.4)?-mini)", text):
        part = part.strip()
        if not part:
            continue
        if part.startswith("gpt-"):
            group = part
            continue
        matches = re.findall(r"(.+?)\s+((?:\d+\.\d+\s+){10}\d+\.\d+)", part)
        for label, numbers in matches:
            sea[group + " / " + label.strip()] = list(map(float, numbers.split()))
    assert (
        len(sea) == 18
        and max(r[8] for r in sea.values()) == 95.3
        and max(r[9] for r in sea.values()) == 39
    )
    resolver = []
    for r in rows("2610.09193", "S3.T1"):
        if r[0] in ("Single-hop", "Multi-hop"):
            resolver.append(list(map(int, r[1:5])))
    assert resolver == [[100, 95, 93, 88], [95, 62, 73, 36]]
    return {
        "author_columns": [
            "doc_single",
            "doc_multi",
            "lme",
            "event",
            "AR",
            "classes",
            "movie",
            "TTL",
            "summary",
            "detective",
            "LRU",
            "fc_single",
            "fc_multi",
            "SF",
            "overall",
        ],
        "authors": table,
        "sea_columns": [
            "doc_single",
            "doc_multi",
            "lme",
            "event",
            "classes",
            "movie",
            "summary",
            "detective",
            "fc_single",
            "fc_multi",
            "overall",
        ],
        "sea": sea,
        "resolver": resolver,
    }


def long():
    data = {}
    for row in rows("long", "A5.T9")[3:]:
        if len(row) == 10:
            key = row.pop(0)
        data[key + " / " + row[0]] = list(map(float, row[1:5]))
    assert len(data) == 12 and max(x[0] for x in data.values()) == 0.762
    return data


def loco():
    # Double checked against Table 2 and 3 of the authors' release PDF.
    # Columns: single, multi, time, open, adversarial, overall.
    data = {
        "Mistral-7B-Instruct-v0.2 / 8K": [19.1, 15.1, 9.3, 8.6, 28.9, 18.7],
        "Llama-2-70B-chat / 4K": [20.8, 18.2, 15.9, 18.8, 15.7, 18.4],
        "Llama-3-70B-Instruct / 4K": [17.0, 17.0, 12.0, 13.0, 80.0, 30.1],
        "GPT-3.5-turbo / 4K": [23.8, 18.0, 15.6, 20.4, 34.8, 23.9],
        "GPT-3.5-turbo / 8K": [38.5, 25.1, 22.7, 25.9, 28.7, 31.2],
        "GPT-3.5-turbo / 12K": [45.7, 32.4, 25.5, 23.4, 21.5, 34.0],
        "GPT-3.5-turbo / 16K": [52.6, 36.7, 24.3, 24.0, 14.8, 35.9],
        "Gemini-1.0-Pro / 32K": [62.4, 35.3, 34.2, 19.0, 5.2, 39.1],
        "Claude-3-Sonnet / 200K": [70.7, 38.1, 26.9, 52.0, 2.5, 42.8],
        "GPT-4-turbo / 128K": [72.3, 51.5, 51.4, 38.5, 15.7, 51.6],
        "Dialog 5": [53.3, 31.2, 35.4, 25.0, 21.5, 38.8],
        "Dialog 10": [56.9, 34.6, 34.5, 23.9, 17.5, 39.7],
        "Dialog 25": [59.9, 38.7, 37.2, 25.0, 12.8, 41.0],
        "Dialog 50": [60.1, 40.6, 36.9, 22.4, 9.9, 40.5],
        "Observation 5": [54.3, 36.3, 40.7, 26.5, 32.5, 43.3],
        "Observation 10": [54.6, 39.2, 40.5, 24.4, 28.5, 42.8],
        "Observation 25": [54.7, 41.2, 38.8, 25.8, 24.7, 42.1],
        "Observation row 4 (printed k=5)": [54.1, 41.6, 37.6, 24.4, 20.4, 40.6],
        "Summary 2": [32.8, 22.4, 32.9, 19.0, 25.3, 29.0],
        "Summary 5": [35.1, 26.0, 37.4, 21.2, 23.5, 30.9],
        "Summary 10": [36.0, 29.9, 37.5, 22.2, 24.0, 32.0],
    }
    assert len(data) == 21
    return data


def archive_replay():
    checks = {}
    root = UP / "breadth/results"
    for name in [
        "band-0",
        "band-1",
        "study-0",
        "study-1",
        "cards-0",
        "cards-1",
        "selection",
    ]:
        a = json.loads((W / (name + ".json")).read_text())
        assert a == json.loads((root / (name + ".json")).read_text())
        checks[name] = digest(a)
    for name in ["mab-grade", "targeted-grade"]:
        a = load(W / (name + ".jsonl"))
        assert a == load(previous("breadth", name))
        checks[name] = digest(a)
    additions = {}
    for prefix, n in [("interval", 6), ("reserve", 3), ("growth", 6), ("retail", 4)]:
        group = sorted(W.glob(prefix + "-*.json"))
        assert len(group) == n
        for p in group:
            additions[p.stem] = json.loads(p.read_text())
    assert additions["interval-fill"] == additions["interval-list"]
    assert additions["growth-smooth"] == additions["growth-list"]
    replicate = json.loads((W / "sales-replicate.json").read_text())
    assert len(replicate) == 11
    for tag, rec in replicate.items():
        assert rec["digest"] == digest(
            additions["growth-product" if tag == "product-list" else tag]
        )
    put(
        "streams",
        dict(
            runs=additions,
            checked=checks,
            replicate=replicate,
            stress=json.loads((W / "counterexamples.json").read_text()),
        ),
    )


if __name__ == "__main__":
    hashes = {
        tag: sha(W / path)
        for tag, path in {
            "cl": "cl.json",
            "mab": "sources/mab.html",
            "long": "sources/long.html",
            "hp": "sources/hp.html",
            "hotpot": "sources/hotpot.html",
            "loco": "loco/static/paper/locomo.pdf",
            "sea": "sources/2612.13756.html",
            "resolver": "sources/2610.09193.html",
        }.items()
    }
    assert (
        hashes["cl"]
        == json.loads((UP / "breadth/results/inputs.json").read_text())["cl-board.json"]
    )
    put(
        "references",
        dict(
            cl=cl(),
            hotpot=hotpot(),
            mab=memory(),
            long=long(),
            loco=loco(),
            hashes=hashes,
        ),
    )
    archive_replay()
