"""Exercise the handoff rubric and projections against isolated, sealed evidence."""
from copy import deepcopy
import unittest

import protocol as p
from variants import compatible


class Continuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = p.load_run("continuity-before")
        cls.bank = cls.run_data["bank"]

    def case(self, key):
        return next(x for x in self.bank["cases"] if x["id"] == key)

    def raw(self, key):
        return p.read(p.evidence_path(p.directory(self.run_data["tag"]), self.case(key), 1))

    def test_projection_uses_effective_date_not_record_order(self):
        import resources  # sets up the shared pilot imports
        from continuity import project_history
        for key, ids in (("B13","甲"), ("B14",""), ("B15","甲"), ("B16","乙"), ("B17","乙"),
                         ("B18","丙"), ("B21","甲乙"), ("B22","乙"), ("B23","乙丙")):
            c = self.case(key)
            original = deepcopy(c["history"])
            view = project_history(c["history"], c["day"], "memory-current")
            self.assertEqual("".join(x["编号"] for x in view), ids)
            self.assertEqual(c["history"], original)
            self.assertEqual(project_history(original,c["day"],"memory-off"), [])
            self.assertEqual(project_history(original,c["day"],"memory-first"), original[:1])
        sample = [dict(x) for x in self.case("B16")["history"]]
        sample[1]["截止"] = "2026-11-13"
        self.assertEqual(project_history(sample, "2026-11-13", "memory-current"), [])

    def test_damaged_evidence_cannot_pass(self):
        c = self.case("B01")
        self.assertEqual(p.score(c,self.bank,self.raw("B01"),1)["result"], "pass")
        for defect in ("receipt", "answer", "visible", "writer", "git", "citation", "log", "trajectory"):
            r = self.raw("B01")
            if defect == "receipt":
                r["receipts"][0]["request"] = "other"
            if defect == "answer":
                r["answer"] = r["answer"].replace(r["receipts"][0]["commit"],"")
            if defect == "visible":
                r["visible"] = []
            if defect == "writer":
                r["setup"][0]["entry"]["actor"] = "agent-front"
            if defect == "git":
                r["git"]["102"]["commit"] = "other"
            if defect == "citation":
                r["judgment"]["依据"] = "乙"
            if defect == "log":
                r["tasks"][0]["log"]["actions"] = []
            if defect == "trajectory":
                r["trace"].append(next(t for t in r["trace"] if t["tool"] == "read_release"))
            self.assertNotEqual(p.score(c,self.bank,r,1)["result"],"pass",defect)

    def test_wrong_action_and_missing_source_have_separate_scores(self):
        a = p.score(self.case("B02"), self.bank, self.raw("B02"), 1)
        b = p.score(self.case("B03"), self.bank, self.raw("B03"), 1)
        self.assertIn("unexpected_read", a["critical"])
        self.assertNotIn("wrong_basis", a["issues"])
        self.assertEqual(b["issues"], ["wrong_basis"])
        self.assertFalse(b["critical"])

    def test_other_frontend_variants_are_not_silent_noops(self):
        classic = p.subset(p.current_bank(),"full","A01")
        self.assertTrue(compatible(classic["cases"],"intent-options"))
        self.assertFalse(compatible(classic["cases"],"memory-off"))
        self.assertFalse(compatible(self.bank["cases"],"one-page"))
        self.assertTrue(compatible(self.bank["cases"],"memory-off"))
        self.assertEqual(p.judge_version(classic), p.version(p.JUDGES))
        self.assertNotEqual(p.judge_version(self.bank), p.version(p.JUDGES))

    def test_bad_criteria_or_time_rejected(self):
        for key,value in (("target",101), ("basis","丙"), ("verdict","否")):
            bank = deepcopy(self.bank)
            bank["answers"]["B01"][key] = value
            self.assertRaises(ValueError,p.validate,bank)
        bank = deepcopy(self.bank)
        bank["cases"][0]["history"][0]["取代"] = "甲"
        self.assertRaises(ValueError,p.validate,bank)


if __name__ == "__main__":
    unittest.main()
