"""Offline controls. Do not use an API key or model runtime."""
import json
import unittest
import sqlite3
from contextlib import closing

import report
import handover
from public import run as public
from public.check import hard_cases, paired
import strict
import trial
from trial import p


class Controls(unittest.TestCase):
    def test_frozen_public_inputs_and_allowed_output(self):
        b=p.subset(p.current_bank(),"full","continuity")
        self.assertEqual(p.fingerprint(b),trial.FROZEN)
        self.assertEqual(trial.parse('{"判断":"成立","依据":"甲丙"}')["依据"],"甲丙")
        for s in ['{"判断":"成立","依据":"甲","依据":"乙"}','{"判断":"未知","依据":"甲","附注":""}',
                  '{"判断":"同意","依据":"乙"}','{"判断":"未知","依据":"乙甲"}','{}','[]','not-json']:
            with self.assertRaises(ValueError):
                trial.parse(s)

    def test_unexpected_input_never_reaches_gateway(self):
        calls=[]
        ctx=(calls.append,trial.MODELS["1214"],"full","问题","2026-09-10","本次",[])
        with self.assertRaises(ValueError):
            trial.dispatch(ctx,[],trial.continuity.SYSTEM,"unexpected",trial.continuity.SCHEMA,160)
        self.assertEqual(calls,[])

    def test_strict_format_logs_metadata_only(self):
        def invalid(_):
            return {"model":trial.MODELS["1214"],"choices":[dict(finish_reason="stop",
                    message=dict(content="free text that should not be archived"))],"usage":dict(total_tokens=20)}
        t={}
        with strict.context(),self.assertRaises(ValueError):
            trial.query(invalid, trial.MODELS["1214"],[{"content":"s"},{"content":"u"}],t)
        self.assertEqual(t["shape"],"not_json")
        self.assertNotIn("free text",json.dumps(t))
        self.assertEqual(t["usage"],{"total_tokens":20})

    def test_curator_does_not_receive_release_question_or_rubric(self):
        data=handover.bank()
        c=data["cases"][0]
        s=data["scenes"][c["scene"]]
        sample=handover.projection(c,s)
        self.assertEqual(sample,handover.projection(dict(c,question="changed",id="test"),dict(s,release=103)))
        self.assertNotIn(c["question"],json.dumps(handover.request(sample),ensure_ascii=False))
        self.assertNotIn("release",sample)
        self.assertEqual(handover.annotate(None,dict(sample,资料=[]))["skip"],"empty")

    def test_clerk_index_preserves_the_evidence(self):
        data=handover.bank()
        c=data["cases"][0]
        key=p.fingerprint([c["day"],c["history"]])
        index={key:dict(notes={"甲":{"对象":"不明确","类型":"其他"}})}
        args=(c["question"],c["day"],"鱼尾10",c["history"])
        with handover.methods(data,index):
            baseline=trial.messages(*args,"dated")
            augmented=trial.messages(*args,"clerk")
            self.assertEqual(baseline[0],augmented[0])
            self.assertTrue(augmented[1]["content"].startswith(baseline[1]["content"]))
            self.assertIn("不明确",augmented[1]["content"])
        self.assertNotIn("clerk",trial.ARMS)

    def test_same_inputs_repeated_and_aggregate_replayed(self):
        for names in (["mem-s1"],["mem-f1"],["mem-s1","mem-s2"],["mem-f1","mem-f2"]):
            summary=report.report(names)
            self.assertEqual(summary,p.read(trial.HERE/("results-"+"-".join(names)+".json")))
            for v in summary["summary"].values():
                self.assertEqual(v["attempts"],sum(v["errors"].values())+v["valid"])
                self.assertLessEqual(v["full"],v["valid"])
                self.assertEqual(v["issued"]+v["miss"],v["need"])
                self.assertEqual(v["read"],v["issued"]+v["extra"])

    def test_public_local_queries_are_limited_and_scalar_requires_one_cell(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE t(n INTEGER)")
            db.execute("INSERT INTO t VALUES(1)")
            db.set_authorizer(public.allow)
            self.assertEqual(db.execute("SELECT SUM(n) FROM t").fetchone()[0],1)
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("UPDATE t SET n=2")
        self.assertEqual(public.scalar("val\n---\n42 "),"42")
        self.assertIsNone(public.scalar("a | b\n--+--\n1 | 2"))
        self.assertIsNone(public.scalar("a\n-\n1\n2"))

    def test_paid_queries_and_answer_differences_are_reported_separately(self):
        def row(reward,err=False):
            return dict(index=0,correct=reward>0,reward=reward,turns=[{"error":"deadline"} if err else {}])
        result=paired([(row(.8),row(.6)),(row(.7),row(0)),(row(0,True),row(.5))])
        self.assertEqual(result["reward_delta_both_correct"],.04)
        self.assertEqual(result["reward_delta_only_one_correct"],.04)
        self.assertEqual(result["gains"],[.4,0,0,0,0])
        self.assertEqual(result["no_faults"],2)
        self.assertEqual(result["correct"],[2,1])
        self.assertEqual(result["clean_changes"],[1,0])
        self.assertEqual(result["lost"],1)

    def test_consistent_miss_requires_actual_submissions_and_clean_queries(self):
        sample=dict(qid=2,correct=False,queries=[{"error":False}],turns=[{}],submitted=p.fingerprint("12"))
        def misses(last):
            return hard_cases({"memory":[sample]*5,"fresh":[sample]*4+[last]})["consistent_wrong"]
        self.assertEqual(misses(sample),["2"])
        for change in [{"turns":[{"error":"deadline"}]},{"queries":[{"error":True}]},
                       {"submitted":p.fingerprint("13")},{"submitted":p.fingerprint("")},{"correct":True}]:
            self.assertEqual(misses(dict(sample,**change)),[])


if __name__=="__main__":
    unittest.main()
