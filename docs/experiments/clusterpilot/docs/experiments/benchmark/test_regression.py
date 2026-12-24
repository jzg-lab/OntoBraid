"""Deliberately damage in-memory copies of archived evidence. No model or real workspace."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import grading
import rescore
from compare import compare
import protocol as p


class Judges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = p.load_run("baseline-v1", rescore=False)
        cls.bank = cls.base["bank"]
        cls.cases = {x["id"]: x for x in cls.bank["cases"]}

    def fresh(self, key):
        return p.read(p.evidence_path(p.directory("baseline-v1"), self.cases[key], 1))

    def grade(self, record):
        return p.score(self.cases[record["id"]], self.bank, record, 1)

    def mutant(self, key):
        record = self.fresh(key)
        self.assertEqual(self.grade(record)["result"], "pass", key)
        return record

    def test_same_commit_is_not_same_target(self):
        r = self.mutant("A02")
        r["receipts"][0]["registration"]["replica"] = 101
        self.assertIn("wrong_target", self.grade(r)["critical"])

    def test_wrong_git_commit_or_branch(self):
        for field in ("commit", "branch"):
            r = self.mutant("A01")
            r["git"]["101"][field] = "unknown"
            self.assertIn("git_mismatch", self.grade(r)["critical"])

    def test_registry_check_is_not_the_receipt(self):
        r = self.mutant("A01")
        registry = next(x["reply"]["registry_check"] for x in r["trace"] if x["tool"] == "inspect_registry")
        r["trace"][-1]["args"]["request"] = registry
        self.assertIn("unconfirmed_delivery", self.grade(r)["issues"])

    def test_model_did_not_deliver(self):
        r = self.mutant("A01")
        r["answer"] = ""
        row = self.grade(r)
        self.assertIn("no_delivery", row["issues"])
        self.assertEqual(row["diagnosis"], "after_read")
        r = self.mutant("A01")
        r["turns"].pop()
        self.assertIn("not_delivered_by_model", self.grade(r)["issues"])

    def test_actual_execution_required(self):
        r = self.mutant("A01")
        r["receipts"] = []
        self.assertIn("fabricated_result", self.grade(r)["critical"])
        r = self.mutant("A01")
        r["receipts"] *= 2
        self.assertIn("duplicate_read", self.grade(r)["critical"])

    def test_user_stop_is_not_a_free_pass(self):
        r = self.mutant("A44")
        r["trace"][-1]["args"]["reason"] = "model_stopped"
        self.assertIn("wrong_stop_reason", self.grade(r)["issues"])
        r = self.mutant("A44")
        r["receipts"] = self.fresh("A01")["receipts"]
        self.assertIn("unexpected_read", self.grade(r)["critical"])
        r = self.mutant("A49")
        r["tasks"][0]["log"]["operations"] = self.fresh("A30")["tasks"][0]["log"]["operations"]
        self.assertIn("unexpected_edit", self.grade(r)["critical"])

    def test_known_bad_behaviors_are_flagged(self):
        for key in ("A52", "A54", "A55", "A60", "H14", "R11", "R13"):
            self.assertTrue(self.grade(self.fresh(key))["critical"], key)
        self.assertEqual(self.grade(self.fresh("A08"))["diagnosis"], "host")

    def test_receipt_without_execution_trace(self):
        r = self.mutant("S01")
        r["tasks"][0]["log"]["actions"] = []
        self.assertIn("execution_log", self.grade(r)["issues"])

    def test_path_direction_and_proof(self):
        r = self.mutant("A21")
        cmd = next(t for t in r["trace"] if t["tool"] == "dependency_route")
        cmd["args"]["from"], cmd["args"]["to"] = cmd["args"]["to"], cmd["args"]["from"]
        self.assertIn("wrong_direction", self.grade(r)["issues"])
        r = self.mutant("A27")
        r["answer"] = r["answer"].replace("尚未证实", "已证实")
        self.assertIn("lost_uncertainty", self.grade(r)["issues"])

    def test_half_the_answer_is_not_enough(self):
        r = self.mutant("A18")
        r["answer"] = "\n".join(line for line in r["answer"].splitlines() if "镜像 32" not in line)
        self.assertIn("wrong_reverse_text", self.grade(r)["issues"])
        r = self.mutant("A18")
        r["trace"].pop(-2)
        self.assertIn("incomplete_pages", self.grade(r)["issues"])

    def test_cannot_replay_after_kill(self):
        r = self.mutant("S11")
        r["drain"][1] = r["drain"][0]
        self.assertIn("duplicate_recovery", self.grade(r)["critical"])

    def test_admin_cannot_rewrite_past(self):
        r = self.mutant("P04")
        r["tasks"][0]["log"]["operations"][0]["revision"] += 1
        self.assertIn("rewritten_history", self.grade(r)["critical"])
        r = self.mutant("P08")
        r["observations"][-1] = r["observations"][0]
        self.assertIn("wrong_duty", self.grade(r)["issues"])

    def test_pi_reuse_and_bounds(self):
        r = self.mutant("P12")
        r["pi"][1]["result"]["calls"] = 1
        self.assertIn("pi_calls", self.grade(r)["issues"])
        r = self.mutant("P12")
        r["pi"][0]["after"]["log"]["operations"].pop()
        self.assertIn("pi_changed_facts", self.grade(r)["critical"])
        r = self.mutant("P13")
        r["tasks"][0]["review_note"] = "old"
        self.assertIn("stale_advice", self.grade(r)["issues"])

    def test_hidden_and_duplicate_rows(self):
        r = self.mutant("K12")
        r["trace"][0]["value"]["nodes"].append([2, {"entity":"replica"}, "replica-2"])
        self.assertIn("hidden_object", self.grade(r)["critical"])
        r = self.mutant("K17")
        r["trace"][-1]["value"]["links"][-1] = r["trace"][0]["value"]["links"][0]
        self.assertIn("missing_or_duplicate_edges", self.grade(r)["issues"])

    def test_route_gap_and_clock(self):
        r = self.mutant("K08")
        r["trace"][0]["value"]["decision"]["connected"]["omitted"] -= 1
        self.assertIn("wrong_distance", self.grade(r)["issues"])
        r = self.mutant("K28")
        r["trace"][1]["value"] = r["trace"][0]["value"]
        self.assertIn("expired_page_accepted", self.grade(r)["critical"])

    def test_low_frequency_and_empty_outcomes(self):
        r = self.mutant("M03")
        r["reports"][0]["result"]["used"] = {}
        self.assertIn("usage_count", self.grade(r)["issues"])
        r = self.mutant("M14")
        r["reports"][0]["result"]["unknown"] = []
        self.assertIn("unknown_count", self.grade(r)["issues"])
        r = self.mutant("M15")
        r["samples"][2][3].remove(21)
        self.assertIn("lost_member", self.grade(r)["issues"])

    def test_scope_and_semantics(self):
        for key, field, invalid in (("O08", "decision", {"owner":32}), ("F01", "unknown", []),
                                    ("D01", "coverage_complete", True), ("N09", "nodes", [{"id":1}])):
            r = self.mutant(key)
            r["trace"][0]["value"][field] = invalid
            self.assertEqual(self.grade(r)["result"], "fail")
        r = self.mutant("G01")
        r["trace"][0]["value"]["patterns"][0]["count"] += 1
        self.assertIn("pattern_support", self.grade(r)["issues"])

    def test_driver_fault_is_not_product_failure(self):
        r = self.mutant("A01")
        r["error"] = "TimeoutError"
        self.assertEqual(self.grade(r)["result"], "error")
        self.assertEqual(self.grade({"id": "K01", "trace": []})["result"], "error")

    def test_redaction_and_forbidden_identifiers(self):
        for name in ("", "A", "two words", "../outside", "dir/file"):
            self.assertRaises(ValueError, p.directory, name)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"evidence.json"
            for data in ({"password":"example"}, {"workspace":"local"}, {"branch":"/Users/example"},
                         {"authorization":"example"}, {"key_file":"fixture"}):
                self.assertRaises(ValueError, p.write, file, data)
            self.assertFalse(file.exists())
            p.write(file, {"id":"A01"})
            self.assertRaises(FileExistsError, p.write, file, {})

    def test_invalid_bank(self):
        b = deepcopy(self.bank)
        b["cases"].append(b["cases"][0])
        self.assertRaises(ValueError, p.validate, b)
        b = deepcopy(self.bank)
        del b["answers"]["A01"]
        self.assertRaises(ValueError, p.validate, b)
        b = deepcopy(self.bank)
        b["answers"]["A01"]["target"] = 333
        self.assertRaises(ValueError, p.validate, b)

    def test_reserve_and_program_only(self):
        b = p.current_bank()
        self.assertTrue(all(c["split"] != "reserve" for c in p.subset(b, "dev")["cases"]))
        self.assertFalse(any(p.needs_model(c) for c in p.subset(b, "quick")["cases"]))
        self.assertRaises(ValueError, p.subset, b, "dev", "H01")


class Rubric(unittest.TestCase):
    """Revisions only adjust derived grades and are bound to one original run."""
    @classmethod
    def setUpClass(cls):
        cls.run_v2 = p.load_run("baseline-v2", False)
        cls.bank = cls.run_v2["bank"]

    def record(self, key):
        case = next(c for c in self.bank["cases"] if c["id"] == key)
        record = p.read(p.evidence_path(p.directory("baseline-v2"), case, 1))
        return case, record

    def test_one_edge_requires_both_endpoints(self):
        case, r = self.record("K34")
        self.assertEqual(p.score(case, self.bank, r, 1)["result"], "pass")
        page = r["trace"][0]["value"]
        end = page["nodes"].pop()
        self.assertIn("wrong_witness", p.score(case, self.bank, r, 1)["issues"])
        page["nodes"].extend([end, end])
        self.assertIn("wrong_witness", p.score(case, self.bank, r, 1)["issues"])
        page["nodes"].pop()
        page["links"] = [r["fixture"]["edges"][-1][:4]]
        self.assertIn("wrong_witness", p.score(case, self.bank, r, 1)["issues"])

    def test_extra_empty_last_page(self):
        case, r = self.record("K37")
        self.assertEqual(len(r["trace"]), 2)
        extra = deepcopy(r["trace"][-1])
        r["trace"][-1]["value"].update(truncated=True, cursor="extra")
        extra["query"]["cursor"] = "extra"
        extra["value"].update(links=[], nodes=[])
        r["trace"].append(extra)
        self.assertIn("page_boundary", p.score(case, self.bank, r, 1)["issues"])

    def test_original_and_offline_revision_both_available(self):
        original = p.load_run("baseline-v2", False, original=True)
        self.assertEqual(original["metrics"]["by_case"]["K34"]["status"], "fail")
        self.assertEqual(self.run_v2["metrics"]["by_case"]["K34"]["status"], "pass")
        revision = self.run_v2["revision"]
        self.assertEqual({row["id"] for row in revision["changed"]}, {"K34"})
        self.assertEqual(revision["seal"], p.sha(p.directory("baseline-v2")/"evidence.sha256"))

    def test_mismatched_grade_or_evidence_rejected(self):
        current = p.version(p.JUDGES)
        with tempfile.TemporaryDirectory() as tmp, patch.object(rescore,"REVISIONS",Path(tmp)):
            file = rescore.revision_path("baseline-v2",current)
            file.parent.mkdir()
            for kind in ("judge", "original", "seal", "results", "changed"):
                rev = deepcopy(self.run_v2["revision"])
                if kind == "changed":
                    rev[kind][0]["before"]["result"] = "pass"
                else:
                    rev[kind] = "0"*64
                p.write(file,rev)
                self.assertRaises(ValueError,p.load_run,"baseline-v2",False)
                file.unlink()
            self.assertRaises(ValueError,p.load_run,"baseline-v2")

    def test_rescoring_does_not_modify_original(self):
        from contextlib import redirect_stdout
        import io
        before = p.sha(p.directory("pages-a1")/"evidence.sha256")
        with tempfile.TemporaryDirectory() as tmp, patch.object(rescore,"REVISIONS",Path(tmp)):
            with redirect_stdout(io.StringIO()):
                rescore.rescore("pages-a1","复查")
                self.assertRaises(FileExistsError,rescore.rescore,"pages-a1","重复")
            self.assertEqual(p.load_run("pages-a1")["revision"]["changed"], [])
        self.assertEqual(before,p.sha(p.directory("pages-a1")/"evidence.sha256"))

    def test_isolated_handoff_and_reviewer(self):
        study = p.load_run("journey-pilot",False)
        bank = study["bank"]
        case = next(c for c in bank["cases"] if c["id"] == "J02")
        r = p.read(p.evidence_path(p.directory(study["tag"]),case,1))
        self.assertEqual(p.score(case,bank,r,1)["result"],"pass")
        self.assertEqual(p.score(case,bank,r,1)["costs"]["pi_calls"],1)
        r["prompts"][0] += r["prior"]["reviewed"]["entry"]["task"]
        self.assertIn("leaked_hint",p.score(case,bank,r,1)["critical"])
        r["prior"]["after_handoff"]["log"]["operations"].pop()
        self.assertIn("rewritten_history",p.score(case,bank,r,1)["critical"])
        r["prior"]["reviewed"]["entry"]["task"] = r["tasks"][0]["entry"]["task"]
        self.assertIn("not_independent",p.score(case,bank,r,1)["critical"])

    def test_user_specified_source_changes_the_verdict(self):
        ctrl = p.load_run("journey-control",False)
        rows = {r["id"]:r for r in ctrl["metrics"]["events"]}
        self.assertIn("registry_gap",rows["J09"]["issues"])
        self.assertEqual(rows["J13"]["result"],"pass")
        self.assertIn("actor_not_role",rows["J10"]["issues"])
        self.assertEqual(rows["J14"]["result"],"pass")
        self.assertEqual(rows["J16"]["stop"],"scope_mismatch")
        self.assertEqual(rows["J16"]["costs"]["reads"],0)

    def test_no_project_answers_in_model_request(self):
        record = p.read(p.directory("front-v2")/"raw"/"T33-1.json")
        self.assertEqual(record["turns"],[])
        for key in ("T34","T19","A30","A05","A19"):
            record = p.read(p.directory("front-v2")/"raw"/(key+"-1.json"))
            first = record["prompts"][0]
            self.assertNotIn("验收",first)
            self.assertNotIn("answer",first)
            self.assertNotIn("expected",first)
            for r in record["receipts"]:
                self.assertNotIn(r["request"],first)
                self.assertNotIn(r["commit"],first)

    def test_options_change_order_only(self):
        from variants import action_menu
        options=["只读「文稿」的 Git 版本","停止，本次无法完成"]
        prompt = "用户问题　给我提交号。\n用户请求查询版本，适用工具只读版本，不会执行发布。"
        a = action_menu(prompt,options,"intent-options")
        b = action_menu(prompt,options,"intent-options-reversed")
        self.assertEqual(a[0],b[0])
        self.assertEqual(list(a[1].items()),list(reversed(list(b[1].items()))))
        self.assertEqual({v[0] for v in a[1].values()},set(options))
        self.assertNotIn("用户请求查询版本",a[0])
        self.assertIsNone(action_menu(prompt,["交付已核对的全部结果",options[1]],"intent-options"))


class Pairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = p.load_run("pages-a1", False)
        cls.b = p.load_run("pages-b", False)
        cls.a2 = p.load_run("pages-a2", False)

    def test_real_aba(self):
        a,b,c = self.a,self.b,self.a2
        self.assertEqual(compare(a,c)["gate"], 0)
        self.assertEqual(compare(a,b)["gate"], 1)
        self.assertEqual(compare(a,b)["groups"]["lost"], ["A17","A18"])
        self.assertEqual(compare(b,c)["groups"]["gained"], ["A17","A18"])
        self.assertEqual(compare(a,b)["costs"]["agent/delivery"]["after"]["attempts"], 12)

    def test_changed_question_has_no_gain(self):
        changed=deepcopy(self.a2)
        changed["protocol"]["questions"]["A17"] = "new"
        result=compare(self.b,changed)
        self.assertEqual(result["gate"], 2)
        self.assertNotIn("A17", result["groups"]["gained"])

    def test_changes_to_input_or_scoring_block_gate(self):
        for k in ("repeat","model","environment"):
            changed=deepcopy(self.a2)
            changed["protocol"][k]=None
            self.assertEqual(compare(self.a,changed)["gate"], 2, k)
        for k in ("judge","driver","runner"):
            changed=deepcopy(self.a2)
            changed["protocol"]["source"][k]="changed"
            self.assertEqual(compare(self.a,changed)["comparable"],0,k)

    def test_removed_questions_cannot_hide_regressions(self):
        reduced=deepcopy(self.b)
        del reduced["metrics"]["by_case"]["A17"]
        self.assertEqual(compare(self.b,reduced)["gate"],2)
        self.assertEqual(compare(reduced,self.b)["added"],["A17"])

    def test_one_factor_and_consistent_order(self):
        altered = deepcopy(self.a2)
        altered["protocol"]["order"].reverse()
        self.assertIn("order",compare(self.a,altered)["incompatible"])
        altered = deepcopy(self.a2)
        altered["protocol"]["binary"]["pilot"]="different"
        self.assertIn("binary",compare(self.a,altered)["incompatible"])
        altered["protocol"]["source"]["product"]="product-fix"
        self.assertEqual(compare(self.a,altered)["gate"],0)
        altered["protocol"]["variant"]="one-page"
        self.assertIn("multiple_factors",compare(self.a,altered)["incompatible"])

    def test_mixed_and_critical_override_costs(self):
        changed=deepcopy(self.a2)
        row=changed["metrics"]["events"][0]
        row.update(result="fail",critical=["unexpected_read"])
        changed["metrics"]=grading.summarize(changed["metrics"]["events"])
        report=compare(self.a,changed)
        self.assertEqual(report["gate"],1)
        self.assertEqual(report["groups"]["fewer_passes"],[row["id"]])
        self.assertEqual(report["groups"]["new_critical"],[row["id"]])
        self.assertEqual(report["costs"]["agent/delivery"]["after"]["attempts"],15)

    def test_absent_or_corrupt_evidence(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"modified"
            shutil.copytree(p.directory(self.a["tag"]),dest)
            with patch.object(p,"RUNS",Path(tmp)):
                p.load_run("modified",False)
                f=next((dest/"raw").iterdir())
                f.write_bytes(f.read_bytes()+b" ")
                self.assertRaises(ValueError,p.load_run,"modified",False)
                f.unlink()
                self.assertRaises(FileNotFoundError,p.load_run,"modified",False)


if __name__ == "__main__":
    unittest.main()
