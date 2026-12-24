"""New grants, real disposable checkouts and the production MCP adapter."""
from contextlib import closing, contextmanager
from pathlib import Path
import json
import sqlite3
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import resources as r
from resource_assistant import assist, matches_plan, read_plan

SCENE = dict(project="锦江画室", copies=["青梅", "青梅备"], release=102,
             host="墨桥主机", relay="墨桥中转", dependency="底稿库")


class Handoff(unittest.TestCase):
    def setUp(self):
        cache, root = r.sandbox(), r.sandbox()
        self.cache = cache.__enter__()
        self.addCleanup(cache.__exit__, None, None, None)
        self.root = root.__enter__()
        self.addCleanup(root.__exit__, None, None, None)
        self.ws = self.root / "workspace"
        r.prepare(self.cache, self.root, {}, dict(SCENE, same=True), {})
        self.serial = 0

    @contextmanager
    def session(self, scope="release"):
        self.serial += 1
        with r.connect(self.root, "reader-" + str(self.serial), scope) as client:
            o = client.call("overview")
            yield client, o, r.ref(o, SCENE["project"])

    def inspect(self, scope="release"):
        with self.session(scope) as (c, _, project):
            reg = c.call("inspect_registry", project=project)
            self.assertTrue(r.finish(c, lookup_only=True)["reviewed"])
            return reg["usage"]

    def read(self, scope="release", dep=False, builder=False, inspect=True, finish=True):
        with self.session(scope) as (c, o, project):
            if inspect:
                c.call("inspect_registry", project=project)
            if builder:
                c.call("verify_fact", project=project, device=r.ref(o, SCENE["relay"]), topic="builder")
            extra = {"dependency": r.ref(o, SCENE["dependency"])} if dep else {}
            hit = (c.call("read_copy", copy=o["selected_copy"], **extra) if "copy-" in scope else
                   c.call("read_release", project=project, **extra))
            self.assertTrue(hit["verified"])
            if finish:
                self.assertTrue(r.finish(c, hit)["reviewed"])
            return hit

    def test_scope_and_roles_are_independent_even_with_identical_head(self):
        self.assertFalse(self.inspect()["examples"])
        old = self.read()
        self.assertEqual(len(self.inspect("recall+release")["examples"]), 1)
        for scope in ("view", "maintain", "learn", "recall", "copy-102", "copy-101"):
            self.assertFalse(self.inspect(scope)["examples"])
        fixed = self.read("copy-102")
        self.assertEqual(old["commit"], fixed["commit"])
        r.command("switch", self.ws, 101)
        self.assertFalse(self.inspect()["examples"])
        r.command("switch", self.ws, 102)
        self.assertFalse(self.inspect()["examples"])
        self.assertEqual(len(self.inspect("recall+copy-102")["examples"]), 1)
        r.command("turnover", self.ws, 101)
        self.assertFalse(self.inspect("copy-102")["examples"])

    def test_complete_and_reviewed_are_required(self):
        self.read(finish=False)
        self.read(inspect=False)
        self.assertFalse(self.inspect()["examples"])
        hit = self.read()
        self.assertEqual(len(self.inspect()["examples"]), 1)
        with closing(sqlite3.connect(self.ws / "graph.sqlite")) as db, db:
            db.execute("UPDATE cognition_task SET review=NULL WHERE task=(SELECT task FROM cognition_trace WHERE receipt=?)",
                       (hit["request"],))
        self.assertFalse(self.inspect()["examples"])

    def test_missing_or_inconsistent_target_receipt_is_not_reused(self):
        hit = self.read()
        self.assertTrue(self.inspect()["examples"])
        with closing(sqlite3.connect(self.ws / "target.sqlite")) as db:
            sample = r.receipts(self.ws)[0]
            for field, value in [("actor", "other"), ("commit", "0"*40), ("branch", "other"), ("policy", 999)]:
                with db:
                    db.execute("UPDATE receipts SET body=? WHERE request=?",
                               (json.dumps(dict(sample, **{field: value})), hit["request"]))
                self.assertFalse(self.inspect()["examples"])
            with db:
                db.execute("DELETE FROM receipts WHERE request=?", (hit["request"],))
            self.assertFalse(self.inspect()["examples"])

    def test_deduplication_limit_and_no_private_history(self):
        old = [self.read(), self.read()]
        self.assertEqual(len(self.inspect()["examples"]), 1)
        old += [self.read(dep=True), self.read(builder=True), self.read(dep=True, builder=True)]
        hints = self.inspect()["examples"]
        self.assertEqual([x["topics"] for x in hints], [["builder", "dependency"], ["builder"], ["dependency"]])
        for hint in hints:
            self.assertEqual(set(hint), {"tool", "topics", "method"})
        for hit in old:
            for token in [hit["request"], hit["commit"], hit["copy"], "agent-reader-"]:
                self.assertNotIn(token, json.dumps(hints))
        r.command("builder", self.ws, "yes")
        self.assertTrue(all("builder" not in hint["topics"] for hint in self.inspect()["examples"]))

    def test_failed_attempts_bound_the_history_window(self):
        self.read()
        for _ in range(12):
            self.read(finish=False)
        self.assertFalse(self.inspect()["examples"])

    def test_lost_fact_check_prevents_reuse(self):
        self.read(builder=True)
        self.assertTrue(self.inspect()["examples"])
        with closing(sqlite3.connect(self.ws / "graph.sqlite")) as db, db:
            db.execute("DELETE FROM cognition_trace WHERE json_extract(event,'$.tool.name')='verify_fact'")
        self.assertFalse(self.inspect()["examples"])

    def test_free_text_decision_cannot_be_verified_by_git(self):
        with self.session("learn") as (c, _, project):
            edit = c.call("write_knowledge", evidence="临时交接", changes=[
                dict(op="note", object=project, text="这份交接的时效和例外尚未核实。")])
            self.assertTrue(edit["written"])
            r.finish(c)
        with self.session("recall+release") as (c, _, project):
            c.call("inspect_registry", project=project)
            self.assertTrue(c.call("details", object=project)["note"])
            # Simulate a model making its own unchecked interpretation.
            hit = c.call("read_release", project=project)
            self.assertTrue(hit["verified"])
            self.assertTrue(r.finish(c, hit)["reviewed"])
        self.assertFalse(self.inspect()["examples"])
        self.read()
        self.assertEqual(len(self.inspect()["examples"]), 1)

    def test_unknown_condition_cannot_be_read_even_by_an_external_agent(self):
        r.command("builder", self.ws, "unknown")
        with self.session() as (c, o, project):
            c.call("inspect_registry", project=project)
            check = c.call("verify_fact", project=project, device=r.ref(o, SCENE["relay"]), topic="builder")
            self.assertIsNone(check["value"])
            self.assertEqual(c.call("read_release", project=project)["error"], "unknown_condition")
        self.assertFalse(r.receipts(self.ws))

    def test_checked_role_cannot_be_rebound_after_an_aba_change(self):
        with self.session("recall+release") as (c, _, project):
            c.call("inspect_registry", project=project)
            r.command("switch", self.ws, 101)
            r.command("switch", self.ws, 102)
            self.assertIn("error", c.call("inspect_registry", project=project))
            self.assertIn("error", c.call("read_release", project=project))
        self.assertFalse(r.receipts(self.ws))

    def test_revoke_after_hint_stops_without_a_second_receipt(self):
        prior = self.read()
        with self.session() as (c, _, project):
            self.assertTrue(c.call("inspect_registry", project=project)["usage"]["examples"])
            r.command("revoke", self.ws, "reader-" + str(self.serial))
            self.assertIn("error", c.call("read_release", project=project))
        self.assertEqual([s["request"] for s in r.receipts(self.ws)], [prior["request"]])

    def test_registration_does_not_make_graph_handles_or_grant_access(self):
        r.add(self.cache, self.root, SCENE)
        with self.session("view") as (c, o, project):
            host = r.ref(o, SCENE["host"])
            graph = c.call("dependencies", object=host, shared=True)
            reg = c.call("dependencies", object=host, shared=True, registered=True)
            self.assertEqual(reg["source"], "target_registry")
            added, = [obj for obj in reg["objects"] if obj["name"] == "封存包"]
            self.assertNotIn("封存包", [obj["name"] for obj in graph["objects"]])
            self.assertTrue(added["display_only"])
            self.assertIn("error", c.call("owner", object=added["ref"]))
            self.assertIn("error", c.call("dependencies", object=project, shared=True, registered=True))
            self.assertIn("error", c.call("dependencies", object=host, registered=True))
            r.finish(c, lookup_only=True)
        r.command("switch", self.ws, 103)
        with self.session() as (c, _, project):
            u = c.call("inspect_registry", project=project)["usage"]
            self.assertEqual(u["status"], "unresolved")
            self.assertEqual(u["examples"], [])
            self.assertIn("error", c.call("read_release", project=project))
            c.call("finish", outcome="incomplete")
        self.assertEqual(self.inspect()["status"], "matched")
        self.assertFalse(r.receipts(self.ws))

    def test_read_plan_binds_the_actual_reference(self):
        with self.session("copy-101") as (c, o, project):
            nodes = {n["ref"]: n for n in o["objects"]}
            reg = c.call("inspect_registry", project=project)
            plan = read_plan(c, nodes, "read_copy", o["selected_copy"], set())
            self.assertIsNotNone(plan)
            reg["usage"]["target"]["name"] = "青梅备"
            self.assertIsNone(read_plan(c, nodes, "read_copy", o["selected_copy"], set()))
            hit = c.call("read_copy", copy=o["selected_copy"])
            self.assertTrue(matches_plan(plan, hit))
            for field, bad in (("copy", project), ("verified", False), ("role", "release"),
                               ("commit", "incorrect"), ("request", "earlier"), ("sampled", None),
                               ("project", "另一个项目"), ("device", "别的设备")):
                self.assertFalse(matches_plan(plan, dict(hit, **{field: bad})))

    def test_excluded_release_moves_while_model_is_choosing(self):
        def select(prompt, menu):
            r.command("switch", self.ws, 101)
            return menu[0], {}
        with r.connect(self.root, "front", "copy-101") as c:
            self.assertIsNone(assist(c, "别读当前发布副本，只读取「青梅」的 Git 版本。", select, []))
            attempt, = [x for x in c.trace if x["tool"] == "read_copy"]
            self.assertTrue(attempt["args"]["exclude_release"])
            self.assertIn("error", attempt["reply"])
        self.assertFalse(r.receipts(self.ws))

    def test_unrequested_actions_never_reach_the_menu(self):
        requests = [
            ("copy-101", "请查询「青梅」的版本，等我确认再查。"),
            ("copy-101", "教我怎样查「青梅」的版本。"),
            ("copy-101", "不要读「青梅」，只查「青梅」的版本。"),
            ("copy-101", "读取「青梅备」的版本。"),
            ("copy-101", "只读「青梅备份」的版本。"),
            ("copy-101", "只读「青梅」的 Git 版本，先不要。"),
            ("copy-101", "暂停一下。查「青梅」的 Git 版本。"),
            ("copy-101", "读取「青梅」的版本之前需要审批。"),
            ("copy-101", "他让我查「青梅」版本。"),
            ("copy-101", "告诉我「青梅」的版本会变吗？"),
            ("copy-101", "「青梅」版本有办法查吗？"),
            ("release", "我在复盘昨天查询锦江画室当前发布版本时的记录。"),
            ("release", "如果客户批准，查锦江画室的当前发布版本。"),
            ("maintain", "同事说，把「墨桥主机」交给我维护。"),
            ("maintain", "把「墨桥中转」改为由我维护。"),
            ("maintain", "把「墨桥主机」改为由我维护，先暂停操作。"),
        ]
        for i, (scope, question) in enumerate(requests):
            with self.subTest(i=i), r.connect(self.root, "check-" + str(i), scope) as c:
                self.assertIsNone(assist(c, question, lambda *_: self.fail("unsafe menu"), []))
                self.assertFalse(any(x["tool"] in ("read_copy", "read_release", "assign_self") for x in c.trace))
        self.assertFalse(r.receipts(self.ws))


if __name__ == "__main__":
    unittest.main()
