"""Two lexical queries, original weights, deterministic and index-free of answers."""

import collections, math
from lab import prompt, source, W, write, digest
from facts import current, parse_log
from shared import words, WORD


class Lexical:
    def __init__(self, facts):
        self.facts = facts
        self.by_id = {x.serial: x for x in facts}
        self.idx = collections.defaultdict(list)
        lens = [len(WORD.findall(x.text.lower())) for x in facts]
        avg = max(1, sum(lens) / len(facts))
        for f, n in zip(facts, lens, strict=True):
            for w, tf in collections.Counter(words(f.text)).items():
                self.idx[w].append(
                    (f.serial, tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * n / avg)))
                )

    def order(self, q, k):
        scores = collections.defaultdict(float)
        for word in dict.fromkeys(words(q)):
            li = self.idx.get(word, [])
            weight = math.log((len(self.facts) + 1) / (len(li) + 0.5))
            for serial, tf in li:
                scores[serial] += weight * tf
        return sorted(scores, key=lambda i: (scores[i], i), reverse=True)[:k]

    def rank(self, q, k=32):
        first = self.order(q, k)
        follow = (
            q + " " + " ".join(self.by_id[i].text.partition(". ")[2] for i in first[:2])
        )
        second = self.order(follow, k)
        both = []
        for i in range(k):
            both.extend(first[i : i + 1])
            both.extend(second[i : i + 1])
        ans = list(dict.fromkeys(both))[:k]
        if len(ans) < k:
            ans = list(dict.fromkeys(ans + list(self.by_id)[-k:][::-1]))[:k]
        return ans


def make_job(arm, group, j, q, by_id, selection):
    ids = sorted(selection[:8])
    text = prompt(q, [by_id[n] for n in ids])
    return dict(key=f"{group}.{j}", arm=arm, prompt=text, request=digest(text), ids=ids)


def main():
    data = source()
    for label, view in [("history", lambda f: f), ("current", current)]:
        records = []
        for i, r in enumerate(data):
            log = parse_log(r["context"])
            idx = Lexical(view(log))
            for j, q in enumerate(r["questions"]):
                records.append(make_job(label, i, j, q, idx.by_id, idx.rank(q)))
        write(W / (label + ".jobs"), records)
        print(label, len(records), min(len(x["ids"]) for x in records), flush=True)


if __name__ == "__main__":
    main()
