"""Offline corruption tests. No network, external libraries, live database or model."""

import copy
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import articles
import hints
import maintenance
import reading_report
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

    def test_development_official_totals(self):
        self.copy("validation.jsonl.gz")
        record = json.loads((ROOT / "validation.json").read_text())
        record["metrics"]["linked"]["selected"]["joint_f1"] += 0.000001
        (self.root / "validation.json").write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "joint_f1 upstream"):
            articles.verify_development(self.root)

    def test_display_aggregates_use_raw_scores(self):
        rows = articles.verify_all(ROOT)
        original = json.loads((ROOT / "pairs.json").read_text())["metrics"]
        data = articles.summary(rows, articles.RANK)
        for name in articles.RANK:
            for field in ("f1", "sp_f1", "joint_f1"):
                self.assertAlmostEqual(
                    data[name][field], 100 * original[name]["selected"][field], places=9
                )
                self.assertEqual(
                    f"{data[name][field]:.2f}",
                    f"{100 * original[name]['selected'][field]:.2f}",
                )

    def test_paired_questions_cannot_be_swapped(self):
        rows = report.table(ROOT, "validation")
        rows["0"]["question"], rows["1"]["question"] = (
            rows["1"]["question"],
            rows["0"]["question"],
        )
        with self.assertRaisesRegex(ValueError, "paired question"):
            articles.verify_trial(ROOT, "pairs", articles.RANK, rows)

    def test_support_has_to_use_same_answer(self):
        rows = report.table(ROOT, "pairs")
        rows["0"]["out"]["connected"]["response"] = "substituted"
        with self.assertRaisesRegex(ValueError, "response changed"):
            articles.verify_trial(ROOT, "support-first", articles.CITE, rows)

    def test_no_path_can_change_after_upkeep(self):
        plan = report.load(ROOT, "upkeep")[1]
        ref = report.table(ROOT, "walks")
        maintenance.check_plan(plan, ref, 0, "local")
        plan["rows"][100]["digest"] = "substituted"
        with self.assertRaisesRegex(ValueError, "changed path"):
            maintenance.check_plan(plan, ref, 0, "local")

    def test_no_immediate_write_in_delayed_group(self):
        plan = report.load(ROOT, "batches")[1]
        ref = report.table(ROOT, "walks")
        maintenance.check_plan(plan, ref, 0, "batch8")
        plan["rows"][0]["edits"] = 1
        with self.assertRaisesRegex(ValueError, "unscheduled commit"):
            maintenance.check_plan(plan, ref, 0, "batch8")

    def test_selected_project_is_not_a_fallback(self):
        runs = report.load(ROOT, "named")
        runs[0]["out"]["unrelated"]["devices"] = [21]
        with self.assertRaisesRegex(ValueError, "hint mismatch"):
            hints.audit(runs, True)

    def test_exposure_cannot_leak_annotated_titles(self):
        earlier = list(report.table(ROOT, "pairs").values())
        items = report.load(ROOT, "novelty")
        item = next(x for x in items if x["all_new"])
        item["known"] = 1
        mutate(self.root, "novelty", items)
        with self.assertRaisesRegex(ValueError, "title counts"):
            articles.exposure(self.root, earlier)

    def test_no_success_when_both_starts_are_missing(self):
        earlier = list(report.table(ROOT, "pairs").values())
        items = report.load(ROOT, "starts")
        item = next(x for x in items if x["first"] > 1)
        item["hit"]["1"] = True
        mutate(self.root, "starts", items)
        with self.assertRaisesRegex(ValueError, "impossible pair"):
            articles.start_counts(self.root, earlier)

    def test_distinct_held_out_questions(self):
        self.copy("reading.json", "passages.jsonl.gz")
        rows = report.load(ROOT, "reading")
        rows[0]["question"] = "different"
        mutate(self.root, "reading", rows)
        with self.assertRaisesRegex(ValueError, "held-out selection"):
            reading_report.reading(self.root)

    def test_references_cannot_be_used_to_replace_answer(self):
        rows = report.load(ROOT, "reading")
        rows[1]["out"]["connected"]["response"] = "different"
        with self.assertRaisesRegex(ValueError, "answer changed"):
            reading_report.pointers(ROOT, rows, True)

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
