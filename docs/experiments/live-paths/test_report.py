"""Offline corruption tests. No network, external libraries, live database or model."""

import copy
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import report
from intent_cases import cases

ROOT = report.HERE / "results"


def mutate(root, key, rows):
    (root / (key + ".jsonl.gz")).write_bytes(
        gzip.compress(("\n".join(map(json.dumps, rows)) + "\n").encode(), mtime=0)
    )


class OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = json.loads((ROOT / "protocol.json").read_text())

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def copy(self, *files):
        for name in files:
            (self.root / name).write_bytes((ROOT / name).read_bytes())

    def test_hash_and_inventory(self):
        self.copy("example.jsonl")
        one = next(
            line
            for line in (ROOT / "SHA256SUMS").read_text().splitlines()
            if line.endswith("  example.jsonl")
        )
        (self.root / "SHA256SUMS").write_text(one + "\n")
        report.verify_manifest(self.root)
        (self.root / "unexpected").write_text("extra")
        with self.assertRaisesRegex(ValueError, "untracked"):
            report.verify_manifest(self.root)
        (self.root / "example.jsonl").write_text("incomplete")
        with self.assertRaisesRegex(ValueError, "example"):
            report.verify_manifest(self.root)

    def test_duplicate_and_lost_questions(self):
        rows = report.load(ROOT, "questions")
        mutate(self.root, "questions", [rows[0], rows[0]])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            report.table(self.root, "questions")
        self.copy(
            *[n + ".jsonl.gz" for n in ("residual", "recheck", "walks", "ordered")]
        )
        mutate(self.root, "questions", rows[1:])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            report.questions(self.root, self.protocol)

    def test_no_regrading_during_repeat(self):
        self.copy(
            *[n + ".jsonl.gz" for n in ("residual", "questions", "walks", "ordered")]
        )
        repeat = report.load(ROOT, "recheck")
        repeat[0]["out"]["loose"]["hit"] ^= 1
        mutate(self.root, "recheck", repeat)
        with self.assertRaisesRegex(ValueError, "independent rerun"):
            report.questions(self.root, self.protocol)

    def test_no_relabeling_deferred_as_correct(self):
        self.copy(
            *[n + ".jsonl.gz" for n in ("residual", "questions", "walks", "recheck")]
        )
        rows = report.load(ROOT, "ordered")
        next(x for x in rows if x["request"])["hit"] ^= 1
        mutate(self.root, "ordered", rows)
        with self.assertRaisesRegex(ValueError, "ordered fallback"):
            report.questions(self.root, self.protocol)

    def test_host_drift(self):
        for key in ("profile", "model", "order", "questions", "environment"):
            p = copy.deepcopy(self.protocol)
            p["host"]["runs"]["currentpaths"][key] = None
            with self.assertRaisesRegex(ValueError, "host changed"):
                report.host(ROOT, p)

    def test_host_gate_cannot_be_silently_removed(self):
        p = copy.deepcopy(self.protocol)
        p["host"]["comparison"]["gate"] = 0
        with self.assertRaisesRegex(ValueError, "risk gate"):
            report.host(ROOT, p)

    def test_agreement_does_not_replace_receipts(self):
        rows = report.load(ROOT, "host")
        rows[-1]["currentpaths"]["tokens"] += 1
        mutate(self.root, "host", rows)
        with self.assertRaisesRegex(ValueError, "host total"):
            report.host(self.root, self.protocol)

    def test_partial_publication(self):
        self.copy("project.jsonl.gz")
        rows = report.load(ROOT, "published")
        rows[1]["sync"]["operations"] -= 1
        mutate(self.root, "published", rows)
        with self.assertRaisesRegex(ValueError, "reviewed delta"):
            report.project(self.root)

    def test_closure(self):
        rows = report.load(ROOT, "topology")
        rows[0]["blocked"] += 1000
        mutate(self.root, "topology", rows)
        with self.assertRaisesRegex(ValueError, "scope"):
            report.topology(self.root)

    def test_matching_inventory(self):
        rows = report.table(ROOT, "meaning")
        for i in range(16):
            for example in cases(i):
                self.assertEqual(
                    rows[f"{i}.{example.family}"]["single"],
                    example.expected is not None,
                )
        report.semantic(ROOT)

    def test_negative_change_is_visible(self):
        sample = [
            {"question": k, "out": {"before": {"hit": i}, "after": {"hit": 1 - i}}}
            for i, k in enumerate(("a", "b"))
        ]
        effect = report.compare(sample, "before", "after", "hit")
        self.assertEqual(
            (effect["gained"], effect["lost"], effect["delta_pct"]), (1, 1, 0)
        )


if __name__ == "__main__":
    unittest.main()
