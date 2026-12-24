"""Local development launcher contract, using only temporary test identities."""
import contextlib
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import cognition_dev as dev


class DevelopmentLauncher(unittest.TestCase):
    def test_workspace_modes(self):
        host = "http://127.0.0.1:43210/"
        self.assertEqual(dev.workspace(host, True), ("43210", ""))
        key = "b" * 32
        self.assertEqual(dev.workspace(host + "#" + key, False), ("43210", key))
        for line, atlas in [(host, False), (host + "#" + key, True), (host + "?view=other", True),
                            (host.replace("127.0.0.1", "example.org"), True),
                            (host.replace("43210", "65536"), True), (host + "#invalid", False)]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                dev.workspace(line, atlas)

    def test_no_open_tears_down_when_host_closes(self):
        out = io.StringIO()
        host = '{"sample":{},"reopened":1}\nhttp://127.0.0.1:43210/\n'
        with patch("sys.stdin", io.StringIO(host)), \
                patch.object(dev.webbrowser, "open") as browser, contextlib.redirect_stdout(out):
            dev.launch(atlas=True, auto_open=False)
        browser.assert_not_called()
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[-1].endswith("/?view=atlas"))
        entry = Path(lines[-2].split(" ", 1)[1])
        self.assertTrue(entry.is_absolute())
        self.assertFalse(entry.parent.exists())
        self.assertNotIn("/start#", out.getvalue())
        self.assertNotIn("reopened", out.getvalue())


class DevelopmentViewer(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.server = stack.enter_context(dev.admin.local())
        self.server.RequestHandlerClass = dev.DevHandler
        self.origin = "http://" + self.server.authority
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        self.key = "a" * 32
        self.entry = dev.private_entry(self.server, directory, "43210", self.key)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(self.server.shutdown)

    def request(self, path, status, token="", method="GET", origin=None):
        headers = {"X-Benchmark-Admin": token}
        if origin:
            headers["Origin"] = origin
        with contextlib.closing(http.client.HTTPConnection(self.server.authority, timeout=4)) as conn:
            conn.request(method, path, headers=headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return response.read()

    def test_private_bootstrap_and_independent_view(self):
        once = self.server.auth.once
        self.assertEqual(self.entry.stat().st_mode & 0o777, 0o600)
        self.assertIn(f"/start#{once}:43210:{self.key}", self.entry.read_text())
        for path in ("/start", "/from-workspace", "/development.js", "/development.css"):
            page = self.request(path, 200)
            self.assertNotIn(once.encode(), page)
            self.assertNotIn(self.key.encode(), page)
        self.assertIn(b"/development.js", self.request("/from-workspace", 200))
        self.assertNotIn(b"/development.js", self.request("/", 200))
        self.request("/from-workspace", 403, origin="http://127.0.0.1:43210")

    def test_workbench_and_workspace_permissions_are_separate(self):
        once = self.server.auth.once
        self.request("/api/bank", 401)
        self.request("/api/index", 401, self.key)
        self.request("/api/unlock", 403, once, "POST", "http://127.0.0.1:43210")
        self.assertTrue(self.entry.exists())
        response = self.request("/api/unlock", 200, once, "POST", self.origin)
        self.assertFalse(self.entry.exists())
        self.request("/api/unlock", 401, once, "POST", self.origin)
        session = json.loads(response)["session"]
        self.assertTrue(json.loads(self.request("/api/bank", 200, session))["cases"])
        self.request("/api/lock", 200, session, "POST", self.origin)
        self.request("/api/bank", 401, session)

    def test_expired_entry(self):
        self.server.auth.expires = 0
        self.request("/api/unlock", 401, self.server.auth.once, "POST", self.origin)


if __name__ == "__main__":
    unittest.main()
