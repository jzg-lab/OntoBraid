"""Local CL-Bench diagnostic. Never execute commands. Only emulate reading the current data room."""

import csv
import io
import json
import math
import re
import sys
from pathlib import Path
from statistics import median, mean
from collections import defaultdict

sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "breadth"))
from streams import Reader, Response, play
from src.tasks.sales_prediction.task import SalesPredictionTask

SUBMIT = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
FIELDS = ("furniture_name", "furniture_type", "furniture_price")


def read_catalog(text):
    return {str(r["furniture_id"]): [r[k] for k in FIELDS] for r in json.loads(text)}


COMPACT = tuple(
    (
        'python -c \'import json;print(json.dumps({str(r["furniture_id"]):[r[k] for k in '
        + repr(FIELDS).replace("'", '"')
        + '] for r in json.load(open("data/furniture.json"))[START::2]},separators=(",",":")))\''
    ).replace("START", str(i))
    for i in range(2)
)


class Files(SalesPredictionTask):
    """Only implement observable file I/O. Original scheduling, prompts, outcomes and scoring."""

    def _start_container(self):
        self.visible = {}

    def _write_file_to_container(self, path, content):
        assert path.startswith("/app/data/") and ".." not in path
        self.visible[path[5:]] = content

    def _execute(self, command):
        value = ""
        if command == "mkdir -p /app/data":
            self.visible.clear()
        elif command == SUBMIT:
            return dict(output="", submitted=True, returncode=0, exception_info=None)
        elif command in COMPACT:
            index = COMPACT.index(command)
            full = read_catalog(self.visible["data/furniture.json"])
            value = json.dumps(
                dict(list(full.items())[index::2]), separators=(",", ":")
            )
        elif command.startswith("cat ") and command[4:] in self.visible:
            value = self.visible[command[4:]]
        else:
            raise ValueError("unknown read")
        assert len(value) < 10000, len(value)
        return dict(output=value, returncode=0, exception_info=None)


def field(row, labels):
    (key,) = [k for k in labels.split() if k in row]
    return row[key]


def family(t):
    for c, pattern in (
        ("seating", "chair|sofa|stool|bench|recliner|loveseat"),
        ("storage", "cabinet|shelf|bookcase|sideboard|hutch|shelv"),
        ("office", "desk|office|workstation"),
        ("bedroom", "bed|dresser|nightstand|wardrobe|armoire"),
        ("tables", "table|dining"),
    ):
        if re.search(pattern, t, re.I):
            return c
    return t


def decode(catalog, location, file):
    (city,) = json.loads(location)
    place = city["locality"]
    products = json.loads(catalog)
    entries = []
    for r in csv.DictReader(io.StringIO(file)):
        pid = field(r, "product_id item_code furniture_id")
        item = products[pid][0]
        year = int(field(r, "sale_year txn_year year"))
        units = int(field(r, "quantity units_sold items_sold"))
        entries.append([place, item, year, units])
    return entries, {
        label: (family(kind), float(price)) for label, kind, price in products.values()
    }


def forecast(targets, sales, products, trend):
    data = defaultdict(dict)
    for city, name, year, n in sales:
        if year in data[city, name]:
            assert data[city, name][year] == n
        data[city, name][year] = n
    assert max(y for _, _, y, _ in sales) < min(y for _, _, y in targets)
    by_group = defaultdict(list)
    for (city, name), vals in data.items():
        group = products[name][0]
        for y in vals:
            if y - 1 in vals:
                by_group[group].append(math.log((vals[y] + 2) / (vals[y - 1] + 2)))
    out = []
    for city, name, year in targets:
        group, price = products[name]
        history = data.get((city, name), {})
        rates = by_group[group]
        rate = (
            max(-0.09, min(0.13, median(rates) * len(rates) / (5 + len(rates))))
            if trend and rates
            else 0
        )
        if history:
            points = sorted(history)[-5:]
            v = mean(history[t] * math.exp(rate * (year - t)) for t in points)
        else:
            neighbors = []
            for (place, item), vals in data.items():
                group2, p2 = products[item]
                rank = (
                    abs(math.log(price / p2))
                    + 1.8 * (group2 != group)
                    + 0.25 * (place != city)
                )
                neighbors.append((rank, mean(vals.values())))
            v = median(n for d, n in sorted(neighbors)[:7])
        out.append(dict(locality=city, furniture_name=name, year=year, items_sold=v))
    return out


class Seller(Reader):
    def predict(self, goals, known, catalog):
        return forecast(goals, known, catalog, self.mode == "shared")

    def respond(self, query):
        if "predictions" in query.response_schema.model_fields:
            goals = [
                (c, n, int(y))
                for c, n, y in re.findall(
                    r"^- (.+?) / (.+?) / (\d{4})$", query.prompt, re.M
                )
            ]
            assert len(goals) == 75 == len(set(goals))
            obs, catalog = decode(
                json.dumps(json.loads(self.files[0]) | json.loads(self.files[1])),
                *self.files[2:],
            )
            if self.mode != "only":
                obs += self.feedback
            batches = self.history("sales", obs)
            known = [record for batch in batches for record in batch]
            return Response(
                action=query.response_schema(
                    predictions=self.predict(goals, known, catalog)
                )
            )
        if query.metadata["step"] == 0:
            self.files = []
            self.feedback = []
            text = query.prompt
            (csvfile,) = re.findall(r"`(data/[^\n`]+\.csv)`", text)
            self.todo = [*COMPACT, "cat data/locations.json", "cat " + csvfile, SUBMIT]
            match = re.search(r"`{3}json\s*(\{.*?\})\s*`{3}", text, re.S)
            if match:
                past = json.loads(match[1])
                self.feedback = [
                    [
                        r["locality"],
                        r["furniture_name"],
                        past["feedback_year"],
                        r["actual"],
                    ]
                    for r in past["entries"]
                ]
                assert len(self.feedback) == 15
            else:
                assert "Previous round feedback" not in text
        return Response(
            action=query.response_schema(
                command=self.todo.pop(0),
                thought="Read visible sales data and submit forecast.",
            )
        )

    def observe(self, observation, next_query=None):
        output = re.search(r"<output>\s*(.*?)\s*</output>", observation.content, re.S)
        if output:
            self.files.append(output[1])


if __name__ == "__main__":
    for m in ["only", "recent", "history", "shared"]:
        Seller.mode = m
        play(
            Files,
            Seller,
            "sales_prediction",
            m in ("history", "shared"),
            12,
            "retail-" + m,
        )
