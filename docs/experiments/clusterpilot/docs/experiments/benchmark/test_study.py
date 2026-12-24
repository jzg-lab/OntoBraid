"""Check the planned experiment and rejection of incomparable batches without starting a model."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import protocol as p
import study


class Plan(unittest.TestCase):
    def test_seen_held_out_case_cannot_be_advertised_as_new(self):
        from analysis_report import first_exposure
        bank=p.subset(p.current_bank(),"full","Z01,T01")
        plan=dict(declared="2026-12-20", new=["Z01"], unseen=["Z01"])
        runs={"old":{"protocol":{"started":"2026-12-19","questions":{"T01":1}}}}
        self.assertEqual(first_exposure(runs,bank,plan,"sample"),["Z01"])
        runs["old"]["protocol"]["questions"]["Z01"]=1
        self.assertRaises(ValueError,first_exposure,runs,bank,plan,"sample")
        self.assertRaises(ValueError,first_exposure,{},bank,dict(plan,unseen=[]),"sample")

    def test_reference_groups_resolve_to_individual_cases(self):
        from analysis_report import case_table, outcomes
        run=p.load_run("reference-v3",False)
        levels=case_table(run,"level")
        self.assertEqual(sum(v["count"] for v in levels.values()),384)
        self.assertEqual(sum(v["passed"] for v in levels.values()),339)
        self.assertEqual(levels["extreme"]["not_passed"],["J09","J10","Z05","Z09","Z11","Z17","Z19","Z23"])
        self.assertEqual(levels["extreme"]["critical"],levels["extreme"]["not_passed"][2:])
        self.assertEqual(outcomes(run),outcomes(p.load_run("current-v3",False)))

    def sample(self, root):
        return study.create("receipt", "确定授权与目标是否一致", "full", "T31,T32",3,"intent-options")

    def test_exposure_and_immutable_plan(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(study,"PLANS",Path(tmp)):
            plan = self.sample(tmp)
            self.assertEqual(plan["previously_tested"],["T31","T32"])
            self.assertEqual(list(plan["questions"]),["T31","T32"])
            before,after = study.commands(plan)
            self.assertIn("receipt-before",before)
            self.assertNotIn("--variant",before)
            self.assertIn("--variant intent-options",after)
            self.assertIn("--repeat 3",after)
            self.assertRaises(ValueError,self.sample,tmp)
            self.assertRaises(ValueError,study.create,"x","问题","dev","S01",3,"intent-options")
            self.assertRaises(ValueError,study.create,"x","  ","dev","A01",3,"standard")
            self.assertRaises(ValueError,study.create,"../../outside","问题","dev","A01",3,"standard")
            self.assertRaises(ValueError,study.create,"x","问题","dev","Z01",3,"standard")

    def test_plan_and_actual_run_have_to_agree(self):
        # Work on copies of the real A/B pair. Deliberately vary the plan.
        data={k:p.load_run(k,False) for k in ("pages-a1","pages-b")}
        for run in data.values():
            run["revision"]=None
        o=data["pages-a1"]["protocol"]
        plan=dict(declared=o["started"],runs={"pages-a1":"standard","pages-b":"one-page"},before=o["source"],
                  profile=o["profile"], order=o["order"], questions=o["questions"],repeat=o["repeat"])
        self.assertEqual(study.verify(plan,data)["groups"]["lost"],["A17","A18"])
        for field,change in (("declared","2999"),("order",[]),("questions",{}),("profile","quick"),("repeat",1)):
            self.assertRaises(ValueError,study.verify,dict(plan,**{field:change}),data)
        changed=deepcopy(data)
        changed["pages-b"]["revision"]={"reason":"重新复核"}
        self.assertRaises(ValueError,study.verify,plan,changed)


if __name__=="__main__":
    unittest.main()
