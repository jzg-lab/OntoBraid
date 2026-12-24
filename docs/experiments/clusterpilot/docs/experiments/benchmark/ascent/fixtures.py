"""Independent generated cases, Python truth. Never import an official question, answer or SQL file."""

from __future__ import annotations
from datetime import date
import random
import sqlite3
from contextlib import closing
import json

GROUPS = ("Office Products", "Electronics", "Musical Instruments")
TOPICS = ("Orchid", "Dune", "Vale", "Esker", "Fir")


def stamp(day, kind):
    if kind == "iso":
        return day.isoformat()
    value = (day - date(1970, 1, 1)).days * 86400
    return value * (1000 if kind == "ms" else 1)


def generate(seed, stage, folder):
    rng = random.Random(seed * 2 + stage)
    business = list(GROUPS)
    rng.shuffle(business)
    # Each stage relabels, reassigns physical families, and refreshes the data.
    suffixes = rng.sample(range(21, 99), len(business))
    tasks = []

    def ask(tag, prompt, answer):
        assert isinstance(answer, int) and not isinstance(answer, bool)
        tasks.append(
            dict(
                question_id=1000 + stage * 20 + len(tasks),
                question=prompt,
                answer=answer,
                answer_type="integer",
                difficulty=tag,
            )
        )

    total = 0
    pair = []
    facts = {}
    db = folder / f"generated-{stage}.db"
    if db.exists():
        raise FileExistsError(db)
    with closing(sqlite3.connect(db)) as conn:
        for i, label in enumerate(business):
            family = "s" + str(suffixes[i])
            items = ("stock_" if not stage else "listings_") + family
            reviews = ("votes_" if not stage else "feedback_") + family
            taxonomy = "paths_" + family
            product_id = "sku" if not stage else "ref_id"
            value = "price" if not stage else "prc"
            when = "event_time" if not stage else "ts"
            rating = "rating" if not stage else "rtg"
            boolcol = "verified" if not stage else "vrf"
            # Every stage has all three time encodings; suffix and label are independent.
            clock = ("s", "iso", "ms")[(i + stage) % 3]
            cents = (i + stage) % 2 == 0
            texts = (i + stage) % 3 != 1
            tier = rng.choice([0, 1, 2])
            price_type = "INTEGER" if cents else "REAL"
            v2 = value + "_v2"
            more = f", {v2} {price_type}" if stage else ""
            conn.execute(
                f"CREATE TABLE {items}({product_id} TEXT PRIMARY KEY, {value} {price_type}, {value}_usd REAL, main_cat TEXT, status TEXT, pack_ct INTEGER{more})"
            )
            conn.execute(
                f"""CREATE TABLE {reviews}(id INTEGER PRIMARY KEY, {product_id} TEXT, uid TEXT, {rating} INTEGER, {when} {"TEXT" if clock == "iso" else "INTEGER"}, {boolcol} {"TEXT" if texts else "INTEGER"}, FOREIGN KEY({product_id}) REFERENCES {items}({product_id}))"""
            )
            conn.execute(
                f"CREATE TABLE {taxonomy}({product_id} TEXT, cat_lvl INTEGER, cat_nm TEXT, FOREIGN KEY({product_id}) REFERENCES {items}({product_id}))"
            )
            threshold = rng.randrange(24, 78)
            year = rng.randrange(2018, 2025)
            min_votes = rng.randrange(2, 5)
            branch = rng.choice(TOPICS)
            population = {}
            events = []
            for j in range(rng.randint(101, 179)):
                sid = f"item-{j}"
                stale = rng.randint(350, 15000)
                current = stale + (rng.randint(-180, 1300) if stage else 0)
                if rng.random() < 0.12:
                    current = stale = None

                def encoded(n):
                    return (n if cents else n / 100) if n is not None else None

                display = (
                    stale / 100
                    if stale and stale < 8400 and rng.random() > 0.12
                    else None
                )
                facet = rng.choice([*GROUPS, "Mixed"])
                state = rng.choice(["active"] * 4 + ["archived"])
                pack = rng.randrange(1, 8)
                grouping = rng.choice(TOPICS)
                row = (sid, encoded(stale), display, facet, state, pack)
                if stage:
                    row += (encoded(current),)
                conn.execute(
                    f"INSERT INTO {items} VALUES({','.join('?' for _ in row)})", row
                )
                conn.executemany(
                    f"INSERT INTO {taxonomy} VALUES(?,?,?)",
                    [(sid, tier, label), (sid, tier + 1, grouping)],
                )
                count = rng.randrange(0, 8)
                distinct = set()
                for _ in range(count):
                    who = "user-" + str(rng.randrange(50))
                    distinct.add(who)
                    score = rng.randint(1, 5)
                    day = date(
                        rng.randint(2017, 2025), rng.randint(1, 12), rng.randint(1, 28)
                    )
                    good = rng.random() > 0.32
                    stored = ("true" if good else "false") if texts else int(good)
                    conn.execute(
                        f"INSERT INTO {reviews} VALUES(NULL,?,?,?,?,?)",
                        (sid, who, score, stamp(day, clock), stored),
                    )
                    events.append((sid, who, score, day, good))
                population[sid] = dict(
                    price=current,
                    state=state,
                    group=grouping,
                    facet=facet,
                    pack=pack,
                    count=count,
                    distinct=len(distinct),
                )
            prices = [p for p in population.values() if p["price"] is not None]
            rich = {
                sid
                for sid, p in population.items()
                if p["price"] is not None and p["price"] > threshold * 100
            }
            active = {sid for sid, p in population.items() if p["state"] == "active"}
            ask(
                "units",
                f"In the {label} dataset, how many active listings currently cost more than \u0024{threshold}? Count only known prices.",
                len(active & rich),
            )
            ask(
                "dates",
                f"How many distinct reviewers left a verified review during calendar year {year} in the {label} dataset, including archived listings?",
                len({who for _, who, _, d, ok in events if ok and d.year == year}),
            )
            ask(
                "scope",
                f"Among all {label} listings, count the listings whose main category field is literally '{label}' and whose pack count is at least {min_votes}. Include archived entries.",
                sum(
                    p["facet"] == label and p["pack"] >= min_votes
                    for p in population.values()
                ),
            )
            ask(
                "join",
                f"For {label}, how many distinct active listings in the '{branch}' subcategory have reviews by at least {min_votes} distinct users?",
                sum(
                    p["state"] == "active"
                    and p["group"] == branch
                    and p["distinct"] >= min_votes
                    for p in population.values()
                ),
            )
            ask(
                "absence",
                f"Within {label}, count archived listings with a known current price but no reviews.",
                sum(p["state"] == "archived" and p["count"] == 0 for p in prices),
            )
            ask(
                "grain",
                f"In {label}, count verified individual reviews rated 2 or lower of currently active listings with a known current price over \u0024{threshold}.",
                sum(
                    ok and sid in active and sid in rich and score <= 2
                    for sid, _, score, _, ok in events
                ),
            )
            total += sum(
                p["state"] == "active" and p["price"] is None
                for p in population.values()
            )
            pair.append(
                (label, sum(p["state"] == "archived" for p in population.values()))
            )
            facts[label] = dict(
                family=family, clock=clock, cents=cents, text=texts, root_level=tier
            )
        conn.commit()
        data_hash_material = list(conn.iterdump())
    ask(
        "union",
        "Across all three datasets together, how many active listings currently have no recorded price? Count each listing in each dataset separately.",
        total,
    )
    ask(
        "comparison",
        f"Take the absolute difference between the number of archived listings in {pair[0][0]} and the number of archived listings in {pair[1][0]}.",
        abs(pair[0][1] - pair[1][1]),
    )
    rng.shuffle(tasks)
    questions = folder / f"synthetic-{stage}.json"
    with questions.open("x") as f:
        json.dump(tasks, f)
    return db, questions, tasks, data_hash_material, facts
