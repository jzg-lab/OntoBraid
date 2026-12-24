"""Offline, standard-library-only accounting of scored and unscored runs. Python 3.12+."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import mean, median, stdev

SECOND_N = 45211
HERE = Path(__file__).resolve().parent
RESULTS = Path(os.environ.get("STANDINGS_OUT", HERE / "results"))
B = HERE.parent / "breadth/results"
L = HERE.parent / "live-paths/results"

if not __debug__:
    raise RuntimeError("Integrity checks require Python without -O")


def digest(obj):
    return hashlib.sha256(
        json.dumps(
            obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(name, root=RESULTS):
    return json.loads((root / (name + ".json")).read_bytes())


def rows(name, n, root=RESULTS, key="key"):
    with gzip.open(root / (name + ".jsonl.gz")) as f:
        data = list(map(json.loads, f))
    result = {r[key]: r for r in data}
    assert n == len(data) == len(result), (name, n, len(data), len(result))
    return result


def verify(root, strict=False):
    found = set()
    for line in (root / "SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ")
        assert Path(name).name == name and name not in found
        assert sha(root / name) == h, name
        found.add(name)
    assert found
    if strict:
        assert found == {p.name for p in root.iterdir() if p.name != "SHA256SUMS"}


def close(a, b, eps=1e-9):
    assert math.isclose(a, b, rel_tol=0.0, abs_tol=eps), (a, b)


def unit(a):
    assert 0 <= a <= 1
    return a


def pct(values):
    return round(100 * mean(unit(x) for x in values), 6)


def keyed(a, b):
    assert a.keys() == b.keys()
    for k, x in a.items():
        assert x["question"] == b[k]["question"] and x["group"] == b[k]["group"]
        if "out" in x:
            assert not x["out"].keys() & b[k]["out"].keys()
            x["out"].update(b[k]["out"])


def paired(a, b):
    diff = [unit(y) - unit(x) for x, y in zip(a, b, strict=True)]
    return dict(
        n=len(diff),
        better=sum(x > 1e-12 for x in diff),
        worse=sum(x < -1e-12 for x in diff),
        change=round(100 * mean(diff), 6),
    )


def place(val, refs):
    """Insert into one specified column at full precision. Ties share a place."""
    if val is None:
        return None
    assert refs and math.isfinite(val) and all(math.isfinite(s) for s in refs)
    return dict(
        position=1 + sum(v > val + 1e-10 for v in refs),
        total=1 + len(refs),
        tied=sum(abs(v - val) <= 1e-10 for v in refs),
        best=max(refs),
    )


def leave_out(groups):
    """Sensitivity when a whole source is omitted. Not an independent confidence interval."""
    assert len(groups) >= 2 and all(len(g) > 0 for g in groups)
    total = sum(len(x) for x in groups)
    scores = [math.fsum(unit(t) for t in g) for g in groups]
    amount = math.fsum(scores)
    trials = [
        100 * (amount - s) / (total - len(g))
        for s, g in zip(scores, groups, strict=True)
    ]
    return [round(min(trials), 6), round(max(trials), 6)]


def lead_below(hits, n, best):
    """How many correct trials can change before the strict numerical lead is lost?"""
    assert isinstance(n, int) and n > 0 and 0 <= hits <= n
    return max(0, hits - math.floor(n * unit(best) + 1e-10))


def checks(raw, avg, se):
    assert len(raw) == 5 and all(math.isfinite(x) for x in raw)
    close(mean(raw), avg)
    close(stdev(raw) / math.sqrt(5), se)
    return dict(mean=avg, se=se, runs=raw)


def bench_cl(ref):
    streams = read("streams")
    sources = {}
    for k, h in streams["checked"].items():
        if k in ["mab-grade", "targeted-grade"]:
            vals = list(rows(k, 3271 if k == "mab-grade" else 800, B).values())
        else:
            vals = read(k, B)
            if k != "selection":
                sources[k] = vals
        assert digest(vals) == h
    assert len(streams["checked"]) == 9
    assert len(sources) == 6 and len(streams["runs"]) == 19
    sources.update(streams["runs"])
    for k, v in streams["replicate"].items():
        data = sources["growth-product" if k == "product-list" else k]
        assert digest(data) == v["digest"] and v["mode"] == "replicate"
        close(data["mean"], v["average"])
    assert len(streams["replicate"]) == 11
    assert sources["interval-list"] == sources["interval-fill"]
    assert sources["growth-list"] == sources["growth-smooth"]
    items = ref["entries"]
    assert (
        len(items) == 6
        and len(ref["overall"]) == 12
        and all(len(d) == 12 for d in items.values())
    )
    assert sum(len(x["values"]) for d in items.values() for x in d.values()) == 340
    for entries in items.values():
        for q in entries.values():
            vals = q["values"]
            close(q["mean"], mean(vals))
            if len(vals) > 1:
                checks(vals, q["mean"], q["se"])

    def compare(name, raw, avg, se, ranked=True):
        d = items[name]
        result = checks(raw, avg, se)
        result["task"] = name
        result["leader"] = max(d, key=lambda s: d[s]["mean"])
        result["best"] = d[result["leader"]]["mean"]
        result["highest_run"] = max(max(r["values"]) for r in d.values())
        result["above"] = sum(v > result["best"] for v in raw) if ranked else None
        result["reference"] = (
            place(avg, [r["mean"] for r in d.values()]) if ranked else None
        )
        result["five_only"] = (
            place(avg, [r["mean"] for r in d.values() if len(r["values"]) == 5])
            if ranked
            else None
        )
        return result

    out = {}
    for key, r in sources.items():
        task = r["task"]
        assert len(r["runs"]) == 5
        for t in r["runs"]:
            assert {len(t["rewards"])} == {v["n"] for v in items[task].values()}
            close(t["score"], sum(t["rewards"]))
        ranked = not key.startswith(("growth-", "retail-", "reserve-"))
        out[key] = compare(
            task, [t["score"] for t in r["runs"]], r["mean"], r["sem"], ranked
        )
    for k in ["study", "cards", "band"]:
        a, b = [sources[k + "-" + str(j)]["runs"] for j in range(2)]
        assert [t["ids"] for t in a] == [t["ids"] for t in b]
        out[k + "-1"]["gain"] = [
            y["score"] - x["score"] for x, y in zip(a, b, strict=True)
        ]
    for tag in ["window", "average", "pool", "spacing", "fill"]:
        group = sources["interval-" + tag]["runs"]
        assert [q["ids"] for q in group] == [
            q["ids"] for q in sources["band-1"]["runs"]
        ]
        out["interval-" + tag]["gain"] = [
            q["score"] - r["score"]
            for q, r in zip(group, sources["band-1"]["runs"], strict=True)
        ]
    old = read("historical", B)
    assert old["correct"] == 184 and old["model_calls"] == 244
    assert [(v["run"], v["n"]) for v in read("selection", B)] == [
        (i, j) for i in range(5) for j in range(1, 41)
    ]
    out["database"] = compare(
        "database_exploration", old["scores"], old["mean"], old["sem"]
    )
    cases = streams["stress"]
    assert len(cases) == 100
    return dict(
        standings=out,
        stress={
            a: {t: sum(c[a][t] for c in cases) for t in ("early", "late")}
            for a in ("spacing", "fill")
        },
        overall=None,
        code=None,
        official_position=None,
    )


def ndcg(ranks, relevant, k):
    def discount(pos):
        return 1 if pos == 0 else 1 / math.log2(pos + 1)

    return sum(discount(i) for i, v in enumerate(ranks[:k]) if v in relevant) / sum(
        discount(i) for i in range(min(k, len(relevant)))
    )


def sessions(tag, ref):
    data = rows(tag, 500, key="index")
    skip = Counter(x["skip"] for x in data.values())
    assert set(data) == set(range(500))
    if tag != "original":
        assert skip == {None: 419, "abs": 30, "no_target": 51}
        past = rows(tag, 500, B, "index")
        for k, x in data.items():
            assert all(
                x[v] == past[k][v]
                for v in ("n", "index", "category", "evidence", "skip")
            )
            assert x["arms"]["original"] == past[k]["weighted"]
            x["arms"]["flat"] = past[k]["flat"]
    group = [x for x in data.values() if not x["skip"]]
    names = {"flat", "turn", "facts", "semantic", "mixed", "original"}
    for x in data.values():
        assert x["arms"].keys() == names
        for arm, d in x["arms"].items():
            top = d["top"]
            assert len(top) == len(set(top)) <= 10 and all(0 <= i < x["n"] for i in top)
            if x["skip"]:
                assert set(d) == {"top"}
                continue
            gold = set(x["evidence"])
            assert gold and all(0 <= i < x["n"] for i in gold)
            for k in [5, 10]:
                first = set(top[:k])
                any_hit, all_hit, discounted = d[str(k)]
                assert any_hit == bool(gold & first) and all_hit == (gold <= first)
                close(discounted, ndcg(top, gold, k))
    arms = {}
    for name in sorted(names):
        arms[name] = {}
        for size in ["5", "10"]:
            outcome = [x["arms"][name][size] for x in group]
            any_hit, hits, discounted = zip(*outcome, strict=True)
            prior = [x["arms"]["original"][size][1] for x in group]
            col = 0 if size == "5" else 2
            arms[name][size] = dict(
                count=int(sum(hits)),
                margin=lead_below(
                    int(sum(hits)), len(group), max(v[col] for v in ref.values())
                )
                if tag != "small"
                else None,
                all=pct(hits),
                any=pct(any_hit),
                ndcg=pct(discounted),
                pair=paired(prior, hits),
                table=place(mean(hits), [v[col] for v in ref.values()])
                if tag != "small"
                else None,
            )
    by_type = {}
    for label in sorted({x["category"] for x in group}):
        sel = [x for x in group if x["category"] == label]
        by_type[label] = dict(
            n=len(sel),
            top5={
                n: int(sum(x["arms"][n]["5"][1] for x in sel)) for n in sorted(names)
            },
        )
    return dict(
        count=len(group),
        abs=skip["abs"],
        no_target=skip["no_target"],
        arms=arms,
        by_type=by_type,
        qa=None,
        official_position=None,
    )


def unscored(name, n):
    data = rows("answer-" + name, n)
    assert all(x["grade"] is None for x in data.values())
    if name.endswith("-qa"):
        assert set(data) == {str(i) for i in range(n)}
    result = dict(
        n=n, score=None, mean_words=round(mean(x["words"] for x in data.values()), 3)
    )
    return result | usage(list(data.values()))


def usage(entries):
    assert all(
        r["tokens"] >= r["generated"] >= 0
        and r["elapsed_ms"] >= 0
        and r["finish"] in {"stop", "length"}
        for r in entries
    )
    return dict(
        tokens=sum(x["tokens"] for x in entries),
        generated=sum(x["generated"] for x in entries),
        empty=sum(x["empty"] for x in entries),
        length=sum(x["finish"] == "length" for x in entries),
        median_ms=median(x["elapsed_ms"] for x in entries),
    )


def partition_by_group(entries, groups):
    return {g: [e for e in entries if e["group"] == g] for g in groups}


def refusal_matrix(entries, arm):
    assert len(entries) == 1986
    right = sum(r["group"] == 5 and r["flags"][arm] for r in entries)
    wrong = sum(r["group"] != 5 and r["flags"][arm] for r in entries)
    assert all(
        r["flags"][arm] == bool(r["out"][arm]["score"])
        for r in entries
        if r["group"] == 5
    )
    return dict(
        correct=right,
        wrong=wrong,
        missed=446 - right,
        refused=right + wrong,
        precision=round(100 * right / (right + wrong), 6) if right + wrong else None,
        recall=round(100 * right / 446, 6),
        f1=round(200 * right / (446 + right + wrong), 6),
    )


def ordinary_columns(ref):
    """Reconstruct paper rows in printed column order, not integer category order."""
    sizes = (841, 282, 321, 96, 446)
    assert len(ref) == 21
    rebuilt = {}
    for k, row in ref.items():
        # Paper per-category and overall values are both rounded to one decimal.
        score = sum(n * p for n, p in zip(sizes, row[:5], strict=True)) / 1986
        assert abs(score - row[5]) <= 0.100001
        rebuilt[k] = sum(n * p for n, p in zip(sizes[:4], row[:4], strict=True)) / 1540
    return rebuilt


def rounded_place(score, refs):
    values = list(refs)
    rank = place(score, values)
    rank["range"] = [place(score + d, values)["position"] for d in (0.05, -0.05)]
    return rank


def per_dialogue(data, arm, ref, ordinary):
    vals = [r["out"][arm] for r in data.values()]
    normal = [r for r in data.values() if r["group"] != 5]
    all_scores = [x["score"] for x in vals]
    simple = [r["out"][arm]["score"] for r in normal]
    by_category = {
        str(cat): pct(x["out"][arm]["score"] for x in items)
        for cat, items in partition_by_group(data.values(), range(1, 6)).items()
    }
    indices = [v for v in vals if v["read"] is not None]
    assert len(normal) == 1540 and len(indices) == 1982
    by_episode = []
    for i in range(10):
        items = [x for x in normal if x["episode"] == i]
        by_episode.append(
            dict(n=len(items), f1=pct(x["out"][arm]["score"] for x in items))
        )
    return dict(
        overall=pct(all_scores),
        leave_out=leave_out(
            [
                [r["out"][arm]["score"] for r in data.values() if r["episode"] == i]
                for i in range(10)
            ]
        ),
        ordinary=pct(simple),
        ordinary_derived=rounded_place(100 * mean(simple), ordinary.values()),
        category=by_category,
        adversarial=by_category["5"],
        episodes=by_episode,
        cited=pct(x["recall"] for x in indices),
        read=pct(x["read"] for x in indices),
        official_recall=pct(x["recall"] for x in vals),
        transfer=paired([r["out"]["direct"]["score"] for r in normal], simple),
        refusal=refusal_matrix(list(data.values()), arm),
        table=rounded_place(100 * mean(all_scores), [v[-1] for v in ref.values()]),
        **usage(vals),
    )


def dialog(ref):
    ordinary = ordinary_columns(ref)
    data = rows("dialogues", 1986)
    notes = rows("observations", 1986)
    review = rows("binding", 1986)
    scoped = rows("named", 1986)
    decisions = rows("abstention", 1986)
    assert scoped.keys() == decisions.keys() == data.keys()
    assert sum(d["named"] for d in decisions.values()) == 1813
    previous = rows("loco-grade", 1986, B)
    assert data.keys() == notes.keys() == previous.keys() == review.keys()
    verdicts = Counter()
    assert Counter(r["group"] for r in data.values()) == {
        1: 282,
        2: 321,
        3: 96,
        4: 841,
        5: 446,
    }
    for k, row in data.items():
        before = previous[k]
        assert row["episode"] == notes[k]["episode"] == before["episode"]
        assert row["group"] == notes[k]["group"] == int(before["group"])
        assert row["out"]["direct"]["request"] == before["request"]
        row["out"].update(notes[k]["out"])
        assert all(row[field] == review[k][field] for field in ("group", "episode"))
        row["out"].update(review[k]["out"])
        assert all(row[field] == scoped[k][field] for field in ("group", "episode"))
        row["out"].update(scoped[k]["out"])
        d = row["out"]
        assert decisions[k]["hashes"] == {a: v["response"] for a, v in d.items()}
        row["flags"] = decisions[k]["flags"]
        reviewed = d["reviewed"]
        verdict = reviewed["review"]
        verdicts[verdict["verdict"] if verdict else "not_sent"] += 1
        assert reviewed["request"] == d["nearby"]["request"]
        assert reviewed["tokens"] == d["nearby"]["tokens"] + (
            verdict["tokens"] if verdict else 0
        )
        if verdict and verdict["verdict"] == "no":
            assert reviewed["response"] == digest("Not mentioned")
        else:
            assert reviewed["response"] == d["nearby"]["response"]
        assert d["speakers"]["read"] == d["calendar"]["read"]
        assert d["attribution"]["read"] == d["nearby"]["read"]
        assert d["nearby"]["read"] == d["dated"]["read"]
        assert d["notes"]["recall"] == d["sources"]["recall"]
        assert d["personal"]["recall"] == d["grounded"]["recall"]
        assert d["direct"]["read"] == before["weighted5"]
        for a, x in d.items():
            if x["read"] is None:
                assert x["recall"] == 1
            elif a in ("notes", "sources", "personal", "grounded"):
                assert 0 <= x["read"] <= x["recall"]
            else:
                assert x["read"] == x["recall"]
    assert sum(r["out"]["direct"]["read"] is None for r in data.values()) == 4
    output = {}
    for arm in [
        "direct",
        "hybrid",
        "nearby",
        "dated",
        "notes",
        "sources",
        "personal",
        "grounded",
        "attribution",
        "speakers",
        "calendar",
        "reviewed",
    ]:
        output[arm] = per_dialogue(data, arm, ref, ordinary)
    normal = [r for r in data.values() if r["group"] != 5]
    transfer = {}
    for a, b in [
        ("direct", "hybrid"),
        ("hybrid", "nearby"),
        ("nearby", "dated"),
        ("notes", "sources"),
        ("notes", "personal"),
        ("sources", "grounded"),
        ("personal", "grounded"),
        ("hybrid", "sources"),
        ("nearby", "attribution"),
        ("attribution", "speakers"),
        ("speakers", "calendar"),
        ("nearby", "reviewed"),
    ]:

        def vector(name):
            return [x["out"][name]["score"] for x in normal]

        transfer[b + "-vs-" + a] = paired(vector(a), vector(b)) | dict(
            episodes=paired(
                [x["f1"] / 100 for x in output[a]["episodes"]],
                [x["f1"] / 100 for x in output[b]["episodes"]],
            )
        )
    policies = {}
    for strategy in ("repair", "confirm", "guard"):
        cost = 0
        uses = 0
        calls = 0
        for k, r in data.items():
            route = decisions[k]["routes"][strategy]
            a = "grounded" if route["use"] else "nearby"
            assert route["use"] <= route["second"]
            if strategy == "repair":
                assert route["second"] == route["use"] == r["flags"]["nearby"]
            if strategy == "confirm":
                assert route["second"] != r["flags"]["nearby"] and route["use"] == (
                    route["second"] and r["flags"]["grounded"]
                )
            if strategy == "guard" and route["second"]:
                assert not r["flags"]["nearby"] and decisions[k]["named"]
            r["out"][strategy] = r["out"][a]
            r["flags"][strategy] = r["flags"][a]
            calls += route["second"]
            uses += route["use"]
            cost += (
                r["out"]["nearby"]["tokens"]
                + route["second"] * r["out"]["grounded"]["tokens"]
            )
        general = [r["out"][strategy]["score"] for r in normal]
        scores = [r["out"][strategy]["score"] for r in data.values()]
        policies[strategy] = dict(
            ordinary=pct(general),
            overall=pct(scores),
            tokens=cost,
            called=calls,
            uses=uses,
            refusal=refusal_matrix(list(data.values()), strategy),
            moves=paired([r["out"]["nearby"]["score"] for r in normal], general),
            table=place(100 * mean(scores), [v[-1] for v in ref.values()]),
        )
    repeats = {}
    for plain, named in [("notes", "personal"), ("sources", "grounded")]:
        equal = [
            x["out"]
            for x in data.values()
            if x["out"][plain]["request"] == x["out"][named]["request"]
        ]
        repeats[named] = dict(
            identical=len(equal),
            drift=sum(x[plain]["response"] != x[named]["response"] for x in equal),
        )
    return dict(
        policies=policies,
        repeats=repeats,
        arms=output,
        transfer=transfer,
        verdicts=dict(verdicts),
        calendar_changed=sum(
            r["out"]["calendar"]["response"] != r["out"]["speakers"]["response"]
            for r in data.values()
        ),
        official_position=None,
        old_changes=sum(
            row["out"]["direct"]["response"] != previous[k]["response"]
            for k, row in data.items()
        ),
    )


def independent_dialogues(ref):
    stages = read("inventory")["batches"]
    built = rows("turn-index", 5882)
    calls = stages["turn-index"]
    assert (
        calls["input_hashes"]["turn-index"]
        == read("turn-index-lock", HERE)["turn-index.jobs"]
    )
    assert len({x["request"] for x in built.values()}) == calls["unique"] == 5882
    for item in built.values():
        assert item["kind"] in ("note", "none", "limit")
        assert (item["kind"] == "limit") == (item["finish"] == "length")
        if item["kind"] != "note":
            assert item["origin"] == item["shown"]
    expanded = usage(list(built.values()))
    notes = [x for x in built.values() if x["kind"] == "note"]
    inspection = dict(
        longer=sum(x["reply_chars"] > x["source_chars"] for x in notes),
        source_chars=sum(x["source_chars"] for x in notes),
        reply_chars=sum(x["reply_chars"] for x in notes),
        new_digits=sum(x["added_digits"] for x in notes),
    )
    for key, value in expanded.items():
        if key != "median_ms":
            assert value == calls["total_tokens" if key == "tokens" else key]
    methods = {
        "turns": (
            "own",
            "wide",
            "date",
            "brief",
            "linked",
            "joined",
            "merged",
            "computed",
        ),
        "ten": ("ten_plain", "ten_date", "ten_merged", "ten_computed"),
    }
    basic = rows("dialogues", 1986)
    target = rows("turns", 1986)
    previous = rows("named", 1986)
    wide = rows("ten", 1986)
    assert basic.keys() == target.keys() == previous.keys() == wide.keys()
    seen = {tag: {} for tag in methods}
    repeated = drift = wide_drift = 0
    for k, entry in target.items():
        assert set(entry["out"]) == set(methods["turns"])
        assert set(wide[k]["out"]) == set(methods["ten"])
        for f in ("group", "episode"):
            assert entry[f] == basic[k][f] == previous[k][f] == wide[k][f]
        d = entry["out"]
        d.update(wide[k]["out"])
        assert d["wide"]["request"] == d["ten_plain"]["request"]
        wide_drift += d["wide"]["response"] != d["ten_plain"]["response"]
        for a, t in d.items():
            stage = "ten" if a in methods["ten"] else "turns"
            assert t["links"] == (10 if a == "wide" or stage == "ten" else 5)
            assert t["scoped"] == d["own"]["scoped"]
            if t["read"] is not None:
                assert 0 <= t["read"] <= t["recall"] <= 1
                assert a == "brief" or t["read"] == t["recall"]
            info = {
                f: t[f]
                for f in (
                    "finish",
                    "tokens",
                    "elapsed_ms",
                    "generated",
                    "empty",
                    "response",
                )
            }
            assert seen[stage].setdefault(t["request"], info) == info
        for l, m in (
            ("own", "date"),
            ("brief", "linked"),
            ("linked", "joined"),
            ("merged", "computed"),
            ("wide", "ten_plain"),
            ("ten_plain", "ten_date"),
            ("ten_merged", "ten_computed"),
        ):
            assert d[l]["origins"] == d[m]["origins"]
        hybrid = basic[k]["out"]["hybrid"]
        if d["own"]["request"] == hybrid["request"]:
            repeated += 1
            drift += d["own"]["response"] != hybrid["response"]
        else:
            assert d["own"]["scoped"]
        entry["flags"] = {a: x["refused"] for a, x in d.items()}
        d.update(basic[k]["out"])
        d.update(previous[k]["out"])
    assert sum(x["out"]["own"]["scoped"] for x in target.values()) == 1813
    for tag, names in methods.items():
        table = stages[tag]
        assert table["jobs"] == {a: 1986 for a in names}
        assert {k + ".jobs": v for k, v in table["input_hashes"].items()} == read(
            tag + "-lock", HERE
        )
        assert len(seen[tag]) == table["unique"]
        for key, value in usage(list(seen[tag].values())).items():
            if key != "median_ms":
                assert value == table["total_tokens" if key == "tokens" else key]
    ordinary = ordinary_columns(ref)
    groups = {
        a: per_dialogue(target, a, ref, ordinary)
        for names in methods.values()
        for a in names
    }
    comparisons = {}
    for a, b in (
        ("hybrid", "own"),
        ("own", "wide"),
        ("own", "date"),
        ("own", "linked"),
        ("own", "merged"),
        ("linked", "joined"),
        ("brief", "joined"),
        ("merged", "computed"),
        ("grounded", "joined"),
        ("grounded", "computed"),
        ("date", "computed"),
        ("wide", "computed"),
        ("nearby", "computed"),
        ("wide", "ten_plain"),
        ("ten_plain", "ten_date"),
        ("ten_plain", "ten_merged"),
        ("ten_merged", "ten_computed"),
        ("ten_date", "ten_computed"),
        ("date", "ten_date"),
        ("computed", "ten_computed"),
        ("computed", "ten_date"),
        ("grounded", "ten_computed"),
    ):

        def pair(subset):
            return paired(*[[x["out"][m]["score"] for x in subset] for m in (a, b)])

        all_rows = list(target.values())
        non = [x for x in all_rows if x["group"] != 5]
        episodes = {
            str(i): pair([r for r in non if r["episode"] == i])["change"]
            for i in range(10)
        }
        comparisons[b + "-vs-" + a] = dict(
            overall=pair(all_rows),
            ordinary=pair(non),
            episodes=episodes,
            adversarial=pair([x for x in all_rows if x["group"] == 5]),
        )
    return dict(
        arms=groups,
        changes=comparisons,
        repeated=repeated,
        drift=drift,
        wide_drift=wide_drift,
        construction=expanded
        | inspection
        | dict(choices=dict(Counter(t["kind"] for t in built.values()))),
        official_position=None,
    )


def check_metrics(stats, results):
    assert set(stats) <= set(results)
    for a, strategies in stats.items():
        for strategy, d in strategies.items():
            assert len(d) == 12
            for key, number in d.items():
                if key in results[a] and (
                    strategy == "selected" or key in ("em", "f1")
                ):
                    close(100 * number, results[a][key], 1e-6)


def hp_stats(dataset, arms, pairs):
    result = {}
    for a in arms:
        all_values = [r["out"][a] for r in dataset]
        amounts = {
            k: pct(v[k] for v in all_values)
            for k in ("coverage", "em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")
        }
        for v in all_values:
            assert (
                v["tokens"] > 0 and v["count"] > 0 and v["finish"] in ("stop", "length")
            )
            assert v["joint_em"] == v["sp_em"] * v["em"]
            assert v["sp_em"] <= v["coverage"]
        result[a] = amounts | dict(
            n=len(dataset),
            articles=sum(x["coverage"] for x in all_values),
            correct=int(sum(x["em"] for x in all_values)),
            grounded=int(sum(x["joint_em"] for x in all_values)),
            missed_given_articles=sum(
                bool(x["coverage"] and not x["em"]) for x in all_values
            ),
            correct_without_articles=sum(
                bool(not x["coverage"] and x["em"]) for x in all_values
            ),
            length=sum(x["finish"] == "length" for x in all_values),
            tokens=sum(x["tokens"] for x in all_values),
        )
    moves = {}
    for a, b in pairs:
        movements = {}
        for metric in ("coverage", "em", "f1", "joint_em", "joint_f1"):
            movements[metric] = paired(
                [r["out"][a][metric] for r in dataset],
                [r["out"][b][metric] for r in dataset],
            )
        recovered = [
            r["out"]
            for r in dataset
            if not r["out"][a]["coverage"] and r["out"][b]["coverage"]
        ]
        movements["recovered_correct"] = sum(int(t[b]["em"]) for t in recovered)
        movements["recovered_prior_correct"] = sum(int(t[a]["em"]) for t in recovered)
        movements["recovered_new_correct"] = sum(
            int(t[b]["em"] and not t[a]["em"]) for t in recovered
        )
        moves[b + "-vs-" + a] = movements
    return dict(metrics=result, changes=moves)


def first_splits(ref):
    first = read("tree-metrics")
    other = read("control-metrics")
    assert first["added"] == 1656 and other["added"] == 1078
    out = {"official_position": None}
    for split, n, past in (("dev", 7405, "pairs"), ("unseen", 1200, "reading")):
        data = rows("trees-" + split, n)
        control = rows("controls-" + split, n)
        baseline = rows(past, n, L)
        # The old 1200-question reading experiment cited BEFORE answering.
        # Join the later, frozen post-answer pointers to keep the rule constant.
        pointers = rows("held-pointers" if split == "unseen" else "dev-pointers", n, L)
        for key, x in baseline.items():
            trial = x["out"]["connected"]
            fixed = pointers[key]
            assert fixed["question"] == x["question"]
            assert all(fixed[k] == trial[k] for k in ("request", "response"))
            if split == "dev":
                assert trial["support"] == fixed["out"]["after"]["support"]
            x["out"] = {"connected": trial | fixed["out"]["after"]}
        keyed(data, control)
        keyed(data, baseline)
        arms = ["connected", "words", "anchors", "overlap", "edges", "full"]
        pairs = [
            ("connected", "full"),
            ("words", "edges"),
            ("words", "full"),
            ("anchors", "full"),
            ("overlap", "full"),
            ("edges", "full"),
        ]
        sample = list(data.values())
        out[split] = hp_stats(sample, arms, pairs)
        for name, group in partition_by_group(sample, ["bridge", "comparison"]).items():
            out[split][name] = hp_stats(
                group,
                ("overlap", "full", "connected"),
                [("overlap", "full"), ("connected", "full")],
            )
        for run in [first, other]:
            m = run["results"][split]
            assert all(
                m[k] == read(past, L)[k] for k in ["upstream", "scorer", "shard"]
            )
            check_metrics(m["metrics"], out[split]["metrics"])
        for k, row in control.items():
            assert row["perturbed"]["full"] == data[k]["out"]["full"]["coverage"]
        out[split]["misplaced"] = [
            sum(x["perturbed"]["misplaced" + str(i)] for x in control.values())
            for i in range(3)
        ]
        if split == "dev":
            novelty = rows("novelty", n, L)
            assert all(data[k]["question"] == r["question"] for k, r in novelty.items())
            rare = [data[k] for k, r in novelty.items() if r["all_new"]]
            assert len(rare) == 1118
            out[split]["all_new"] = hp_stats(
                rare,
                ("connected", "overlap", "full"),
                [("connected", "full"), ("overlap", "full")],
            )
            for a, d in out[split]["metrics"].items():
                d["paper"] = place(
                    100 * d["articles"] / n,
                    [v[0] for v in ref["retrieval_dev"].values()],
                )
    return out


def hp(ref):
    out = first_splits(ref)
    metrics = read("second-metrics")
    assert (
        metrics["shard"]
        == json.loads((HERE / "second-lock.json").read_text())["second.parquet"]
    )
    assert metrics["scorer"] == read("pairs", L)["scorer"]
    data = rows("second", 1200)
    entire = rows("second-coverage", SECOND_N)
    assert {k for k, x in entire.items() if x["chosen"]} == data.keys()
    assert len({v["question"] for v in entire.values()}) == SECOND_N
    assert sorted(
        entire,
        key=lambda k: digest("transfer-second-20261223:" + entire[k]["question"]),
    )[:1200] == sorted(
        data, key=lambda k: digest("transfer-second-20261223:" + data[k]["question"])
    )
    for k, r in data.items():
        assert (
            r["question"] == entire[k]["question"] and r["group"] == entire[k]["group"]
        )
        assert all(
            r["out"][a]["coverage"] == entire[k]["hits"][a] for a in ["full", "overlap"]
        )
        assert r["out"]["guided"]["coverage"] == r["out"]["full"]["coverage"]
    out["second"] = hp_stats(
        list(data.values()),
        ("overlap", "full", "guided"),
        [("overlap", "full"), ("full", "guided")],
    )
    check_metrics(metrics["metrics"], out["second"]["metrics"])
    hits = {a: [v["hits"][a] for v in entire.values()] for a in ("full", "overlap")}
    out["second"]["articles_all"] = dict(
        n=SECOND_N,
        full=sum(hits["full"]),
        overlap=sum(hits["overlap"]),
        delta=paired(hits["overlap"], hits["full"]),
    )
    return out


def table_projections(ref, name, val):
    """Use one column, never a metric average across papers."""
    return {
        key: place(val, [v[ref[columns].index(name)] for v in ref[key].values()])
        for key, columns in [("authors", "author_columns"), ("sea", "sea_columns")]
    }


def comparison(records, baseline, arms):
    start = [r["out"][baseline]["hit"] for r in records]
    return {
        arm: dict(
            n=len(records),
            score=pct(r["out"][arm]["hit"] for r in records),
            delta=paired(start, [r["out"][arm]["hit"] for r in records]),
        )
        for arm in arms
    }


def group_facts():
    q = rows("questions", 800, L)
    prev = rows("recheck", 800, L)
    now = rows("facts", 800)
    assert q.keys() == prev.keys() == now.keys()
    arms = {}
    for a in ("loose", "closed"):
        groups = {}
        for group in sorted({x["group"] for x in q.values()}):
            ids = [k for k, v in q.items() if v["group"] == group]
            assert len(ids) == 100
            observed = [now[k]["out"][a] for k in ids]
            earlier = [prev[k]["out"][a] for k in ids]
            audit = Counter()
            complete = 0
            errors = Counter()
            missed = 0
            for k, t, b in zip(ids, observed, earlier, strict=True):
                assert t["request"] == b["request"] and (t["request"] is None) == (
                    t["tokens"] == 0
                )
                prior = q[k]
                route = prior["out"]["terminal" if t["request"] is None else "priority"]
                assert route["request"] == t["request"] and t["strict"] <= t["hit"]
                audit[prior["audit"]] += 1
                complete += int(route["coverage"])
                if not t["hit"]:
                    errors[prior["audit"]] += 1
                    missed += int(route["coverage"])
            groups[group] = dict(
                n=len(ids),
                correct=sum(r["hit"] for r in observed),
                strict=sum(r["strict"] for r in observed),
                direct=sum(r["request"] is None for r in observed),
                tokens=sum(r["tokens"] for r in observed),
                covered=complete,
                wrong_when_covered=missed,
                audit=dict(audit),
                wrong=dict(errors),
                changed=sum(
                    t["response"] != b["response"]
                    for t, b in zip(observed, earlier, strict=True)
                ),
                delta=paired([t["hit"] for t in earlier], [t["hit"] for t in observed]),
            )
        assert len(groups) == 8
        arms[a] = dict(
            groups=groups,
            totals={
                k: sum(v[k] for v in groups.values())
                for k in [
                    "correct",
                    "strict",
                    "direct",
                    "tokens",
                    "covered",
                    "wrong_when_covered",
                    "changed",
                ]
            },
        )
    return arms


def tasks_mab(ref):
    old = rows("mab-grade", 3271, B)
    classes = rows("classes", 500)
    events = rows("events", 1500)
    titles = rows("movies", 200)
    alternatives = rows("movie-links", 200)
    assert alternatives.keys() == titles.keys()
    docs = rows("documents", 200)
    cases = rows("mystery", 71)
    facts = group_facts()
    expected = {"Conflict_Resolution." + k for k in rows("facts", 800)}
    for group in [classes, events, titles, docs, cases]:
        assert not expected & group.keys()
        expected.update(group)
    assert expected == old.keys()
    assert set(old) == {
        k for k, v in old.items() if not v["error"] and v["score"] is not None
    }
    summary = {}
    for k, r in classes.items():
        assert r["baseline"] == old[k]["score"] and r["group"] == old[k]["group"]
        r["out"] = {
            a: {"hit": v}
            for a, v in dict(baseline=r["baseline"], **r["scores"]).items()
        }
    for k, r in titles.items():
        assert r["question"] == alternatives[k]["question"]
        assert not r["out"].keys() & alternatives[k]["out"].keys()
        r["out"].update(alternatives[k]["out"])
        # The second adapter checks twenty distinct offers before grading.
        r["sizes"].update({a: 20 for a in alternatives[k]["out"]})
        assert (
            r["out"]["local"]["hit"] == old[k]["score"]
            and r["out"]["local"]["response"] == old[k]["response"]
        )
    for k, r in events.items():
        assert (
            r["out"]["local"]["hit"] == old[k]["score"]
            and r["out"]["local"]["response"] == old[k]["response"]
        )
    for k, r in cases.items():
        assert r["out"]["verbatim"]["request"] == old[k]["request"]
        assert r["out"]["letter"]["view"] == r["out"]["verbatim"]["view"]
        for a in ("letter", "balanced"):
            assert r["out"][a]["valid"] or r["out"][a]["hit"] == 0
    for k, r in docs.items():
        assert (
            r["out"]["fragment"]["request"] == old[k]["request"]
            and r["group"] == old[k]["group"]
        )
    for label, table, baseline, arms in [
        ("classes", classes, "baseline", ["nearest", "centroid", "linear", "combined"]),
        (
            "movies",
            titles,
            "local",
            [
                "popular",
                "neighbors",
                "semantic",
                "network",
                "combined",
                "clean",
                "conversation",
                "reply",
                "merged",
            ],
        ),
        ("mystery", cases, "verbatim", ["letter", "balanced"]),
        ("documents", docs, "fragment", ["record", "both", "link"]),
        ("events", events, "local", ["global", "meaning", "fusion", "order"]),
    ]:
        data = list(table.values())
        groups = {"all": data}
        if label in ("classes", "documents", "events"):
            for group in sorted({t["group"] for t in data}):
                groups[group] = [r for r in data if r["group"] == group]
        result = {}
        for group, values in groups.items():
            measures = comparison(values, baseline, [baseline, *arms])
            for name, row in measures.items():
                if label == "movies" and name != "local":
                    row["no_candidate"] = sum(t["sizes"][name] == 0 for t in values)
                    row["twenty"] = sum(t["sizes"][name] == 20 for t in values)
                if label in ("mystery", "documents"):
                    row.update(usage([t["out"][name] for t in values]))
                if label == "mystery" and name != "verbatim":
                    row["valid"] = sum(t["out"][name]["valid"] for t in values)
            if label == "events":
                for j in sorted({t["key"].split(".")[1] for t in values}, key=int):
                    book = [t for t in values if t["key"].split(".")[1] == j]
                    for name, row in measures.items():
                        row.setdefault("books", []).append(
                            sum(t["out"][name]["hit"] for t in book)
                        )
            result[group] = measures
        summary[label] = result
    primary = {}

    def enter(name, values):
        # Each method is fixed for an entire group, no per-question selection.
        primary[name] = {
            a: dict(score=x["score"], tables=table_projections(ref, name, x["score"]))
            for a, x in values.items()
        }

    enter("classes", summary["classes"]["all"])
    enter("movie", summary["movies"]["all"])
    enter("detective", summary["mystery"]["all"])
    enter("doc_single", summary["documents"]["ruler_qa1_197K"])
    enter("doc_multi", summary["documents"]["ruler_qa2_421K"])
    enter("event", summary["events"]["eventqa_full"])
    for name, record in primary["event"].items():
        counts = summary["events"]["eventqa_full"][name]["books"]
        assert len(counts) == 5 and sum(counts) == round(5 * record["score"])
        record["leave_out"] = leave_out(
            [[1] * int(n) + [0] * (100 - int(n)) for n in counts]
        )
    for label, group in [
        ("fc_single", "factconsolidation_sh_262k"),
        ("fc_multi", "factconsolidation_mh_262k"),
    ]:
        enter(
            label,
            {a: dict(score=x["groups"][group]["correct"]) for a, x in facts.items()},
        )
    assert (
        sum(x["all"][next(iter(x["all"]))]["n"] for x in summary.values()) + 800 == 3271
    )
    full = [
        x
        for x in old.values()
        if not x["group"].startswith(("factconsolidation", "eventqa"))
        or x["group"].endswith(("262k", "full"))
    ]
    assert len(full) == 1671
    assert len(primary) == 8 and len(ref["authors"]) == 22 and len(ref["sea"]) == 18
    for field, group in primary.items():
        if field == "movie":
            continue
        n = {"event": 500, "classes": 500, "detective": 71}.get(field, 100)
        for record in group.values():
            hits = round(n * record["score"] / 100)
            close(record["score"], 100 * hits / n, 1e-6)
            record["margin"] = lead_below(
                hits, n, record["tables"]["sea"]["best"] / 100
            )
    return dict(
        graded=len(full),
        total=len(full) + 400,
        raw_graded=len(old),
        raw_total=len(old) + 400,
        overall=None,
        columns=primary,
        official_position=None,
        details=summary,
        facts=facts,
        summary=None,
        lme=None,
    )


def event_controls():
    actions = rows("direction", 500)
    previous = rows("events", 1500)
    for k, r in actions.items():
        ref = previous[k]
        assert ref["group"] == "eventqa_full" and ref["question"] == r["question"]
        for a, b in [("straight", "fusion"), ("order", "order")]:
            assert all(
                r["out"][a][field] == ref["out"][b][field]
                for field in ["hit", "response"]
            )
    branches = comparison(
        list(actions.values()),
        "straight",
        ["straight", "reordered", "backwards", "order", "reverse_order", "other_book"],
    )
    for a in branches:
        branches[a]["different"] = sum(
            r["out"][a]["response"] != r["out"]["straight"]["response"]
            for r in actions.values()
        )
    coll = rows("sequence", 500)
    assert Counter(x["book"] for x in coll.values()) == {i: 100 for i in range(5)}
    assert len(set(x["sample"] for x in coll.values())) == 500
    return dict(
        main=branches,
        synthetic={
            a: sum(x["chosen"][a] for x in coll.values()) for a in ("fusion", "order")
        },
    )


def cost_info():
    data = read("inventory")
    assert data["source"] == read("inputs", B)
    assert data["source"]["model.gguf"] == data["model"]["weights"]
    assert data["model"]["name"] == "Qwen2.5-1.5B-Instruct"
    assert data["model"]["quantization"] == "Q4_K_M"
    history = data["historical_database"]
    original = read("historical", B)
    promoted = history["challenge"]
    assert promoted["model"] == history["notes"]["model"] == "deepseek-v4.1-flash-1214"
    assert promoted["calls"] == original["model_calls"]
    for k in ("mean", "sem", "correct"):
        assert promoted[k] == original[k]
    for row in history.values():
        assert (
            row["correct"] == history["notes"]["correct"] + row["gained"] - row["lost"]
        )
        assert 0 <= row["errors"] <= row["calls"]
    assert data["seed"] == 42 and data["model"]["temperature"] == 0
    assert (
        data["extras"]["paper-m.json"]
        == "fb5413e3b077c62927daab794836991a2fcfa61ceacab57dc679fb02daaff2d9"
    )
    batch = data["batches"]
    for name, t in batch.items():
        assert 0 < t["unique"] <= sum(t["jobs"].values())
        assert t["maximum"] <= t["capacity"] and t["total_tokens"] >= t["generated"]
        assert t["jobs"].keys() == t["input_hashes"].keys()
    scheduled = {
        "extract": ("extraction", 1200),
        "named": ("named", 1986),
        "binding": ("binding", 1986),
        "dialogues": ("dialogues", 1986),
        "observations": ("observations", 1986),
        "mystery": ("mystery", 71),
        "retrieval": ("documents", 200),
        "recheck": ("facts", 800),
        "second": ("second", 1200),
    }
    simple = {
        "small-qa": 500,
        "medium-qa": 500,
        "conversational": 300,
        "narrative": 100,
    }
    assert set(batch) == set(scheduled) | {"answer-" + k for k in simple} | {
        "polarity",
        "listwise",
        "minimal",
        "form",
        "repeat",
        "turn-index",
        "turns",
        "ten",
        "rank-small",
        "rank-medium",
        "nonlinear",
        "controls",
        "chronological",
        "projected",
        "crossing",
        "rotate",
    }
    for k, (f, n) in scheduled.items():
        raw = rows(f, n)
        distinct = {}
        for r in raw.values():
            for name, x in r["out"].items():
                if k == "extract" and name in ("retry", "check"):
                    continue
                if name == "reviewed":
                    x = x["review"]
                    if not x:
                        continue
                if x["request"] is not None:
                    a = distinct.setdefault(x["request"], x)
                    assert all(a[y] == x[y] for y in ["tokens", "response"])
        assert batch[k]["unique"] == len(distinct)
        assert batch[k]["total_tokens"] == sum(t["tokens"] for t in distinct.values())
    for group, lock in [
        ("nonlinear", "paths"),
        ("controls", "controls"),
        ("second", "second"),
    ]:
        files = json.loads((HERE / (lock + "-lock.json")).read_text())
        assert files[group + ".jobs"] == batch[group]["input_hashes"][group]
    assert batch["nonlinear"]["predictions"] == read("tree-metrics")["predictions"]
    assert batch["controls"]["predictions"] == read("control-metrics")["predictions"]
    assert (
        batch["extract"]["input_hashes"]["extract"]
        == read("reading-lock", HERE)["extract.jobs"]
    )
    assert batch["form"]["input_hashes"]["form"] == read("form-lock", HERE)["form.jobs"]
    assert (
        batch["repeat"]["input_hashes"]["repeat"]
        == read("repeat-lock", HERE)["repeat.jobs"]
    )
    for name, h in json.loads((HERE / "followup-lock.json").read_bytes()).items():
        if name.endswith(".jobs"):
            group = name.removesuffix(".jobs")
            assert batch[group]["input_hashes"][group] == h
    for name, n in simple.items():
        tag = "answer-" + name
        r = unscored(name, n)
        assert batch[tag]["unique"] == n
        for key in ["generated", "length", "empty"]:
            assert batch[tag][key] == r[key]
        assert r["tokens"] == batch[tag]["total_tokens"]
    extra = rows("chronological", 231)
    assert len(extra) == batch["chronological"]["unique"]
    assert (
        usage(list(extra.values()))["tokens"] == batch["chronological"]["total_tokens"]
    )
    crossover = rows("crossing", 100)
    detective = rows("rotate", 71)
    for group, entries in [
        (
            "rotate",
            [
                x
                for d in detective.values()
                for v in d["out"].values()
                for x in v["trial"][1:]
            ],
        ),
        (
            "crossing",
            [
                x
                for d in crossover.values()
                for n, x in d["out"].items()
                if n not in ("record", "both", "link")
            ],
        ),
        ("projected", list(rows("projected", 1000).values())),
    ]:
        indexed = {}
        for x in entries:
            assert indexed.setdefault(x["request"], x) == x
        assert batch[group]["unique"] == len(indexed)
        assert sum(batch[group]["jobs"].values()) == len(entries)
        u = usage(list(indexed.values()))
        assert batch[group]["total_tokens"] == u["tokens"]
        for field in ("empty", "length", "generated"):
            assert batch[group][field] == u[field]
    return {
        k: sum(t[k] for t in batch.values())
        for k in ("unique", "total_tokens", "generated", "length", "empty")
    } | dict(reader=data["model"]["name"], quantization=data["model"]["quantization"])


def chronology():
    extra = rows("chronological", 231)
    assert all(r["grade"] is None for r in extra.values())
    stats = {}
    for tag, n in [("small-qa", 117), ("medium-qa", 114)]:
        first = rows("answer-" + tag, 500)
        selected = [x for x in extra.values() if x["group"] == tag]
        assert len(selected) == n
        for r in selected:
            prev = first[r["key"].split(".")[1]]
            assert prev["request"] != r["request"] and prev["response"] == r["previous"]
        stats[tag] = dict(
            n=n,
            changed=sum(r["response"] != r["previous"] for r in selected),
            grade=None,
        )
    return stats


def extra(tag):
    notes = rows("dual-" + tag, 500)
    base = rows(tag, 500, key="index")
    delivered = rows("delivered-" + tag, 419)
    adaptive = rows("adaptive-" + tag, 419)
    assert delivered.keys() == adaptive.keys()
    answers = rows("answer-" + tag + "-qa", 500)
    assert set(delivered) == {str(k) for k, t in base.items() if not t["skip"]}
    assert {int(k) for k in notes} == set(base)
    retained = []
    for i, x in base.items():
        r = notes[str(i)]
        assert r["skip"] == (x["skip"] == "abs") and r["category"] == x["category"]
        assert r["ranks"]["original"] == x["arms"]["mixed"]["top"]
        assert set(r["targets"]) >= set(x["evidence"])
        assert all(0 <= j < x["n"] for j in r["targets"]) and r["targets"]
        for top in r["ranks"].values():
            assert len(top) == len(set(top)) <= 10 and all(0 <= j < x["n"] for j in top)
        if not r["skip"]:
            retained.append(r)
        if x["skip"]:
            assert not r["delivery"]
            continue
        item = delivered[str(i)]
        assert (
            item["category"] == x["category"]
            and item["request"] == answers[str(i)]["request"]
        )
        assert not item["views"].keys() & r["delivery"].keys()
        item["views"].update(r["delivery"])
        alternative = adaptive[str(i)]["views"]
        allowance = item["views"]["actual"]["chars"]
        assert (
            alternative["adaptive"]["chars"] <= allowance
            and alternative["larger"]["chars"] <= allowance * 3 // 2
        )
        item["views"].update(alternative)
        for fields in item["views"].values():
            assert (
                fields["intact"] <= fields["some"] <= x["arms"]["mixed"]["5"][1]
                and fields["chars"] >= 0
            )
    assert len(retained) == 470
    distribution = Counter(r["category"] for r in retained)
    assert sorted(distribution.values()) == [30, 56, 64, 72, 121, 127]

    def hits(data, arm, k):
        return [set(r["targets"]) <= set(r["ranks"][arm][:k]) for r in data]

    strategies = {}
    for a in ["original", "together", "equal", "routed"]:
        found = hits(retained, a, 5)
        by_type = {
            g: sum(hits([v for v in retained if v["category"] == g], a, 5))
            for g in sorted(distribution)
        }
        strategies[a] = dict(
            n=470,
            all5=sum(found),
            all10=sum(hits(retained, a, 10)),
            mean5=pct(found),
            lower500=sum(found) / 5,
            delta=paired(hits(retained, "original", 5), found),
            counts=by_type,
        )
    checks = {}
    for m in ["actual", "user_only", "four", "full", "adaptive", "larger"]:
        views = [r["views"][m] for r in delivered.values()]
        checks[m] = dict(
            n=len(views),
            covers=sum(x["some"] for x in views),
            whole=sum(x["intact"] for x in views),
            mean_chars=round(mean(x["chars"] for x in views), 1),
            max_chars=max(x["chars"] for x in views),
            complete_pair=paired(
                [r["views"]["actual"]["intact"] for r in delivered.values()],
                [x["intact"] for x in views],
            ),
        )
    return dict(
        coverage=checks,
        roles=strategies,
        by_type=dict(distribution),
        routed=sum(x["assistant"] for x in retained),
    )


def handover():
    cases = rows("handover", 900)
    prev = rows("published", 4, L, "task")
    phases = ["old", "upgrade", "rollback", "restored"]
    expected = []
    for label in phases:
        v = prev[label]
        assert v["sync"]["keys"] == v["sync"]["consistent"]
        expected.append({(r["root"], r["direction"]): r for r in v["modes"]["strict"]})
    for k, item in cases.items():
        phase = item["phase"]
        key = item["root"], item["direction"]
        assert 1 <= phase <= 3 and k == f"{phase}.{key[0]}.{key[1]}"
        assert item["actual"] == expected[phase][key]["expected"]
        assert item["previous"] == expected[phase - 1][key]["result"]
        assert item["calls"] == expected[phase][key]["calls"]
        assert item["changed"] == (item["actual"] != item["previous"])
        assert 0 < item["dropped"] < 64 and item["visited"] >= item["leaves"]
        w = item["called"]
        assert w["fresh"] and w["checked"] and not w["copy"]
        assert (
            w["lossy"] <= w["visited"] and w["quoted"] <= w["branches"] <= w["visited"]
        )

    def summary(data):
        result = {}
        for name in (
            "fresh",
            "copy",
            "quoted",
            "root",
            "branches",
            "visited",
            "lossy",
            "checked",
        ):
            retry = [x for x in data if x["called"][name]]
            bad = sum(x["changed"] and not x["called"][name] for x in data)
            result[name] = dict(
                n=len(data),
                exact=len(data) - bad,
                retried=len(retry),
                calls=sum(x["calls"] for x in retry),
                scans=sum(x["scanned"] for x in retry),
            )
        return result

    result = summary(list(cases.values()))
    assert {x["dropped"] for x in cases.values()} == {15}
    return dict(
        total=result,
        dropped=15,
        phases={
            label: summary([x for x in cases.values() if x["phase"] == i])
            for i, label in enumerate(phases[1:], 1)
        },
    )


def releases(metrics):
    observed = read("releases")
    delta = observed["changes"]
    assert delta["same_ids"] == 500 and all(
        delta[k] == 0
        for k in [
            "question_id",
            "question",
            "answer",
            "question_type",
            "answer_session_ids",
            "question_date",
        ]
    )
    for t, d in metrics.items():
        assert d["abs"] == 30 and d["count"] == 419 and d["no_target"] == 51
        for a in ("mixed", "flat"):
            for k in ("5", "10"):
                r = d["arms"][a][k]
                old = observed["printed"][t][a]
                close((r["count"] + 51) / 470, old["recall_all@" + k], 0.00005001)
                close((r["ndcg"] / 100) * 419 / 470, old["ndcg_any@" + k], 0.00005001)
    before = rows("original", 500, key="index")
    clean = rows("medium", 500, key="index")
    assert all(
        before[k]["skip"] == r["skip"] and before[k]["category"] == r["category"]
        for k, r in clean.items()
    )
    return observed | dict(
        paired={
            k: paired(
                *[
                    [
                        r[j]["arms"]["mixed"][k][1]
                        for j in sorted(before)
                        if not before[j]["skip"]
                    ]
                    for r in [before, clean]
                ]
            )
            for k in ["5", "10"]
        }
    )


def allocations():
    newer = rows("projected", 1000)
    results = {}
    for tag in ("small", "medium"):
        old = rows("answer-" + tag + "-qa", 500)
        data = [newer[tag + "." + str(i)] for i in range(500)]
        evidence = rows("adaptive-" + tag, 419)
        for i, r in enumerate(data):
            assert r["grade"] is None and r["previous"] == old[str(i)]["response"]
            assert sum(r["actual"]["chars"].values()) >= sum(
                r["adaptive"]["chars"].values()
            )
            expected = evidence.get(str(i))
            if expected:
                v = expected["views"]["adaptive"]
                assert r["adaptive"]["user"] == {k: v[k] for k in ("intact", "some")}
            else:
                assert r["adaptive"]["user"] is None
        d = usage(data) | dict(
            changed=sum(v["previous"] != v["response"] for v in data), qa=None
        )
        for role in ("user", "assistant"):
            samples = [r for r in data if r["actual"][role] is not None]
            assert all(
                (v["actual"][role] is None) == (v["adaptive"][role] is None)
                for v in data
            )
            d[role] = {"n": len(samples)}
            for a in ("actual", "adaptive"):
                d[role][a] = dict(
                    some=sum(t[a][role]["some"] for t in samples),
                    intact=sum(t[a][role]["intact"] for t in samples),
                    chars=sum(t[a]["chars"][role] for t in data),
                )
            d[role]["pair"] = paired(
                *[
                    [r[a][role]["intact"] for r in samples]
                    for a in ("actual", "adaptive")
                ]
            )
        results[tag] = d
    return results


def retention():
    assert set(read("retention-lock", HERE)) == {"retention.private"}
    rec = rows("retention", 1000)
    original = rows("projected", 1000)
    assert rec.keys() == original.keys()
    result = {}
    for tag in ("small", "medium"):
        prior = rows("dual-" + tag, 500)
        group = []
        missing = Counter()
        missing_total = 0
        targets = 0
        for k, q in prior.items():
            key = tag + "." + k
            baseline = original[key]
            r = rec[key]
            assert (
                r["skip"] == q["skip"]
                and r["question"] == q["question"]
                and r["ask"] == q["assistant"]
            )
            assert set(r["out"]) == {"two", "both", "cap"}
            assert r["budget"] == sum(baseline["actual"]["chars"].values())
            for mode in ("actual", "adaptive"):
                r["out"][mode] = baseline[mode]
            for v in r["out"].values():
                assert sum(v["chars"].values()) <= r["budget"]
                for role in ("user", "assistant"):
                    assert (baseline["actual"][role] is None) == (v[role] is None)
                    if v[role] is not None:
                        assert v[role]["intact"] <= v[role]["some"]
                available = [v[c] for c in ("user", "assistant") if v[c] is not None]
                assert bool(available) == (not r["skip"])
                v["joint"] = (
                    {f: all(x[f] for x in available) for f in ("some", "intact")}
                    if available
                    else None
                )
            if not r["skip"]:
                assert 0 <= r["missing"] < len(q["targets"])
                if r["missing"]:
                    missing[q["category"]] += 1
                missing_total += r["missing"]
                targets += len(q["targets"])
                for v in r["out"].values():
                    v["complete_labels"] = v["joint"] if r["missing"] == 0 else None
                group.append(r["out"])
            else:
                assert r["missing"] is None
        assert len(group) == 470
        assert missing_total == 45 and targets == 890
        assert missing == {
            "temporal-reasoning": 20,
            "multi-session": 10,
            "knowledge-update": 2,
        }
        modes = {}
        for mode in ("actual", "adaptive", "two", "both", "cap"):
            study = {}
            for role, n in [
                ("user", 419),
                ("assistant", 54),
                ("joint", 470),
                ("complete_labels", 438),
            ]:
                selected = [row for row in group if row[mode][role] is not None]
                assert len(selected) == n
                counts = {
                    f: sum(x[mode][role][f] for x in selected)
                    for f in ("some", "intact")
                }
                counts["vs_original"] = paired(
                    [x["actual"][role]["some"] for x in selected],
                    [x[mode][role]["some"] for x in selected],
                )
                counts["vs_adaptive"] = paired(
                    [x["adaptive"][role]["intact"] for x in selected],
                    [x[mode][role]["intact"] for x in selected],
                )
                study[role] = dict(n=n, **counts)
            study["chars"] = sum(sum(v[mode]["chars"].values()) for v in group)
            modes[mode] = study
        modes["missing"] = dict(
            questions=sum(missing.values()),
            unmarked=missing_total,
            targets=targets,
            groups=dict(missing),
        )
        result[tag] = modes
    return result


def rotated(ref):
    before = rows("mystery", 71)
    after = rows("rotate", 71)
    assert before.keys() == after.keys()
    result = {}
    for arm in ("letter", "balanced"):
        items = [after[k]["out"][arm] for k in before]
        for k, r in zip(before, items, strict=True):
            assert len(r["trial"]) == 4
            orig = before[k]["out"][arm]
            assert all(
                orig[z] == r["trial"][0][z] for z in ("request", "response", "tokens")
            )
            assert not r["fixed"] or not r["steady"]
            assert all(t["valid"] or not t["hit"] for t in [*r["trial"], r["majority"]])
            if r["steady"]:
                assert all(t["hit"] == r["majority"]["hit"] for t in r["trial"])
            if orig["valid"]:
                assert r["trial"][0]["valid"] and orig["hit"] == r["trial"][0]["hit"]
        hits = [[r["trial"][i]["hit"] for r in items] for i in range(4)]
        votes = [r["majority"]["hit"] for r in items]
        costs = usage([v for t in items for v in t["trial"]])
        result[arm] = dict(
            n=len(items),
            valid=[sum(t["trial"][i]["valid"] for t in items) for i in range(4)],
            hits=[sum(xs) for xs in hits],
            score=pct(hits[0]),
            vote=pct(votes),
            voted=sum(votes),
            abstain=sum(not t["majority"]["valid"] for t in items),
            steady=sum(t["steady"] for t in items),
            steady_wrong=sum(t["steady"] and not t["majority"]["hit"] for t in items),
            fixed=sum(t["fixed"] for t in items),
            change=paired(hits[0], votes),
            **costs,
            tables=table_projections(ref, "detective", pct(hits[0])),
            vote_tables=table_projections(ref, "detective", pct(votes)),
        )
    return result


def cross(ref):
    shared = read("shared-questions")
    assert len(shared) == 2 and sum(x["dev"] for x in shared.values()) == 100
    assert all(
        not x["learn"] and not x["first_other"] and not x["second"]
        for x in shared.values()
    )
    baseline = rows("documents", 200)
    items = rows("crossing", 100)
    assert set(items) == {
        k for k, t in baseline.items() if t["group"] == "ruler_qa2_421K"
    }
    for k, r in items.items():
        out = r["out"]
        for a in ("record", "both", "link"):
            old = baseline[k]["out"][a]
            assert all(old[f] == out[a][f] for f in ("request", "response", "hit"))
        assert out["neighbors_103"]["view"] == out["guided"]["view"]
        assert out["neighbors_103"]["coverage"] <= out["reserve"]["coverage"]
        assert all(
            out[a]["coverage"] <= r[a.split("_")[0]] <= r["available"]
            for a in ("ten_66", "ten_103", "neighbors_66", "neighbors_103")
        )
    arms = {}
    for a in (
        "record",
        "both",
        "link",
        "ten_66",
        "ten_103",
        "neighbors_66",
        "neighbors_103",
        "reserve",
        "guided",
    ):
        values = [r["out"][a] for r in items.values()]
        score = pct(x["hit"] for x in values)
        arms[a] = dict(
            hit=score,
            em=pct(x["em"] for x in values),
            articles=sum(x["coverage"] for x in values),
            tables=table_projections(ref, "doc_multi", score),
            **usage(values),
        )
    movement = {}
    for a, b in [
        ("link", "neighbors_103"),
        ("ten_66", "ten_103"),
        ("neighbors_66", "neighbors_103"),
        ("ten_103", "neighbors_103"),
        ("neighbors_103", "guided"),
        ("neighbors_103", "reserve"),
    ]:
        movement[b + "-vs-" + a] = {
            m: paired(*[[x["out"][name][m] for x in items.values()] for name in (a, b)])
            for m in ("hit", "em", "coverage")
        }
    previous = {
        v["request"]: v["response"]
        for row in baseline.values()
        for v in row["out"].values()
    }
    common = {
        v["request"]: v["response"]
        for row in items.values()
        for a, v in row["out"].items()
        if a not in ["record", "both", "link"] and v["request"] in previous
    }
    return dict(
        arms=arms,
        shared=shared,
        changes=movement,
        repeated=len(common),
        changed=sum(previous[h] != y for h, y in common.items()),
        **{
            k: sum(r[k] for r in items.values())
            for k in ["available", "ten", "neighbors", "same_answer"]
        },
    )


def citation_audit():
    measured = read("citation-metrics")
    calibration = read("calibration")
    assert measured["scorer"] == read("pairs", L)["scorer"]
    assert calibration["train"] + calibration["hold"] == 16000
    assert (
        calibration["order"]
        == read("pairing-inputs", HERE.parent / "live-paths")["train-order"]
    )
    grid = calibration["sweep"]
    assert sorted(map(int, grid)) == list(range(10, 91, 5))
    assert (
        calibration["threshold"] == max((v, int(k)) for k, v in grid.items())[1] / 100
    )
    summary = {}
    locks = read("citation-lock", HERE)
    for split, n in [("dev", 7405), ("unseen", 1200), ("second", 1200)]:
        audit = rows("cited-" + split, n)
        prior = rows(split if split == "second" else "trees-" + split, n)
        m = measured["tasks"][split]
        assert m["choices"] == locks["cite-" + split + ".private"]
        assert audit.keys() == prior.keys()
        errors = []
        for k, r in audit.items():
            earlier = prior[k]["out"]["full"]
            original = r["out"]["fixed"]
            assert (
                prior[k]["question"] == r["question"]
                and earlier["response"] == r["response"]
            )
            assert all(original[v] == earlier[v] for v in original)
            assert r["gold_count"] >= 2 and r["full"] <= earlier["coverage"]
            assert not r["longer"] or not r["shorter"]
            assert not (r["longer"] or r["shorter"]) or not earlier["em"]
            if earlier["coverage"] and not earlier["em"]:
                errors.append(r)
            for record in r["out"].values():
                assert (
                    record["count"] >= 1
                    and record["joint_em"] == earlier["em"] * record["sp_em"]
                )
                if record["sp_em"]:
                    assert earlier["coverage"] and record["count"] == r["gold_count"]
        arms = {}
        for a in ("fixed", "one", "half", "adaptive", "boost"):
            runs = [x["out"][a] for x in audit.values()]
            fields = ("sp_f1", "sp_em", "joint_f1", "joint_em")
            numbers = {k: pct(v[k] for v in runs) for k in fields}
            test = m["results"][a]
            assert len(test) == 12
            for k, score in numbers.items():
                close(100 * test[k], score, 1e-6)
            for k in ("em", "f1"):
                close(mean(old["out"]["full"][k] for old in prior.values()), test[k])
            arms[a] = numbers | dict(
                citations=round(mean(v["count"] for v in runs), 4),
                changes={
                    k: paired(
                        [r["out"]["fixed"][k] for r in audit.values()],
                        [r[k] for r in runs],
                    )
                    for k in ("sp_em", "joint_f1", "joint_em")
                },
            )
        summary[split] = dict(
            n=n,
            arms=arms,
            more_than_two=sum(x["gold_count"] > 2 for x in audit.values()),
            all_sentences=sum(x["full"] for x in audit.values()),
            wrong_with_articles=len(errors),
            wrong_with_all_sentences=sum(x["full"] for x in errors),
            literal_eligible=sum(r["literal"] is not None for r in errors),
            literal=sum(bool(r["literal"]) for r in errors),
            longer=sum(r["longer"] for r in errors),
            shorter=sum(r["shorter"] for r in errors),
            unknown=sum(r["unknown"] for r in errors),
        )
    return summary


def reading():
    m = read("extraction-metrics")
    assert m["scorer"] == read("pairs", L)["scorer"]
    tasks = rows("extraction", 1200)
    all_tasks = rows("second-coverage", SECOND_N)
    selected = sorted(
        all_tasks,
        key=lambda k: digest("transfer-second-20261223:" + all_tasks[k]["question"]),
    )[1200:2400]
    assert set(selected) == tasks.keys()
    extra = {}
    for k, item in tasks.items():
        upstream = all_tasks[k]
        assert upstream["question"] == item["question"] and not upstream["chosen"]
        assert upstream["group"] == item["group"]
        assert all(
            t["coverage"] == upstream["hits"]["full"] for t in item["out"].values()
        )
    for name, a, b in [("retry", "old", "exact"), ("check", "exact", "marked")]:
        for row in tasks.values():
            roll = row["out"]
            job = roll[name]
            assert job["second"] != roll[a]["fits"]
            assert job["use"] == (job["second"] and roll[b]["fits"])
            selected = roll[b] if job["use"] else roll[a]
            assert all(selected[f] == job[f] for f in selected if f != "tokens")
            assert (
                job["tokens"] == roll[a]["tokens"] + job["second"] * roll[b]["tokens"]
            )
        extra[name] = {
            k: sum(r["out"][name][k] for r in tasks.values()) for k in ("second", "use")
        }
    modes = ("old", "exact", "marked", "retry", "check")
    matches = [("old", a) for a in modes[1:]] + [
        ("exact", "marked"),
        ("exact", "check"),
    ]
    stats = hp_stats(list(tasks.values()), modes, matches)
    check_metrics(m["metrics"], stats["metrics"])
    stats["extra"] = extra
    for g, subset in partition_by_group(
        tasks.values(), ("bridge", "comparison")
    ).items():
        stats[g] = hp_stats(subset, modes, matches)
    return stats


def form_diagnosis():
    cases = rows("form", 1200)
    old = rows("extraction", 1200)
    official = read("form-metrics")
    assert official["scorer"] == read("pairs", L)["scorer"]
    assert cases.keys() == old.keys()
    initial = ("old", "exact", "marked")
    models = ("short_list", "copy_list", "signal")
    pairs = [
        ("old", "exact"),
        ("old", "short_list"),
        ("exact", "copy_list"),
        ("old", "signal"),
        ("exact", "marked"),
        ("short_list", "copy_list"),
    ]
    for k, item in cases.items():
        assert (
            item["group"] == old[k]["group"] and item["question"] == old[k]["question"]
        )
        assert type(item["binary"]) is bool
        o = item["out"]
        for name, v in o.items():
            assert type(v["binary"]) is bool and type(v["unknown"]) is bool
            assert not (v["binary"] and v["unknown"])
            if v["em"]:
                assert v["binary"] == item["binary"]
            if name in initial:
                plain = old[k]["out"][name]
                assert all(plain[j] == v[j] for j in plain if j != "fits")
    data = list(cases.values())
    stats = hp_stats(data, (*initial, *models), pairs)
    check_metrics(official["metrics"], stats["metrics"])
    batch = read("inventory")["batches"]["form"]
    calls = [x["out"][a] for x in data for a in models]
    assert len({x["request"] for x in calls}) == batch["unique"] == 3600
    costs = usage(calls)
    for key in ["generated", "length", "empty"]:
        assert costs[key] == batch[key]
    assert costs["tokens"] == batch["total_tokens"]
    counts = {}
    for name in (*initial, *models):
        counts[name] = dict(
            binary=sum(x["out"][name]["binary"] for x in data),
            false_binary=sum(
                x["out"][name]["binary"] and not x["binary"] for x in data
            ),
            correct_binary=sum(int(x["out"][name]["em"]) for x in data if x["binary"]),
            wrong_f1=pct(
                x["out"][name]["f1"] for x in data if not x["out"][name]["em"]
            ),
            words=sum(x["out"][name]["words"] for x in data),
        )
    mistakes = {k: [] for k in ("false_binary", "limit", "unknown", "other")}
    for x in data:
        prev, short = x["out"]["old"], x["out"]["exact"]
        if prev["em"] and not short["em"]:
            group = (
                "false_binary"
                if short["binary"] and not x["binary"]
                else "limit"
                if short["finish"] == "length"
                else "unknown"
                if short["unknown"]
                else "other"
            )
            mistakes[group].append(x)
    losses = {
        k: dict(n=len(v), recovered=sum(int(x["out"]["copy_list"]["em"]) for x in v))
        for k, v in mistakes.items()
    }
    assert (
        sum(x["n"] for x in losses.values())
        == stats["changes"]["exact-vs-old"]["em"]["worse"]
    )
    return stats | dict(
        questions_binary=sum(x["binary"] for x in data),
        counts=counts,
        losses=losses,
    )


def repeat_reading():
    raw = rows("repeat", 1200)
    shard = rows("second-coverage", SECOND_N)
    keys = sorted(
        shard, key=lambda k: digest("transfer-second-20261223:" + shard[k]["question"])
    )
    assert set(keys[2400:3600]) == raw.keys()
    assert len({shard[k]["question"] for k in keys[:3600]}) == 3600
    previous = rows("extraction", 1200)
    assert not {t["question"] for t in previous.values()} & {
        t["question"] for t in raw.values()
    }
    names = ("old", "short_list", "signal", "together")
    choices = []
    for k, t in raw.items():
        assert t["question"] == shard[k]["question"] and not shard[k]["chosen"]
        assert type(t["binary"]) is bool and t["group"] == shard[k]["group"]
        assert set(t["out"]) == set(names)
        for item in t["out"].values():
            assert item["coverage"] == shard[k]["hits"]["full"]
            if item["em"]:
                assert item["binary"] == t["binary"]
            choices.append(item)
    inv = read("inventory")["batches"]["repeat"]
    assert len({x["request"] for x in choices}) == inv["unique"] == 4800
    u = usage(choices)
    assert u["tokens"] == inv["total_tokens"]
    for field in ("empty", "generated", "length"):
        assert u[field] == inv[field]
    data = list(raw.values())
    pairs = [("old", a) for a in names[1:]] + [
        ("short_list", "together"),
        ("signal", "together"),
    ]
    stats = hp_stats(data, names, pairs)
    ref = read("repeat-metrics")
    assert ref["scorer"] == read("pairs", L)["scorer"]
    check_metrics(ref["metrics"], stats["metrics"])
    for binary, tag in [(True, "binary"), (False, "other")]:
        group = [x for x in data if x["binary"] == binary]
        stats[tag] = hp_stats(group, names, pairs)
        for a, m in stats[tag]["metrics"].items():
            m["chose_binary"] = sum(x["out"][a]["binary"] for x in group)
    return stats


def group_change(differences):
    """Clustered paired risk difference, in percentage points."""
    g = len(differences)
    assert g > 1 and all(v for v in differences.values())
    counts = [(len(v), sum(v)) for v in differences.values()]
    n = sum(length for length, _ in counts)
    total = sum(amount for _, amount in counts)
    effect = total / n
    variance = (
        g
        / (g - 1)
        * math.fsum((d - size * effect) ** 2 for size, d in counts)
        / (n * n)
    )
    se = 100 * math.sqrt(variance)
    omit = [100 * (total - d) / (n - size) for size, d in counts]
    return dict(
        n=n,
        groups=g,
        largest=max(i for i, _ in counts),
        net=int(total),
        change=round(100 * effect, 6),
        se=round(se, 6),
        range=[round(min(omit), 6), round(max(omit), 6)],
        normal=[round(100 * effect - 1.96 * se, 6), round(100 * effect + 1.96 * se, 6)],
    )


def dependence():
    results = {}
    for split, n in [("dev", 7405), ("unseen", 1200), ("second", 1200)]:
        groups = rows("groups-" + split, n)
        task = rows("second" if split == "second" else "trees-" + split, n)
        if split != "second":
            keyed(task, rows("controls-" + split, n))
        assert groups.keys() == task.keys()
        for k, r in groups.items():
            assert task[k]["question"] == r["question"]
            assert int(r["cluster"]) <= int(k)
            assert groups[r["cluster"]]["cluster"] == r["cluster"]
        results[split] = {}
        for metric in ("em", "coverage", "joint_em"):
            deltas = {}
            for k, x in task.items():
                diff = unit(x["out"]["full"][metric]) - unit(
                    x["out"]["overlap"][metric]
                )
                assert diff in (-1, 0, 1)
                deltas.setdefault(groups[k]["cluster"], []).append(diff)
            results[split][metric] = group_change(deltas)
    return results


def evidence_counts(totals, counts):
    assert len(totals) == len(counts) == 470 and sum(totals) == 890
    assert all(0 <= v <= n and n > 0 for v, n in zip(counts, totals, strict=True))
    return dict(
        any=sum(x > 0 for x in counts),
        all=sum(x == n for x, n in zip(counts, totals, strict=True)),
        micro=sum(counts),
        macro=pct(x / n for x, n in zip(counts, totals, strict=True)),
    )


def rerank_limit(totals, first, pool, depth):
    """Disjoint reasons for misses at five, even if the candidate pool were perfectly reranked."""
    assert len(totals) > 0 and depth >= 5
    hits = overflow = absent = recoverable = 0
    for n, chosen, available in zip(totals, first, pool, strict=True):
        assert 0 < n and 0 <= chosen <= min(5, n)
        assert chosen <= available <= min(n, depth, chosen + depth - 5)
        if chosen == n:
            hits += 1
        elif n > 5:
            overflow += 1
        elif available < n:
            absent += 1
        else:
            recoverable += 1
    assert hits + overflow + absent + recoverable == len(totals)
    return dict(
        n=len(totals),
        at_five=hits,
        too_many=overflow,
        missing=absent,
        misplaced=recoverable,
        ceiling=hits + recoverable,
    )


def aligned():
    records = rows("aligned", 500)
    public = read("external")
    local = rows("dual-small", 500)
    assert records.keys() == local.keys()
    assert (
        public["sha256"]["cfjson"]
        == "059c778ca389e2a5939505800acffd6349f0be7ada579238023d342784214932"
    )
    assert (
        public["sha256"]["papr5"]
        == "f46be9dd33b22ba105a66834c49736dec1e9084238923eb0c8941519fbb554ad"
    )
    assert (
        public["sha256"]["qmjs"]
        == "bd7da2dae1a0aa8d54e27e909e6e9062829e82489d34b3d0bd469228a04c0180"
    )
    for k, x in records.items():
        old = local[k]
        assert x["question"] == old["question"] and x["skip"] == old["skip"]
        assert x["n"] == len(old["targets"]) > 0
        for depth, v in x["original"].items():
            assert (
                len(set(old["targets"]) & set(old["ranks"]["original"][: int(depth)]))
                == v
            )
        for name in ("original", "cf", "papr"):
            vals = x[name]
            ordered = [vals[d] for d in sorted(vals, key=int)]
            assert ordered == sorted(ordered) and all(
                0 <= c <= min(int(d), x["n"]) for d, c in vals.items()
            )
    all_rows = list(records.values())
    assert sum(x["duplicate"] for x in all_rows) == 13
    used = [x for x in all_rows if not x["skip"]]
    totals = [x["n"] for x in used]
    by_method = {}
    for name in ("cf", "papr", "original"):
        depths = ("1", "5", "10", "20") if name == "papr" else ("1", "5", "10")
        by_method[name] = {
            d: evidence_counts(totals, [x[name][d] for x in used]) for d in depths
        }
    limits = {
        name: {
            d: rerank_limit(
                totals, [x[name]["5"] for x in used], [x[name][d] for x in used], int(d)
            )
            for d in by_method[name]
            if int(d) > 5
        }
        for name in by_method
    }
    assert [by_method[n]["5"]["all"] for n in ("cf", "papr", "original")] == [
        393,
        460,
        421,
    ]
    pairs = {}
    for name in ("cf", "papr"):
        pairs[name] = paired(
            [v[name]["5"] == v["n"] for v in used],
            [v["original"]["5"] == v["n"] for v in used],
        )
    qmg = {}
    for name in ("plain_cosine", "chunked_cosine"):
        qmg[name] = {
            str(len(s)): {
                d: sum(v["any_only"][name][d] for v in s) for d in ("1", "5", "10")
            }
            for s in (used, all_rows)
        }
    assert (
        qmg["chunked_cosine"]["500"]["5"] == 493
        and qmg["chunked_cosine"]["470"]["5"] == 464
    )
    judge = public["basira"]
    assert judge["unchanged_responses"] == sum(judge["labels"].values()) == 500
    assert judge["judge"] == "gpt-4o-2024-08-06"
    assert judge["labels"] == {"11": 492, "00": 7, "01": 1}
    positions = {
        d: place(
            by_method["original"][d]["all"],
            [by_method[x][d]["all"] for x in ("cf", "papr")],
        )
        for d in ("5", "10")
    }
    return dict(
        n=len(used),
        goal=sum(totals),
        counts=by_method,
        limits=limits,
        changes=pairs,
        qmg_any=qmg,
        external_judge=judge["labels"],
        positions=positions,
        reference=positions["5"],
        official_position=None,
    )


def chunking(tag):
    trial = rows(tag + "-chunks", 500)
    prior = rows("dual-" + tag, 500)
    assert trial.keys() == prior.keys()
    table = read("inventory")["batches"]["rank-" + tag]
    lock = read(tag + "-chunks-lock", HERE)
    assert table["input_hashes"] == {"rank-" + tag: lock["rank-" + tag + ".jobs"]}
    records = {}
    agreements = Counter()
    relevance = {
        band: {name: {"n": 0, "strong": 0} for name in ("target", "other")}
        for band in ("first", "later")
    }
    all_keys = []
    labels = []
    arms = ("original", "flat", "maximum", "three", "fusion", "grouped", "boost")
    for k, r in trial.items():
        old = prior[k]
        assert old["question"] == r["question"]
        n = r["candidates"]
        assert r["parts"] >= n >= 1
        top = r["ranks"]["original"]
        assert set(r["ranks"]) == set(arms) and top[:10] == old["ranks"]["original"]
        assert all(
            len(v) == len(set(v)) == min(n, 20) and min(v) >= 0 and max(v) < n
            for v in r["ranks"].values()
        )
        ratings = r["ratings"]
        assert len(ratings) == len(top)
        for x in ratings:
            assert x["grade"] in (0, 1, 2, None)
            assert records.setdefault(x["request"], x) == x
            agreements[str(x["grade"])] += 1
        grades = [v["grade"] if v["grade"] is not None else 1 for v in ratings]
        order = sorted(range(len(top)), key=lambda i: -grades[i])
        assert r["ranks"]["grouped"] == [top[j] for j in order]
        weighted = sorted(
            range(len(top)), key=lambda i: -1 / (8 + i) - 0.01 * (grades[i] - 1)
        )
        assert r["ranks"]["boost"] == [top[j] for j in weighted]
        if not old["skip"]:
            all_keys.append(k)
            labels.append(set(old["targets"]))
            for i, (candidate, value) in enumerate(zip(top, ratings, strict=True)):
                bucket = relevance["first" if i < 5 else "later"]
                cell = bucket["target" if candidate in labels[-1] else "other"]
                cell["n"] += 1
                cell["strong"] += value["grade"] == 2
    game = usage(list(records.values()))
    assert table["unique"] == len(records)
    assert table["total_tokens"] == game["tokens"]
    assert sum(agreements.values()) == sum(table["jobs"].values())
    for f in ("empty", "length", "generated"):
        assert game[f] == table[f]
    totals = list(map(len, labels))

    def outcome(a, d):
        return [
            len(t & set(trial[k]["ranks"][a][:d]))
            for k, t in zip(all_keys, labels, strict=True)
        ]

    def success(a):
        return [t == n for t, n in zip(outcome(a, 5), totals, strict=True)]

    base = success("original")
    by_arm = {}
    for a in arms:
        counts = {
            str(d): evidence_counts(totals, outcome(a, d)) for d in [1, 5, 10, 20]
        }
        limits = {
            str(d): rerank_limit(totals, outcome(a, 5), outcome(a, d), d)
            for d in (10, 20)
        }
        by_arm[a] = dict(counts=counts, delta=paired(base, success(a)), limits=limits)
    for name in ("boost", "grouped"):
        assert by_arm[name]["counts"]["20"] == by_arm["original"]["counts"]["20"]
        for field in ("too_many", "missing", "ceiling"):
            assert (
                by_arm[name]["limits"]["20"][field]
                == by_arm["original"]["limits"]["20"][field]
            )
    assert (
        relevance["first"]["target"]["n"] == by_arm["original"]["counts"]["5"]["micro"]
    )
    assert (
        sum(v["target"]["n"] for v in relevance.values())
        == by_arm["original"]["counts"]["20"]["micro"]
    )
    if tag == "small":
        audit = aligned()
        assert by_arm["original"]["limits"]["10"] == audit["limits"]["original"]["10"]
        for d, c in audit["counts"]["original"].items():
            assert by_arm["original"]["counts"][d] == c
    return dict(
        n=len(totals),
        total_goals=sum(totals),
        arms=by_arm,
        ratings=dict(agreements),
        relevance=relevance,
        invocations=table["unique"],
        parts=sum(r["parts"] for r in trial.values()),
        **game,
    )


def score_orders(pool, pairs, *, messages=False):
    assert len(pool) == len(set(pool)) == 20
    assert all((0 if messages else 1) <= len(pairs[str(i)]) <= 3 for i in pool)
    orders = {"prior": pool}
    for name, n in [("one", 1), ("max", 3)]:
        if messages and name == "one":
            continue
        assert all(math.isfinite(x["score"]) for i in pool for x in pairs[str(i)])
        values = {
            i: max((x["score"] for x in pairs[str(i)][:n]), default=-math.inf)
            for i in pool
        }
        new = sorted(pool, key=lambda i: -values[i])
        orders[name] = new
        score = {v: 1 / (8 + i) + 1 / (8 + new.index(v)) for i, v in enumerate(pool)}
        orders[name + "_rrf"] = sorted(pool, key=lambda i: -score[i])
    return orders


def score_rankings(raw, plans):
    assert raw.keys() == plans.keys() and len(raw) == 500
    ranked = {}
    for k, r in raw.items():
        pools = plans[k]["ranks"]
        assert plans[k]["question"] == r["question"]
        assert set(map(int, r["pairs"])) == set(pools["original"] + pools["fusion"])
        ranked[k] = {
            key: score_orders(pools[key], r["pairs"]) for key in ("original", "fusion")
        }
    return ranked


def papr_breakdown(ids, prior, ranked, public):
    """Audit the fixed top-five selection only after ranking is frozen."""
    groups = {}
    for k in ids:
        row = prior[k]
        targets = set(row["targets"])
        assert row["question"] == public[k]["question"]
        assert len(targets) == public[k]["n"] > 0
        order = ranked[k]["fusion"]["max_rrf"]
        missing = targets.difference(order[:5])
        covered = targets.issubset(order)
        papr = public[k]["papr"]["5"] == len(targets)
        lost = papr and bool(missing)
        for label in (row["category"], "targets_" + str(len(targets)), "all"):
            groups.setdefault(label, Counter()).update(
                n=1,
                ours=not missing,
                papr=papr,
                ours_only=not missing and not papr,
                papr_only=lost,
                in_pool=lost and covered,
                missing_one=lost and covered and len(missing) == 1,
            )
    return {k: dict(v) for k, v in groups.items()}


def pair_study(tag, *, turns=False):
    raw = rows(tag + ("-turn-retrieval" if turns else "-pairs"), 500)
    plans = rows(tag + "-chunks", 500)
    if turns:
        assert digest(raw) == read("turn-retrieval-lock", HERE)[tag]
        ranked = {k: r["orders"] for k, r in raw.items()}
        for k, r in raw.items():
            assert plans[k]["question"] == r["question"]
            candidates = plans[k]["candidates"]
            assert set(r["orders"]) == {"turns", "original", "fusion"}
            for choices in r["orders"].values():
                assert all(0 <= x < candidates for x in choices["prior"])
                assert choices == score_orders(
                    choices["prior"], r["pairs"], messages=True
                )
    else:
        lock = read("pair-rank-lock", HERE)[tag]
        assert digest(raw) == lock["inputs"]
        ranked = score_rankings(raw, plans)
        assert digest(ranked) == lock["orders"]
    prior = rows("dual-" + tag, 500)
    ids = [k for k in ranked if not prior[k]["skip"]]
    target = {k: set(prior[k]["targets"]) for k in ids}
    totals = [len(target[k]) for k in ids]
    terms = [
        v for row in raw.values() for group in row["pairs"].values() for v in group
    ]
    assert all(0 < v["tokens"] <= 256 and len(v["request"]) == 64 for v in terms)

    def at_five(key, name):
        return [target[k].issubset(ranked[k][key][name][:5]) for k in ids]

    original = [target[k].issubset(plans[k]["ranks"]["original"][:5]) for k in ids]
    roles = rows(tag, 500, key="index")
    direct = [roles[int(k)]["skip"] is None for k in ids]
    assert sum(direct) == 419 and len(ids) == 470
    if turns:
        chunks = score_rankings(rows(tag + "-pairs", 500), plans)
        previous = [target[k].issubset(chunks[k]["fusion"]["max_rrf"][:5]) for k in ids]
    result = {}
    compared = aligned()["counts"] if tag == "small" else None
    for key in next(iter(ranked.values())):
        start = at_five(key, "prior")
        pool = {}
        for name in next(iter(ranked.values()))[key]:
            counts = {}
            by_depth = {}
            for depth in (5, 10, 20):
                hits = [
                    len(target[k].intersection(ranked[k][key][name][:depth]))
                    for k in ids
                ]
                counts[str(depth)] = evidence_counts(totals, hits)
                by_depth[depth] = hits
            won = at_five(key, name)
            assert sum(won) == counts["5"]["all"]
            pool[name] = dict(
                counts=counts,
                delta=paired(start, won),
                since_base=paired(original, won),
                with_user=sum(a and b for a, b in zip(direct, won, strict=True)),
                assistant_only=sum(
                    not a and b for a, b in zip(direct, won, strict=True)
                ),
            )
            if turns:
                pool[name]["vs_chunks"] = paired(previous, won)
            if key == "fusion" and name == "max_rrf":
                pool[name]["limit"] = rerank_limit(
                    totals, by_depth[5], by_depth[20], 20
                )
            if compared and key == "fusion" and name == "max_rrf":
                aligned_rows = rows("aligned", 500)
                pool[name]["vs_public"] = {
                    x: paired(
                        [aligned_rows[k][x]["5"] == len(target[k]) for k in ids], won
                    )
                    for x in ("papr", "cf")
                }
                pool[name]["positions"] = {
                    d: place(
                        counts[d]["all"],
                        [compared[ref][d]["all"] for ref in ("papr", "cf")],
                    )
                    for d in ("5", "10")
                }
                if turns:
                    audit = papr_breakdown(ids, prior, ranked, aligned_rows)
                    assert audit["all"]["ours"] == counts["5"]["all"]
                    assert audit["all"]["papr"] == compared["papr"]["5"]["all"]
                    pool[name]["breakdown"] = audit
        assert all(
            m["counts"]["20"] == pool["prior"]["counts"]["20"] for m in pool.values()
        )
        result[key] = pool
    return dict(
        arms=result,
        pairs=len(terms),
        tokens=sum(t["tokens"] for t in terms),
        at_limit=sum(t["tokens"] == 256 for t in terms),
        qa=None,
    )


def session_choices():
    replies = rows("joint", 1000)
    locks = read("joint-lock", HERE)
    inventory = read("inventory")["batches"]
    calls = {"polarity": [], "listwise": []}
    groups = {}
    digits = Counter()
    for tag in ("small", "medium"):
        original = rows(tag + "-chunks", 500)
        prior = rows("dual-" + tag, 500)
        totals = []
        hits = {}
        counts = {}
        costs = Counter()
        positions = Counter()
        for k, entry in original.items():
            q = replies[tag + "." + k]["out"]
            assert set(q) == (
                {"forward", "reverse", "inverted", "binary"}
                if tag == "small"
                else {"forward", "reverse"}
            )
            kept = not prior[k]["skip"]
            top = entry["ranks"]["original"]
            assert len(top) == 20
            target = {i for i, v in enumerate(top) if v in prior[k]["targets"]}
            if kept:
                totals.append(len(prior[k]["targets"]))
            grades = {
                "original": [1] * 20,
                "digit": [x["grade"] for x in entry["ratings"]],
            }
            if tag == "small":
                for kind in ("inverted", "binary"):
                    calls["polarity"].extend(q[kind])
                    costs[kind] += sum(x["tokens"] for x in q[kind])
                    grades[kind] = [v["grade"] for v in q[kind]]
                for a, b in zip(grades["digit"], grades["inverted"], strict=True):
                    if a is not None and b is not None:
                        digits["valid"] += 1
                        digits["same_symbol"] += a == 2 - b
                        digits["same_meaning"] += a == b
                        digits["zero_twice"] += a == 0 and b == 2
            selected = {}
            for kind in ("forward", "reverse"):
                call = q[kind]
                calls["listwise"].append(call)
                costs[kind] += call["tokens"]
                ids = call["picked"]
                if ids is not None:
                    assert ids == sorted(set(ids)) and set(ids) <= set(range(20))
                positions[kind + "_invalid"] += ids is None
                positions[kind + "_none"] += ids == []
                selected[kind] = set(ids or [])
            a, b = selected.values()
            both = a & b
            costs["both"] += q["forward"]["tokens"] + q["reverse"]["tokens"]
            if kept and all(q[m]["picked"] is not None for m in selected):
                positions["valid_pair"] += 1
                positions["equal"] += a == b
                positions["nonempty_equal"] += a == b and bool(a)
                positions["shown_first"] += sum(i < 5 for i in a) + sum(
                    i >= 15 for i in b
                )
                positions["shown_last"] += sum(i < 5 for i in b) + sum(
                    i >= 15 for i in a
                )
            for kind, chosen in {**selected, "both": both}.items():
                grades[kind] = [2 if i in chosen else 0 for i in range(20)]
            for name, v in grades.items():
                assert len(v) == 20 and set(v) <= {None, 0, 1, 2}
                details = counts.setdefault(name, Counter())
                details["high"] += v.count(2)
                details["low"] += v.count(0)
                details["invalid"] += v.count(None)
                if not kept:
                    continue
                details["found"] += sum(v[i] == 2 for i in target)
                details["others"] += v.count(2) - sum(v[i] == 2 for i in target)
                order = sorted(range(20), key=lambda i: -(1 if v[i] is None else v[i]))
                for depth in (5, 10):
                    hits.setdefault(name, {}).setdefault(str(depth), []).append(
                        len(target.intersection(order[:depth]))
                    )
        seen = [c == n for c, n in zip(hits["original"]["5"], totals, strict=True)]
        methods = {}
        for name, h in hits.items():
            full = [c == n for c, n in zip(h["5"], totals, strict=True)]
            methods[name] = dict(
                counts={k: evidence_counts(totals, x) for k, x in h.items()},
                delta=paired(seen, full),
                statistics=dict(counts[name]),
                tokens=costs[name],
            )
        assert methods["original"]["counts"]["5"]["all"] == (
            421 if tag == "small" else 367
        )
        methods["digit"]["tokens"] = inventory["rank-" + tag]["total_tokens"]
        groups[tag] = dict(arms=methods, positions=dict(positions))
    assert {
        k + ".jobs": h
        for batch in calls
        for k, h in inventory[batch]["input_hashes"].items()
    } == locks
    for name, entries in calls.items():
        batch = inventory[name]
        assert len(entries) == len({x["request"] for x in entries}) == batch["unique"]
        for key, v in usage(entries).items():
            if key != "median_ms":
                assert v == batch["total_tokens" if key == "tokens" else key]
    return groups | dict(digits=dict(digits), qa=None)


def minimal():
    m = read("minimal-metrics")
    batch = read("inventory")["batches"]["minimal"]
    assert m["locks"] == read("minimal-lock", HERE)
    assert batch["input_hashes"]["minimal"] == m["locks"]["minimal.jobs"]
    assert m["scorer"] == read("pairs", L)["scorer"]
    assert m["predictions"] == batch["predictions"]
    assert batch["jobs"] == {"minimal": m["fresh"]}
    selected = {}
    fresh = {}
    result = {}
    seeds = ("20261223", "101", "2017")
    modes = ("overlap", "bit", "arrows", "full")
    all_modes = (*modes, "shuffled")
    pairs = [("overlap", a) for a in modes[1:]] + [
        ("bit", "arrows"),
        ("bit", "full"),
        ("arrows", "full"),
    ]

    def summary(data):
        hits = {
            a: [sum(v["hits"][s + "." + a] for v in data) for s in seeds]
            for a in all_modes
        }
        stats = hp_stats(data, modes, pairs)
        assert all(hits[a][0] == stats["metrics"][a]["articles"] for a in modes)
        return stats | dict(trials=hits)

    for tag, n in [("dev", 7405), ("unseen", 1200), ("second", 1200)]:
        rows_new = rows("minimal-" + tag, n)
        base = rows("second" if tag == "second" else "trees-" + tag, n)
        if tag != "second":
            keyed(base, rows("controls-" + tag, n))
        assert base.keys() == rows_new.keys()
        for k, r in rows_new.items():
            assert r["hits"].keys() == {s + "." + a for s in seeds for a in all_modes}
            assert all(type(v) is bool for v in r["hits"].values())
            assert set(r["out"]) == {"bit", "arrows"}
            for x in r["out"].values():
                memory = (x["response"], x["finish"], x["tokens"], x["fresh"])
                assert selected.setdefault(x["request"], memory) == memory
                if x["fresh"]:
                    fresh[x["request"]] = x["tokens"]
                for v in base[k]["out"].values():
                    if v["request"] == x["request"]:
                        assert not x["fresh"] and all(
                            v[a] == x[a]
                            for a in (
                                "response",
                                "finish",
                                "tokens",
                                "coverage",
                                "em",
                                "f1",
                            )
                        )
        keyed(rows_new, base)
        for q in rows_new.values():
            for a in modes:
                assert q["hits"][seeds[0] + "." + a] == q["out"][a]["coverage"]
        all_rows = list(rows_new.values())
        result[tag] = summary(all_rows)
        check_metrics(m["metrics"][tag], result[tag]["metrics"])
        if tag == "dev":
            for group, data in partition_by_group(
                all_rows, ("bridge", "comparison")
            ).items():
                result[group] = summary(data)
            novelty = rows("novelty", n, L)
            assert all(
                novelty[k]["question"] == r["question"] for k, r in rows_new.items()
            )
            result["all_new"] = summary(
                [r for k, r in rows_new.items() if novelty[k]["all_new"]]
            )
    assert m["distinct"] == len(selected)
    assert m["fresh"] == batch["unique"] == len(fresh)
    assert sum(fresh.values()) == batch["total_tokens"]
    return dict(
        results=result, seeds=list(seeds), fresh=len(fresh), distinct=len(selected)
    )


def published():
    """Keep these community outputs outside reference placements and our grades."""
    manifest = read("published-files")
    assert len(manifest) == 9
    assert (
        manifest["longsha"]
        == "faa2b703d59569971b297b7f49b1950cc6066922f728cd05425d11c05c59cb1f"
    )
    assert (
        manifest["longjudgments"]
        == "72a1f835aa7aaeca2009deb17f8fa0f040f3f5d58ecb49b37f2c4a25aec0703e"
    )
    assert (
        manifest["loomcr"]
        == "3e646ff1d1cad141085254a651b6ee671bdc5dde068cd3651e9df9567b398ac5"
    )
    reports = rows("published", 1671 + 400)
    original = rows("mab-grade", 3271, B)
    questions = {}
    for path, number in (
        ("movies", 200),
        ("classes", 500),
        ("events", 1500),
        ("mystery", 71),
        ("documents", 200),
    ):
        questions.update({k: v["question"] for k, v in rows(path, number).items()})
    names = {
        "factconsolidation_mh_262k": "fc_multi",
        "factconsolidation_sh_262k": "fc_single",
        "ruler_qa1_197K": "doc_single",
        "ruler_qa2_421K": "doc_multi",
        "eventqa_full": "event",
        "detective_qa": "detective",
        "recsys_redial_full": "movie",
    }
    stats = {"long": {}, "loom": {}}
    for tag, rec in reports.items():
        team, item = tag.split(".", 1)
        assert item in original and team in stats
        assert (
            rec["group"] == original[item]["group"]
            and rec["metric"] == original[item]["metric"]
        )
        g = rec["group"]
        if item in questions:
            assert questions[item] == rec["question"]
        else:
            assert g.startswith("factconsolidation_")
            assert (
                reports[("long" if team == "loom" else "loom") + "." + item]["question"]
                == rec["question"]
            )
        title = (
            names[g]
            if not g.startswith("icl_")
            else ("classes" if team == "long" else "banking")
        )
        lines = stats[team].setdefault(title, [])
        v = rec["values"]
        assert "reported" in v and "raw" in v
        assert not lines or v.keys() == lines[0].keys()
        lines.append(v)
    assert {k: len(v) for k, v in stats["long"].items()} == {
        "classes": 500,
        "event": 500,
        "detective": 71,
        "movie": 200,
        "doc_single": 100,
        "doc_multi": 100,
        "fc_single": 100,
        "fc_multi": 100,
    }
    assert {k: len(v) for k, v in stats["loom"].items()} == {
        "banking": 100,
        "doc_single": 100,
        "fc_single": 100,
        "fc_multi": 100,
    }
    result = {}
    for team, blocks in stats.items():
        out = result[team] = {}
        for col, records in blocks.items():
            reported = [r["reported"] for r in records]
            fields = {}
            for f in records[0]:
                values = [r[f] for r in records]
                fields[f] = dict(
                    pct=pct(values),
                    sum=round(math.fsum(values), 6),
                    mismatch=sum(
                        abs(a - b) > 1e-8 for a, b in zip(values, reported, strict=True)
                    ),
                )
            out[col] = dict(n=len(records), values=fields)
    return result


def conflict_review():
    cases = rows("current-review", 200)
    local = rows("facts", 800)
    community = rows("published", 2071)
    truth = rows("questions", 800, L)
    for k, item in cases.items():
        old = truth[k]
        assert item["group"] == old["group"] and item["status"] == old["audit"]
        assert item["group"].endswith("_262k") and item["question"] == old["question"]
        assert set(item["out"]) == {"local", "long", "loom"}
        for team, row in item["out"].items():
            ref = row["reference"]
            if team == "local":
                assert ref == {
                    v: local[k]["out"]["loose"][v] for v in ("hit", "strict")
                }
            else:
                val = community[team + ".Conflict_Resolution." + k]["values"]
                assert ref["hit"] == val["clean" if team == "loom" else "raw"]
                assert ref["strict"] == val["exact"]
            assert (row["current"] is not None) == (item["status"] == "different")
            for value in (ref, row["current"]):
                if value is not None:
                    assert 0 <= value["strict"] <= value["hit"] <= 1
        picked = local[k]["out"]["loose"]
        prior = old["out"]["terminal" if picked["request"] is None else "priority"]
        assert all(
            picked[field] == prior[field]
            for field in ("request", "response", "hit", "strict")
        )
        item["covered"] = prior["coverage"]
    result = {}
    for size, name, counts in [
        ("sh", "fc_single", (97, 3, 0)),
        ("mh", "fc_multi", (64, 25, 11)),
    ]:
        subset = [
            x
            for x in cases.values()
            if x["group"] == "factconsolidation_" + size + "_262k"
        ]
        result[name] = {}
        for status, n in zip(
            ("match", "different", "missing_edge"), counts, strict=True
        ):
            part = [x for x in subset if x["status"] == status]
            assert len(part) == n
            group = result[name][status] = dict(n=n)
            group["local_miss_covered"] = sum(
                x["covered"] and not x["out"]["local"]["reference"]["hit"] for x in part
            )
            for team in ("local", "long", "loom"):
                passed = [x["out"][team] for x in part]
                group[team] = dict(
                    hit=sum(r["reference"]["hit"] for r in passed),
                    strict=sum(r["reference"]["strict"] for r in passed),
                )
                if status == "different":
                    group[team].update(
                        latest=sum(r["current"]["hit"] for r in passed),
                        exact=sum(r["current"]["strict"] for r in passed),
                        both=sum(
                            r["current"]["hit"] and r["reference"]["hit"]
                            for r in passed
                        ),
                    )
    return result


def shared_turns():
    cases = rows("overlap", 300)
    common = rows("dual-small", 500)
    medium = rows("dual-medium", 500)
    by_question = {r["question"]: k for k, r in medium.items()}
    assert (
        set(by_question) == {r["question"] for r in common.values()}
        and len(by_question) == 500
    )
    received = rows("answer-conversational", 300)
    assert {x["mab"] for x in cases.values()} == received.keys()
    reads = {t: rows("answer-" + t + "-qa", 500) for t in ("small", "medium")}
    sizes = {}
    for k, item in cases.items():
        old = common[k]
        assert item["question"] == old["question"] and item["skip"] == old["skip"]
        assert (
            0
            <= item["same_target_time"]
            <= item["same_date"]
            <= item["present"]
            <= item["targets"]
            == len(old["targets"])
        )
        assert 0 <= item["same_offset"] <= item["present"]
        seq = item["mab"].rsplit(".", 1)[0]
        assert sizes.setdefault(seq, item["combined"]) == item["combined"]
        assert received[item["mab"]]["grade"] is None
        assert item["medium_key"] == by_question[item["question"]]
        assert (
            reads["small"][k]["grade"]
            is reads["medium"][item["medium_key"]]["grade"]
            is None
        )
        assert not item["same_time"] or item["same_day"]
    assert len(sizes) == 5 and len({x["question"] for x in cases.values()}) == 300
    a = list(cases.values())
    all_groups = {
        k: medium[by_question[row["question"]]]
        for k, row in common.items()
        if not row["skip"]
    }
    assert len(all_groups) == 470
    for k, other in all_groups.items():
        assert not other["skip"] and other["category"] == common[k]["category"]
        assert len(other["targets"]) == len(common[k]["targets"])

    def covered(row, d):
        return set(row["targets"]) <= set(row["ranks"]["original"][:d])

    return dict(
        n=len(a),
        unique=len(common),
        same_index=sum(
            by_question[item["question"]] == k for k, item in common.items()
        ),
        length_change={
            str(depth): paired(
                [covered(common[k], depth) for k in all_groups],
                [covered(row, depth) for row in all_groups.values()],
            )
            for depth in (5, 10)
        },
        groups=sorted(sizes.values()),
        scored=None,
        totals={
            v: sum(r[v] for r in a)
            for v in (
                "same_time",
                "same_day",
                "same_mab_in_medium",
                "skip",
                "present",
                "targets",
                "same_target_time",
                "same_date",
                "same_offset",
                "earlier",
                "temporal",
            )
        },
        temporal_other_date=sum(r["temporal"] and not r["same_day"] for r in a),
        temporal_totals={
            v: sum(r[v] for r in a if r["temporal"])
            for v in ("targets", "present", "same_offset", "same_date")
        },
        temporal_other_offset=sum(
            r["temporal"] and r["same_offset"] < r["present"] for r in a
        ),
        different_source=sum(r["targets"] != r["present"] for r in a),
        differences={
            t: sum(
                dataset[item["medium_key"] if t == "medium" else k]["response"]
                != received[item["mab"]]["response"]
                for k, item in cases.items()
            )
            for t, dataset in reads.items()
        },
    )


def calendar_study(tag):
    orders = rows(tag + "-calendar", 500)
    target = rows("dual-" + tag, 500)
    user = rows(tag, 500, key="index")
    assert target.keys() == orders.keys()
    methods = ("original", "recent", "priority", "soft", "both")
    subset = {"both": [], "user": [], "time": [], "anchored": []}
    for k, item in orders.items():
        old = target[k]
        assert item["question"] == old["question"]
        ranks = item["ranks"]
        assert (
            set(methods) == ranks.keys()
            and ranks["original"]
            == old["ranks"]["original"]
            == user[int(k)]["arms"]["mixed"]["top"]
        )
        assert len(set(ranks["original"])) == 10
        assert all(sorted(v) == sorted(ranks["original"]) for v in ranks.values())
        assert all(0 <= i < 10 for i in item["talk"] + item["event"])
        if not item["days"]:
            assert not item["talk"] and not item["event"]
            assert all(
                ranks[x] == ranks["original"] for x in ("priority", "soft", "both")
            )
        if not old["skip"]:
            subset["both"].append(k)
            if old["category"] == "temporal-reasoning":
                subset["time"].append(k)
            if item["days"]:
                subset["anchored"].append(k)
        if user[int(k)]["skip"] is None:
            subset["user"].append(k)
    assert len(subset["both"]) == 470 and len(subset["user"]) == 419
    result = {}
    for group, keys in subset.items():
        out = result[group] = dict(n=len(keys), methods={})
        labels = [
            set(user[int(k)]["evidence"] if group == "user" else target[k]["targets"])
            for k in keys
        ]
        assert all(labels)
        for name in methods:
            shown = [set(orders[k]["ranks"][name][:5]) for k in keys]
            hits = [t <= x for t, x in zip(labels, shown, strict=True)]
            any_hit = [bool(t & x) for t, x in zip(labels, shown, strict=True)]
            if name == "original":
                baseline, any_orig, prior = hits, any_hit, shown
            out["methods"][name] = dict(
                all=sum(hits),
                any=sum(any_hit),
                changed=sum(u != v for u, v in zip(prior, shown, strict=True)),
                movement=paired(baseline, hits) if keys else None,
                movement_any=paired(any_orig, any_hit) if keys else None,
            )
    return result


def visibility():
    ref = read("delivery-paper")
    cases = rows("visibility", 300)
    docs = rows("documents", 200)
    facts = rows("facts", 800)
    calls = rows("questions", 800, L)
    report = {}
    for group in ("doc_single", "fc_single", "fc_multi"):
        assert len(ref[group]) == 6
        for paper in ref[group].values():
            n = paper["visible"]
            missed = paper["not_offered"]
            fail = paper["wrong"]
            assert 0 <= missed <= min(100 - n, fail)
            assert abs(100 * (n - fail + missed) / n - paper["conditional"]) <= 0.050001
            if n == 100:
                assert paper["other"] is None
            else:
                assert (
                    abs(100 * (100 - n - missed) / (100 - n) - paper["other"])
                    <= 0.050001
                )
        items = [r for r in cases.values() if r["group"] == group]
        assert len(items) == 100
        document = group == "doc_single"
        methods = (
            ("fragment", "record", "both", "link")
            if document
            else ("live", "priority", "loose", "closed")
        )
        arm = report[group] = {}
        for name in methods:
            obs = []
            for r in items:
                key = r["key"]
                item = r["out"][name]
                assert set(r["out"]) == set(methods)
                assert not item["phrase"] or item["visible"]
                assert item["characters"] > 0
                if document:
                    assert docs[key]["group"] == "ruler_qa1_197K"
                    hit = docs[key]["out"][name]["hit"]
                else:
                    k = key.removeprefix("Conflict_Resolution.")
                    assert calls[k]["group"] == (
                        "factconsolidation_"
                        + ("mh" if group == "fc_multi" else "sh")
                        + "_262k"
                    )
                    choice = (
                        facts[k]["out"][name]
                        if name in ("loose", "closed")
                        else calls[k]["out"][name]
                    )
                    assert (choice["request"] is None) == item["direct"]
                    original = (
                        ("terminal" if item["direct"] else "priority")
                        if name in ("loose", "closed")
                        else name
                    )
                    assert calls[k]["out"][original]["coverage"] == item["covered"]
                    if name in ("loose", "closed") and not item["direct"]:
                        assert item == r["out"]["priority"]
                    hit = choice["hit"]
                assert hit in (0, 1)
                obs.append(dict(hit=int(hit), **item))

            def summary(values):
                available = [v for v in values if v["visible"]]
                absent = [v for v in values if not v["visible"]]
                return dict(
                    n=len(values),
                    correct=sum(v["hit"] for v in values),
                    visible=len(available),
                    phrase=sum(v["phrase"] for v in values),
                    hit_given_visible=sum(v["hit"] for v in available),
                    conditional=pct(v["hit"] for v in available) if available else None,
                    hit_without=sum(v["hit"] for v in absent),
                    wrong_absent=sum(not v["hit"] for v in absent),
                    wrong_visible=sum(not v["hit"] for v in available),
                    full_path=None if document else sum(v["covered"] for v in values),
                )

            result = arm[name] = summary(obs)
            if name in ("loose", "closed"):
                result["reader"] = summary([v for v in obs if not v["direct"]])
                result["program"] = summary([v for v in obs if v["direct"]])
    return dict(internal=report, paper=ref)


def snapshot():
    refs = read("references")
    origin = read("origins")
    assert (
        origin["files"] == 103
        and origin["commit"] == "5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26"
    )
    assert refs["hashes"]["cl"] == read("inputs", B)["cl-board.json"]
    assert (
        len(refs["hotpot"]["retrieval_dev"]) == 7
        and len(refs["loco"]) == 21
        and len(refs["long"]) == 12
    )
    metrics = {t: sessions(t, refs["long"]) for t in ("small", "medium", "original")}
    return dict(
        cl=bench_cl(refs["cl"]),
        database_models=read("inventory")["historical_database"],
        long=metrics,
        releases=releases(metrics),
        handover=handover(),
        related=read("related")["small"],
        community=published(),
        visibility=visibility(),
        conflict_review=conflict_review(),
        shared_turns=shared_turns(),
        calendar={t: calendar_study(t) for t in ("small", "medium")},
        aligned=aligned(),
        chunking={t: chunking(t) for t in ("small", "medium")},
        session_choices=session_choices(),
        pair_rank={t: pair_study(t) for t in ("small", "medium")},
        turn_rank={t: pair_study(t, turns=True) for t in ("small", "medium")},
        allocations=allocations(),
        retention=retention(),
        rotation=rotated(refs["mab"]),
        crossing=cross(refs["mab"]),
        loco=dialog(refs["loco"]),
        dialogue_only=independent_dialogues(refs["loco"]),
        mab=tasks_mab(refs["mab"]),
        hotpot=hp(refs["hotpot"]),
        dependence=dependence(),
        minimal=minimal(),
        citations=citation_audit(),
        reading=reading(),
        form=form_diagnosis(),
        repeat=repeat_reading(),
        events=event_controls(),
        generated={
            t: unscored(t, n)
            for t, n in [
                ("small-qa", 500),
                ("medium-qa", 500),
                ("narrative", 100),
                ("conversational", 300),
            ]
        },
        cost=cost_info(),
        chronology=chronology(),
        windows={k: extra(k) for k in ("small", "medium")},
    )


def freeze(summary):
    text = (
        json.dumps(
            summary, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False
        )
        + "\n"
    )
    with (RESULTS / "summary.json").open("x") as f:
        f.write(text)
    files = sorted(RESULTS.iterdir())
    assert all(
        p.is_file() and not p.is_symlink() and p.name.endswith((".json", ".jsonl.gz"))
        for p in files
    )
    with (RESULTS / "SHA256SUMS").open("x") as f:
        for p in files:
            print(sha(p), p.name, sep="  ", file=f)


def run(save=False):
    for p in (B, L, HERE.parent / "relations/results"):
        verify(p)
    if not save:
        verify(RESULTS, strict=True)
    output = snapshot()
    if save:
        freeze(output)
        verify(RESULTS, strict=True)
    assert output == read("summary")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--freeze", action="store_true", help="Only in a fresh experiment directory"
    )
    data = run(parser.parse_args().freeze)
    for k in ["interval-fill", "cards-1", "study-1", "database", "growth-product"]:
        d = data["cl"]["standings"][k]
        print("CL-Bench", k, round(d["mean"], 6), d["reference"])
    for k, d in data["long"].items():
        print(
            "LongMemEval",
            k,
            d["arms"]["mixed"]["5"]["count"],
            "/",
            d["count"],
            "QA",
            d["qa"],
        )
    for k, d in data["turn_rank"].items():
        main = d["arms"]["fusion"]["max_rrf"]
        print(
            "LongMemEval",
            k,
            "all roles",
            main["counts"]["5"]["all"],
            "/ 470",
            main.get("positions", {}).get("5"),
        )
    for k, d in (data["loco"]["arms"] | data["dialogue_only"]["arms"]).items():
        print("LoCoMo", k, d["ordinary"], d["adversarial"], d["overall"])
    for k, arms in data["mab"]["columns"].items():
        print("MAB", k, {m: round(r["score"], 3) for m, r in arms.items()})
    for k in ["dev", "unseen", "second"]:
        for m, r in data["hotpot"][k]["metrics"].items():
            print("HotpotQA", k, m, r["articles"], r["correct"], r["joint_f1"])
    print("Controls", data["events"]["synthetic"])
    print("Unscored", sum(d["n"] for d in data["generated"].values()))
    print("Local reader", data["cost"])
