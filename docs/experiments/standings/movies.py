"""Movie associations from public demonstration dialogues only. No answer catalogue at prediction time."""

import json
import re
import sys
from collections import Counter, defaultdict

import numpy as np
from documents import MiniLM, Pair, W, choose, data, digest

# Years delimit references in this public feed. Keep the same name across years,
# as the upstream scoring function removes the year.
FILM = re.compile(
    r"\b((?:[A-Z0-9][\w’'.!&:-]* (?:of |the |and |a |to |in |on |for |& |at |with |from |an |de |vs\. )?){1,9})\(\d{4}\)"
)
PREFIX = re.compile(
    r"^(?:(?:I|You|Try|Yes|Yeah|Maybe|Well|Ok|Okay|Also|Oh|Great|Nice|Hey|Definitely|Cool|Like) )+"
)
ARMS = ("popular", "neighbors", "semantic", "network", "combined")


def titles(text):
    return {s for t in FILM.findall(text) if (s := PREFIX.sub("", t.strip())).strip()}


def answers(text):
    return titles(
        "\n".join(
            t.removeprefix("System:")
            for t in text.splitlines()
            if t.startswith("System:")
        )
    )


def relative(counts):
    peak = max(counts.values(), default=0)
    return Counter({k: v / peak for k, v in counts.items()}) if peak else Counter()


def generate():
    rust = Pair()
    model = MiniLM(W)
    cases = 0
    with (W / "movies.private").open("x") as f:
        for name, source, raw, qs in data("Test_Time_Learning"):
            if not source.startswith("recsys"):
                continue
            docs = re.split(r"Dialogue \d+:", raw)[1:]
            n = len(docs)
            assert n == len(set(docs)) == 8928
            reply = [answers(s) for s in docs]
            neighbors = defaultdict(Counter)
            prior, degree = Counter(), Counter()
            for t, offer in zip(docs, reply, strict=True):
                node = titles(t)
                degree.update(sorted(node))
                prior.update(sorted(offer))
                for a in sorted(node):
                    neighbors[a].update(sorted(offer - {a}))
            lex = rust.rank(docs, qs, 100)
            vectors = np.array([model.embed(s) for s in docs], dtype=np.float32)
            sem = np.array([model.embed(q) for q in qs], dtype=np.float32) @ vectors.T
            baseline = choose(rust, raw, qs, source)

            def aggregate(loc):
                sums = Counter()
                for pos, d in enumerate(loc):
                    for title in sorted(reply[d]):
                        sums[title] += (4 + pos) ** (-0.8)
                return sums

            print(
                "dialogs",
                n,
                "titles",
                len(degree),
                "observed links",
                sum(map(len, neighbors.values())),
                flush=True,
            )
            for j, (q, prev) in enumerate(zip(qs, baseline, strict=True)):
                observed = titles(q)
                net = Counter()
                for a in sorted(observed):
                    for b, w in neighbors.get(a, {}).items():
                        net[b] += w / ((degree[a] + 3) ** 0.6 * (degree[b] + 8) ** 0.22)
                ranks = {
                    "popular": prior,
                    "neighbors": aggregate(lex[j][1]),
                    "semantic": aggregate(np.argsort(-sem[j], kind="stable")[:100]),
                    "network": net,
                }
                # Equal vote per source of evidence. Weaker global prior on rare queries.
                used = q.casefold()
                scaled = {}
                for arm, v in ranks.items():
                    scaled[arm] = relative(
                        {k: s for k, s in v.items() if k.casefold() not in used}
                    )
                mixture = Counter()
                for a in ["neighbors", "semantic", "network"]:
                    mixture.update(scaled[a])
                mixture.update({k: 0.12 * s for k, s in scaled["popular"].items()})
                scaled["combined"] = mixture
                out = {"local": prev[1]}
                sizes = {}
                for a in ARMS:
                    choices = [k for k, v in scaled[a].most_common(20)]
                    sizes[a] = len(choices)
                    out[a] = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(choices))
                print(
                    json.dumps(
                        dict(
                            key=f"{name}.{j}",
                            question=digest(q),
                            labels=len(observed),
                            sizes=sizes,
                            out=out,
                        )
                    ),
                    file=f,
                )
                cases += 1
    rust.close()
    assert cases == 200


def grade():
    from measure import archive, byid, previous, scores

    experiments = byid(W / "movies.private")
    old = byid(previous("breadth", "mab-grade"))
    assert len(experiments) == 200
    score = scores("Test_Time_Learning")
    rows = []
    for key, r in experiments.items():
        out = {}
        for arm, text in r["out"].items():
            if arm == "local":
                assert digest(text) == old[key]["response"]
                v = old[key]["score"]
            elif text:
                group, h, v = score(key, text, "recsys_recall@5")
                assert group == "recsys_redial_full" and h == r["question"]
            else:
                # The upstream fuzzy matcher could map a blank to a real movie.
                # No offers is zero coverage, never a free guess.
                assert r["sizes"][arm] == 0
                v = 0.0
            out[arm] = dict(hit=v, response=digest(text))
        rows.append(
            dict(
                key=key,
                question=r["question"],
                labels=r["labels"],
                sizes=r["sizes"],
                out=out,
            )
        )
        if len(rows) % 20 == 0:
            print(len(rows), "scored", flush=True)
    archive("movies", rows)
    for a in rows[0]["out"]:
        print(a, sum(r["out"][a]["hit"] for r in rows) / len(rows))


if __name__ == "__main__":
    {"generate": generate, "grade": grade}[sys.argv[1]]()
