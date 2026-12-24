"""Forecast matched series from observations already delivered to a CL-Bench agent."""

import math
from collections import defaultdict
from statistics import mean
from sales import Seller, Files, forecast, play

# isort: split
from lists import ListHistory


def rates(data, products, mode):
    def key(city, name):
        if mode == "global":
            return 0
        if mode == "family":
            return products[name][0]
        if mode == "local":
            return city, name
        return name

    pairs = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    for (city, name), obs in data.items():
        for y in obs:
            if y - 1 not in obs:
                continue
            acc = pairs[key(city, name)][y]
            acc[0] += obs[y - 1]
            acc[1] += obs[y]

    def estimate(city, name):
        points = pairs[key(city, name)]
        if not points:
            return 0
        diffs = [
            math.log((b + 0.5) / (a + 0.5)) for _, (a, b) in sorted(points.items())
        ]
        return max(-0.45, min(0.45, mean(diffs)))

    return estimate


def project(goals, known, catalog, mode):
    data = defaultdict(dict)
    assert max(y for c, n, y, v in known) < min(y for c, n, y in goals)
    for city, name, year, n in known:
        if year in data[city, name]:
            assert data[city, name][year] == n
        data[city, name][year] = n
    base = forecast(goals, known, catalog, False)
    estimate = rates(data, catalog, mode)
    for row, (city, name, year) in zip(base, goals, strict=True):
        obs = data.get((city, name))
        if not obs:
            continue
        rate = estimate(city, name)
        first = -3 if mode == "smooth" else -1
        values = [obs[t] * math.exp(rate * (year - t)) for t in sorted(obs)[first:]]
        row["items_sold"] = mean(values)
    return base


class Aligned(Seller):
    def predict(self, goals, known, catalog):
        return project(goals, known, catalog, self.mode)


class Plain(ListHistory, Aligned):
    mode = "smooth"


if __name__ == "__main__":
    for policy in ("global", "family", "local", "product", "smooth"):
        Aligned.mode = policy
        play(Files, Aligned, "sales_prediction", True, 12, "growth-" + policy)
    play(Files, Plain, "sales_prediction", True, 12, "growth-list")
