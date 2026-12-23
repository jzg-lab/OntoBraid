"""Small local invariants. No data downloads, model or operational services."""

import copy, json, os, tempfile, unittest

os.environ.setdefault("BENCH_ROOT", tempfile.gettempdir())
from facts import parse_log, current, Anchors
from lab import BREADTH
from temporal import Event, Timeline
from validity import UNKNOWN, YES, effective
from strict import strict_review
from replay_gate import selection, validate_cases
from safeguards import read
from handoff_gate import Request, Evidence, may_attempt
from dataclasses import replace
from walk import order
from pathlib import Path
from report import Results
from compare import verify
from database_flat import ListMemory
from timing import filtered_path


class Semantics(unittest.TestCase):
    def test_revision(self):
        facts = parse_log(
            "8. Red is married to White.\n2. Red is married to Blue.\n5. Red is a citizen of Gold.\n3. Unclassified."
        )
        self.assertEqual([x.serial for x in current(facts)], [3, 5, 8])
        self.assertEqual([x.serial for x in current(facts, 6)], [2, 3, 5])
        self.assertEqual(4, len(facts))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            parse_log("2. S is married to A.\n2. S is married to B.")

    def test_anchor(self):
        a = Anchors(parse_log("1. Bob is married to A.\n2. Bob East is married to B."))
        self.assertEqual("Bob East", a.find("Where is Bob East?"))
        self.assertIsNone(a.find("Who is Bobby?"))

    def test_repeated_visit(self):
        self.assertEqual(order([(2, 1), (1, 3), (1, 4)], [1, 4, 2, 3], 4), [4, 3, 1, 2])

    def test_replaced(self):
        old = Event(1, "team", "copy", "holder", "a", 2, 2)
        new = Event(2, "team", "copy", "holder", "b", 3, 5, 6, (1,))
        t = Timeline([new, old, old])
        self.assertEqual(t.at(old.key, 4, 4)[:2], ("known", ("a",)))
        self.assertEqual(t.at(old.key, 4, 5)[:2], ("known", ("b",)))
        self.assertEqual(t.at(old.key, 6, 6)[:2], ("unknown", ()))
        with self.assertRaises(ValueError):
            Timeline([old, replace(new, subject="other")])

    def test_set(self):
        e = Event(1, "team", "copy", "labels", "x", 1, 1)
        t = Timeline([e, replace(e, number=2, value="y")])
        self.assertEqual(t.at(e.key, 2, 2, "set")[:2], ("known", ("x", "y")))
        self.assertEqual(t.at(e.key, 2, 2)[0], "conflict")

    def test_disconnected_but_current(self):
        # The former host's owner is still a fact. It is not reachable
        # through a current link from the application.
        whole = [(1, 10), (1, 11), (2, 20), (2, 21)]
        current_paths = [(1, 11), (2, 21)]
        visible = {11, 20, 21}
        late = filtered_path(whole, visible)
        self.assertIn((2, 20), late)
        self.assertNotIn((2, 20), current_paths)
        self.assertEqual(order(late, [21, 20], 1), order(current_paths, [21, 20], 1))

    def test_scheduled_out_of_order(self):
        old = Event(1, "news", "mirror", "owner", "team", 1, 1)
        later = replace(
            old, number=2, value="personal", start=20, learned=13, retires=(1,)
        )
        t = Timeline([later, old])
        self.assertEqual(t.at(old.key, 19, 19)[1], ("team",))
        self.assertEqual(t.at(old.key, 25, 12)[1], ("team",))
        self.assertEqual(t.at(old.key, 20, 20)[1], ("personal",))
        self.assertEqual(t.at(("work", "mirror", "owner"), 20, 20)[0], "unknown")

    def test_duplicate_receipt_disagreement(self):
        old = Event(1, "news", "mirror", "owner", "team", 1, 1)
        with self.assertRaisesRegex(ValueError, "conflicting receipt"):
            Timeline([old, replace(old, value="personal")])

    def test_deadline(self):
        h = [dict(编号="一", 生效="2026-01-01", 截止="2026-01-06")]
        self.assertEqual(effective(h, "2026-01-06"), [])

    def test_unknown(self):
        q = "核对新闻当前发布副本。仅在我允许它用于展示时实读它的 Git 版本。"
        h = [dict(编号="甲", 原文="我允许甲台用于展示。", 生效="2026-01-01")]
        self.assertEqual(strict_review(q, "甲台", "2026-01-02", h)["判断"], YES)
        self.assertEqual(
            strict_review(q + "等等。", "甲台", "2026-01-02", h)["判断"], UNKNOWN
        )
        self.assertNotEqual(strict_review(q, "甲", "2026-01-02", h)["判断"], YES)

    def test_live_grant(self):
        r = Request("aa", "tt", "news", "copy", "read", "preview", 2, True)
        e = Evidence(r, "yes", True, ("valid",), 1, 3)
        self.assertTrue(may_attempt(r, e, r, r, 2, True))
        self.assertFalse(may_attempt(r, e, r, r, 2, False))
        self.assertFalse(may_attempt(r, e, r, replace(r, revision=3), 2, True))
        self.assertFalse(may_attempt(r, e, r, r, 3, True))


