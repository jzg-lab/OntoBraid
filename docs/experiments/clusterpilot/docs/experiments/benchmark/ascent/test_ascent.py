"""Offline invariants for the released experiments. Deliberately tamper with copies only."""

import copy
from pathlib import Path
import tempfile
import unittest

from agreement import compare, signal
from scoreboard import (
    HERE,
    OLD,
    TARGET,
    check_run,
    difference,
    metrics,
    p,
    seal,
    verify,
)


class ArchiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = HERE / "round4"
        cls.spec = p.read(d / "protocol.json")["plan"]["arms"][0]
        cls.reference = p.read(OLD / "official02/graph-0.json.gz")["rows"]
        cls.proof = p.read(d / "readback.json")["checked-0"]
        cls.trial = p.read(d / "checked-0.json.gz")

    def setUp(self):
        self.run = copy.deepcopy(self.trial)
        self.rows = self.run["rows"]
        self.archive = copy.deepcopy(self.proof)

    def verify_run(self):
        return check_run(self.run, self.spec, 0, self.reference, self.archive, {})

    def test_in_order(self):
        self.assertEqual(len(self.verify_run()), 40)

    def test_repeated_memory(self):
        row = next(r for r in self.rows if len(r["hits"]) >= 2)
        row["hits"][1] = row["hits"][0]
        with self.assertRaisesRegex(ValueError, "invalid recall"):
            self.verify_run()

    def test_future_memory(self):
        row = next(r for r in self.rows if r["hits"])
        row["hits"][0] = row["n"] + 1
        with self.assertRaisesRegex(ValueError, "invalid recall"):
            self.verify_run()

    def test_stale_memory(self):
        row = next(r for r in self.rows[21:] if r["hits"])
        row["hits"][0] = next(r["n"] for r in self.rows[:20] if r["correct"])
        with self.assertRaisesRegex(ValueError, "invalid recall"):
            self.verify_run()

    def test_remembered_failure(self):
        failure = next(r for r in self.rows if not r["correct"])
        row = next(
            r
            for r in self.rows[failure["n"] :]
            if r["hits"] and r["epoch"] == failure["epoch"]
        )
        row["hits"][0] = failure["n"]
        with self.assertRaisesRegex(ValueError, "invalid recall"):
            self.verify_run()

    def test_dropped_query(self):
        self.rows[1]["queries"].pop()
        with self.assertRaisesRegex(ValueError, "accounting"):
            self.verify_run()

    def test_different_score(self):
        row = next(r for r in self.rows if r["correct"])
        row["reward"] = 1.0
        with self.assertRaisesRegex(ValueError, "runner score"):
            self.verify_run()

    def test_wrong_model(self):
        self.rows[0]["turns"][0]["model"] = 2
        with self.assertRaisesRegex(ValueError, "model configuration"):
            self.verify_run()

    def test_unchecked_query(self):
        self.rows[1]["checks"] = []
        with self.assertRaisesRegex(ValueError, "unchecked"):
            self.verify_run()

    def test_out_of_order(self):
        self.rows[8], self.rows[9] = self.rows[9], self.rows[8]
        with self.assertRaisesRegex(ValueError, "official order"):
            self.verify_run()

    def test_no_graph_review(self):
        self.rows[1]["graph"]["reviewed"] = False
        with self.assertRaisesRegex(ValueError, "graph review"):
            self.verify_run()

    def test_missing_replay(self):
        self.archive["matched_submissions"] -= 1
        with self.assertRaisesRegex(ValueError, "submission replay"):
            self.verify_run()

    def test_release_seal(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            f = folder / "run.json.gz"
            p.write(f, self.trial)
            initial = seal(folder)
            self.assertEqual(p.read(f), self.trial)
            f.write_bytes(f.read_bytes() + b" ")
            self.assertNotEqual(seal(folder), initial)

    def test_public_reference(self):
        doc = p.read(TARGET)
        self.assertEqual(verify(doc)["correct"], 126)
        doc["systems"][0]["runs"][0]["positions"][0][0] ^= 1
        with self.assertRaisesRegex(ValueError, "rollup"):
            verify(doc)

    def test_score_precision(self):
        score = metrics([[1, 1], [1, 15], [0, 2]])
        self.assertEqual((score["correct"], score["successful_queries"]), (2, 16))
        self.assertEqual(score["trace"], 0.9333)
        self.assertAlmostEqual(score["score"], 14 / 15)
        pair = difference([[1, 1]] * 200, [[1, 2]] * 200)
        self.assertEqual(pair["saved_on_common"], 200)
        self.assertAlmostEqual(pair["delta"], 40 / 15, places=5)
        self.assertAlmostEqual(pair["exclusive"], 0)

    def test_incomplete_is_not_agreement(self):
        blank = dict(automatic=False, submitted=p.fingerprint(""))
        self.assertEqual(signal([blank, blank]), "incomplete")

    def test_agreement_does_not_read_labels(self):
        item = dict(automatic=True, submitted="a", queries=[dict(sql="x")])
        self.assertEqual(signal([item, item]), "same_value_same_sql")
        other = dict(item, queries=[dict(sql="y")])
        self.assertEqual(signal([item, other]), "same_value_different_sql")
        self.assertEqual(signal([item, other, dict(item, submitted="b")]), "different")

    def test_same_mistake_counts(self):
        r = next(x for x in self.rows if x["automatic"] and not x["correct"])
        key = (0, r["n"])
        stats = compare({key: r}, {key: r})
        self.assertEqual((stats["equal"], stats["equal_wrong"]), (1, 1))
        with self.assertRaisesRegex(ValueError, "different task"):
            compare({key: r}, {key: dict(r, qid=-1)})
        with self.assertRaisesRegex(ValueError, "different grade"):
            compare({key: r}, {key: dict(r, correct=True)})

    def test_alternate_accepted_formats_can_disagree(self):
        r = next(x for x in self.rows if x["correct"])
        key = (0, r["n"])
        stats = compare({key: r}, {key: dict(r, submitted="different formatting")})
        self.assertEqual(stats["different_all_correct"], 1)


if __name__ == "__main__":
    unittest.main()
