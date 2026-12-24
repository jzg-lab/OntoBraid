"""Offline tests. Mutations are confined to parsed copies of an archive."""

from copy import deepcopy
import unittest
from audit import HERE, ARMS, p, check_run, compute, seal

FOLDER = HERE / "official02"


class Contract(unittest.TestCase):
    def test_sealed_results(self):
        self.assertEqual(seal(FOLDER), (FOLDER / "evidence.sha256").read_text())
        self.assertEqual(compute(FOLDER), p.read(FOLDER / "results.json"))

    def test_boundary(self):
        run = p.read(FOLDER / "graph-0.json.gz")
        check_run(run, "graph", 0, {})
        for field, value in [
            ("epoch", 1),
            ("hits", [20]),
            ("notice", False),
            ("cold", False),
        ]:
            with self.subTest(field=field):
                damaged = deepcopy(run)
                damaged["rows"][20][field] = value
                with self.assertRaises(ValueError):
                    check_run(damaged, "graph", 0, {})

    def test_no_future_example_or_warning(self):
        for arm, field in [("graph", "hits"), ("review", "warnings")]:
            with self.subTest(arm=arm):
                changed = p.read(FOLDER / f"{arm}-0.json.gz")
                changed["rows"][2][field] = [4]
                with self.assertRaises(ValueError):
                    check_run(changed, arm, 0, {})

    def test_reward_and_queries(self):
        for arm in ARMS:
            with self.subTest(arm=arm):
                run = p.read(FOLDER / f"{arm}-0.json.gz")
                wrong = deepcopy(run)
                wrong["rows"][0]["reward"] += 0.1
                wrong["score"] += 0.1 / 40
                with self.assertRaisesRegex(ValueError, "reward"):
                    check_run(wrong, arm, 0, {})
                run["queries"] -= 1
                with self.assertRaisesRegex(ValueError, "tool accounting"):
                    check_run(run, arm, 0, {})


if __name__ == "__main__":
    unittest.main()