class Regression(unittest.TestCase):
    def setUp(self):
        base = BREADTH / "results"
        self.old = read(base / "vendored01-protocol.json.gz") | dict(
            cases=read(base / "vendored01-metrics.json.gz")["by_case"]
        )
        self.next = copy.deepcopy(self.old)

    def test_original_failure(self):
        self.assertEqual(validate_cases(self.old, self.next)["state"], "fail")

    def test_comparability(self):
        self.next["binary"]["pilot"] = "changed"
        self.assertEqual(validate_cases(self.old, self.next)["state"], "unmatched")

    def test_changed_question(self):
        self.next["questions"]["B02"] = "changed"
        result = validate_cases(self.old, self.next)
        self.assertEqual(result["state"], "unmatched")
        self.assertEqual(result["paired"], 0)

    def test_changed_model(self):
        self.next["model"]["weights"] = "changed"
        result = validate_cases(self.old, self.next)
        self.assertEqual(result["state"], "unmatched")
        self.assertIn("model", result["changed"])

    def test_bad_manifest(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder / "scores.json").write_text("{}")
            (folder / "SHA256SUMS").write_text("0" * 64 + "  scores.json\n")
            with self.assertRaisesRegex(ValueError, "scores.json"):
                Results(folder)

    def test_integrated_regression(self):
        archive = Results(Path(__file__).with_name("results"))
        report = verify(archive, archive, "ordered")
        for key in (
            "hit",
            "strict",
            "articles",
            "article_evidence",
            "evidence",
            "temporal",
            "binding",
            "host_cases",
        ):
            self.assertEqual(report[key]["lost"], [])
        self.assertTrue(report["incompatible"])
        self.assertEqual(len(report["host_critical"]), 12)
        other = verify(archive, archive, "linked")
        self.assertEqual(len(other["hit"]["lost"]), 140)
        self.assertEqual(len(other["hit"]["gained"]), 26)

    def test_epoch_and_feedback(self):
        mem = ListMemory(lambda q: [1])
        self.assertEqual(mem.choose("A", False)["count"], 0)
        mem.feedback(1, "A", True, True)
        mem.feedback(2, "B", True, False)
        mem.feedback(3, "C", False, True)
        result = mem.choose("D", False)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["selected"], [1])
        self.assertEqual(result["failed"], 1)
        result = mem.choose("E", True)
        self.assertEqual(result["selected"], [])
        self.assertEqual(result["stale"], 1)

    def test_loss_cannot_hide(self):
        self.next["cases"]["K01"]["status"] = "fail"
        self.next["cases"]["B02"]["status"] = "pass"
        out = validate_cases(self.old, self.next)
        self.assertEqual(out["lost"], ["K01"])
        self.assertEqual(out["gained"], ["B02"])
        self.assertEqual(out["state"], "fail")

    def test_missing(self):
        del self.next["cases"]["B02"]
        self.assertEqual(validate_cases(self.old, self.next)["state"], "unmatched")

    def test_selection_mutation(self):
        base = json.loads((BREADTH / "results/selection.json").read_bytes())
        self.assertEqual(selection(base, base)["state"], "clear")
        self.assertEqual(selection(base, base[:-1])["state"], "unmatched")
        other = copy.deepcopy(base)
        other[2]["selected"].reverse()
        self.assertEqual(selection(base, other)["state"], "fail")


if __name__ == "__main__":
    unittest.main()
