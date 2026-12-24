"""Offline solver checks for the pinned CL-Bench environment. Never call a model."""

from pathlib import Path
import sys
import unittest

SCHEMA = """CREATE TABLE office_4(sku TEXT PRIMARY KEY, price INTEGER, price_usd REAL, main_cat TEXT);
CREATE TABLE tree_4(sku TEXT, cat_nm TEXT, cat_lvl INTEGER, FOREIGN KEY(sku) REFERENCES office_4(sku));
CREATE TABLE office_6(sku TEXT PRIMARY KEY, ts INTEGER, main_cat TEXT);
CREATE TABLE tree_6(sku TEXT, cat_nm TEXT, cat_lvl INTEGER, FOREIGN KEY(sku) REFERENCES office_6(sku));
Observed formats
tree_4 — cat_nm: Teal,Pale; cat_lvl: 0..4
tree_6 — cat_nm: Blue,Pale; cat_lvl: 0..4"""
BRIEF = "There are categories: Blue and Teal."


class SolverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (Path.cwd() / "src/tasks/database_exploration/task.py").is_file():
            raise unittest.SkipTest(
                "Run test_solver.py with the path to the private CL-Bench workspace."
            )

    def test_scope_inferred_from_observation(self):
        from scope import project

        sample, selected, mapping = project(SCHEMA, "Teal items", BRIEF)
        self.assertEqual(mapping["teal"], ["office_4", "tree_4"])
        self.assertEqual(selected, ["teal"])
        self.assertNotIn("main_cat", sample)
        self.assertNotIn("office_6", sample)
        changed = (
            SCHEMA.replace("Blue", "V")
            .replace("Teal", "Blue")
            .replace("V,Pale", "Teal,Pale")
        )
        _, _, mapping = project(changed, "Teal items", BRIEF)
        self.assertEqual(mapping["teal"], ["office_6", "tree_6"])

    def test_ambiguous_catalog_does_not_hide_data(self):
        from scope import project

        unknown = SCHEMA.replace("Blue", "Purple").replace("Teal", "Purple")
        self.assertEqual(project(unknown, "Teal items", BRIEF), (unknown, [], {}))
        tied = SCHEMA.replace("Blue", "Teal")
        self.assertEqual(project(tied, "Teal items", BRIEF), (tied, [], {}))

    def test_no_explicit_scope_or_repair(self):
        from scope import project

        for text, expand in [
            ("How many?", False),
            ("Teal items", True),
            ("Blue and Teal together", False),
        ]:
            sample, selected, _ = project(SCHEMA, text, BRIEF, expand=expand)
            self.assertEqual(set(selected), {"teal", "blue"})
            self.assertIn("office_4", sample)
            self.assertIn("office_6", sample)
        self.assertIn("main_cat", project(SCHEMA, "Teal by main category", BRIEF)[0])

    def test_compile_only(self):
        from checked import inspect

        for query, outcome in [
            ("SELECT count(*) FROM office_4", "ok"),
            ("SELECT sum(wrong) FROM office_4", "invalid"),
            ("SELECT price FROM imaginary", "invalid"),
            ("SELECT 3 AS total", "constant"),
            ("SELECT 3 AS total FROM office_4 LIMIT 1", "constant"),
            (
                "WITH sample AS (SELECT price FROM office_4) SELECT 1 AS answer",
                "constant",
            ),
            ("SELECT max(price) FROM office_4; SELECT 0", "guard"),
            ("DELETE FROM office_6", "guard"),
        ]:
            with self.subTest(query=query):
                self.assertEqual(inspect(SCHEMA, query)[0], outcome)

    def test_evidence_can_reverse_a_type_heuristic(self):
        from guide import instructions

        cols = {"office_4": dict(price="INTEGER", price_usd="REAL")}
        note = instructions(cols, {}, {"office_4.units": [90, 75, 75, 0]})
        self.assertIn("price/100", note)
        note = instructions(cols, {}, {"office_4.units": [90, 75, 0, 75]})
        self.assertNotIn("price/100", note)

    def test_compact_notes_depend_on_presence(self):
        from field_notes import notes

        tables = {"office_4": dict(price="INTEGER", price_usd="REAL")}
        self.assertFalse(notes(tables, {}, {}))
        text = notes(tables, {"office_4": "price: 0..23 mean 5 (20/22 present)"}, {})
        self.assertIn("missing", text)

    def test_submits_only_one_value(self):
        from agent import scalar

        self.assertEqual(scalar("value\n-----\n0"), "0")
        for result in [
            "value\n----\nNULL",
            "value\n----\n1\n2",
            "a | b\n--+--\n3 | 4",
            "ERROR: deadline",
        ]:
            self.assertIsNone(scalar(result))

    def test_strict_scope_vote(self):
        from anchored import match

        measured = {"tree_4.roots": [90, 60, 30], "tree_6.roots": [90, 2, 88]}
        self.assertEqual(
            match(SCHEMA, measured, ["teal", "blue"]), {"blue": ["office_6", "tree_6"]}
        )
        measured["tree_4.roots"] = [90, 3, 87]
        self.assertEqual(match(SCHEMA, measured, ["teal", "blue"]), {})
        measured["tree_4.roots"] = [90, 86, 2]
        self.assertEqual(len(match(SCHEMA, measured, ["teal", "blue"])), 2)

    def test_truncated_measurement_does_not_narrow(self):
        from anchored import enrich
        from calibrate import MARK

        small = 'measurement\n---\n["tree_4.roots",[90,78,2]]'
        self.assertIn(MARK, enrich(SCHEMA, small))
        self.assertEqual(enrich(SCHEMA, small.ljust(1800)), SCHEMA)
        self.assertEqual(enrich(SCHEMA, small + '\n["tree_4.roots",[90,2,78]]'), SCHEMA)

    def test_conflicting_projection_keeps_explicit_attribute(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import consistent

        source = SCHEMA.replace("main_cat TEXT", "main_cat TEXT, status TEXT")
        focus = SimpleNamespace(
            row=dict(sample_agreement=False, supported=len(consistent.LABELS)),
            question="Count listings",
            errors=[],
        )
        with patch.object(consistent, "measured", return_value=source):
            self.assertNotIn("main_cat", consistent.context(focus))
            focus.question = "Count listings by main category"
            self.assertIn("main_cat", consistent.context(focus))
            focus.question = "Count listings"
            focus.errors = ["prior rejection"]
            self.assertIn("main_cat", consistent.context(focus))
            focus.row["sample_agreement"] = True
            self.assertEqual(consistent.context(focus), source)


if __name__ == "__main__":
    from trial import setup

    root = Path(sys.argv.pop(1)).resolve()
    setup(root)
    unittest.main()
