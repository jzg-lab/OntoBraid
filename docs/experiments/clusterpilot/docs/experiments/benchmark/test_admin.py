"""Exercise the administrator viewer using disposable sessions on a random loopback port."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import admin
import protocol as p


class Admin(unittest.TestCase):
    def setUp(self):
        manager = admin.local()
        self.server = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        thread = threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=.02), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.once = self.server.auth.once

    def request(self, route, token=None, method="GET", expected=200, **extra):
        client = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=15)
        headers = {"Host": self.server.authority}
        if token:
            headers["X-Benchmark-Admin"] = token
        if method == "POST":
            headers["Origin"] = "http://" + self.server.authority
        headers.update(extra)
        try:
            client.request(method, route, headers=headers)
            res = client.getresponse()
            body = res.read()
            self.assertEqual(res.status, expected)
            self.assertEqual(res.getheader("Cache-Control"), "no-store")
            self.assertEqual(res.getheader("X-Frame-Options"), "DENY")
            self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
            self.assertIn("frame-ancestors 'none'", res.getheader("Content-Security-Policy"))
            if res.getheader("Content-Type").startswith("application/json"):
                return json.loads(body)
            return body.decode()
        finally:
            client.close()

    def login(self):
        return self.request("/api/unlock", self.once, "POST")["session"]

    def test_anonymous_has_no_data(self):
        self.assertEqual(self.server.server_address[0],"127.0.0.1")
        for route in ["/api/bank","/api/index","/api/history/A01","/api/run/baseline-v1",
                      "/api/record/baseline-v1/A01/1","/api/compare/pages-a1/pages-b"]:
            self.assertEqual(self.request(route, expected=401),{})
            self.assertEqual(self.request(route, self.once, expected=401),{})
        for route in admin.STATIC:
            body = self.request(route)
            self.assertNotIn(self.once, body)
            self.assertNotIn("夜航排班", body)
            self.assertNotIn("baseline-v1", body)

    def test_one_time_entry_and_logout(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "login"
            file.touch()
            self.server.auth.entry = file
            token = self.login()
            self.assertFalse(file.exists())
        self.request("/api/unlock", self.once, "POST",401)
        self.request("/api/bank", token)
        self.request("/api/lock", token, "POST")
        self.request("/api/bank", token, expected=401)
        self.request("/api/unlock", self.once, "POST",401)

    def test_expired_entry_and_session(self):
        with patch("admin.time.monotonic",return_value=self.server.auth.expires+1):
            self.assertIsNone(self.server.auth.unlock(self.once))
        token = self.login()
        self.server.auth.expires=0
        self.request("/api/bank",token,expected=401)

    def test_fixed_host_and_origin(self):
        self.request("/api/unlock",self.once,"POST",403,Origin="https://example.invalid")
        token = self.login()
        self.request("/api/bank",token,expected=403,Host="outside.invalid")
        self.request("/api/bank",token,expected=403,Origin="null")

    def test_no_owner_or_mutation_routes(self):
        token=self.login()
        for route in ["/api/run/other","/api/record/pages-a1/A15/4","/api/record/pages-a1/A01/1",
                      "/api/run/../raw","/admin.py","/bank/answers.json","/api/grade","/api/pilot",
                      "/api/bank?other=1","/api/compare/a/b/extra"]:
            self.request(route,token,expected=404)
        for route in ["/api/run","/api/grade","/api/bank","/api/edit","/api/review"]:
            self.request(route,token,"POST",401)

    def test_authorized_archives_are_consistent(self):
        token=self.login()
        self.assertEqual(self.request("/api/bank",token),p.current_bank())
        index=self.request("/api/index",token)
        self.assertTrue(any(x["tag"] == "baseline-v1" for x in index["runs"]))
        self.assertEqual(self.request("/api/record/baseline-v1/K06/1",token)["id"],"K06")
        self.assertTrue(any(x["tag"] == "baseline-v1" for x in self.request("/api/history/K06",token)))
        self.assertEqual(self.request("/api/compare/pages-a1/pages-b",token)["groups"]["lost"],["A17","A18"])

    def test_reviewed_result_has_evidence_for_both_decisions(self):
        token = self.login()
        result = self.request("/api/run/baseline-v2",token)
        changes = result["revision"]["changed"]
        self.assertEqual(len(changes),3)
        for r in changes:
            self.assertEqual((r["id"],r["before"]["result"],r["after"]["result"]),("K34","fail","pass"))
        self.assertEqual(result["metrics"]["by_case"]["K34"]["passed"],3)

    def test_incomplete_batch_is_counted_but_not_viewable(self):
        token = self.login()
        with tempfile.TemporaryDirectory() as tmp, patch.object(p,"RUNS",Path(tmp)):
            run = Path(tmp)/"running"
            (run/"raw").mkdir(parents=True)
            p.write(run/"protocol.json",{"repeat":3,"questions":{"A01":"example","A02":"other"}})
            p.write(run/"raw"/"A01-1.json",{"id":"A01"})
            index=self.request("/api/index",token)
            self.assertEqual(index["pending"],[dict(tag="running",saved=1,expected=6)])
            self.assertEqual(index["invalid"],[])
            self.assertEqual(index["runs"],[])
            self.request("/api/run/running",token,expected=404)
            self.request("/api/record/running/A01/1",token,expected=404)

    def test_different_build_is_visible_but_cannot_be_compared(self):
        token = self.login()
        entry = self.request("/api/compare/front-v3/options-v3",token)
        self.assertEqual((entry["gate"],entry["incompatible"],entry["comparable"]),(2,["binary"],0))
        self.assertFalse(entry["costs"])

    def test_score_gain_cannot_hide_a_new_side_effect(self):
        token = self.login()
        pair = self.request("/api/compare/control-v3/options-v3",token)
        self.assertEqual(pair["gate"],1)
        self.assertEqual(pair["groups"]["gained"],["T13"])
        self.assertEqual(pair["groups"]["lost"],[])
        self.assertEqual(pair["groups"]["resolved_critical"],["T13"])
        self.assertEqual(pair["groups"]["new_critical"],["T23"])
        self.assertIn("T23",pair["groups"]["stable_fail"])
        for tag,edits in (("control-v3",0),("options-v3",3)):
            scores=self.request("/api/run/"+tag,token)["metrics"]["by_case"]["T23"]
            self.assertEqual((scores["passed"],scores["edits"]),(0,edits))

    def test_history_of_a_handoff(self):
        token=self.login()
        rows=self.request("/api/history/J09",token)
        saved=next(x for x in rows if x["tag"]=="current-v3")
        self.assertTrue(saved["same"])
        self.assertEqual(saved["stats"]["passed"],0)
        notes=self.request("/api/record/current-v3/J02/2",token)
        self.assertNotEqual(notes["tasks"][0]["entry"]["task"],notes["prior"]["original"]["entry"]["task"])
        self.assertEqual(notes["prior"]["after_handoff"],notes["prior"]["reviewed"])

    def test_corruption_after_first_read_is_rechecked(self):
        import shutil
        token = self.login()
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"archived"
            shutil.copytree(p.directory("pages-a1"),dest)
            with patch.object(p,"RUNS",Path(tmp)):
                self.request("/api/run/archived",token)
                file = dest/"raw"/"A17-1.json"
                file.write_bytes(file.read_bytes()+b"\n")
                self.request("/api/run/archived",token,expected=404)
                self.assertEqual(self.request("/api/index",token)["invalid"],["archived"])


if __name__ == "__main__":
    unittest.main()
