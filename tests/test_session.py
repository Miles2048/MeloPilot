import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

from playwright.sync_api import TimeoutError as BrowserTimeout, Error as BrowserError
import auth
import browser_worker as bw
import server
from tests.test_integration import MockPage

STATUS = {"operation": "get_status", "params": {}}


class BrowserTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "chrome").mkdir()
        self.enterContext(patch.object(bw, "CONFIG_DIR", root))
        self.enterContext(patch.object(bw, "channel", return_value="chrome"))
        self.pages = []

        @contextmanager
        def open_page():
            page = Mock()
            page.is_closed.return_value = False
            page.evaluate.side_effect = lambda script, *args: True if args else "cn"
            self.pages.append(page)
            try:
                yield page
            finally:
                page.close()

        self.enterContext(patch.object(bw, "music_page", open_page))
        self.session = bw.BrowserSession()
        self.addCleanup(self.session.close)

    def status(self):
        return bw.handle(STATUS, False, self.session)

    def test_idle_release_and_reopen(self):
        self.assertFalse(self.status()["result"]["browser_reused"])
        self.assertTrue(self.status()["result"]["browser_reused"])
        self.assertEqual(len(self.pages), 1)
        self.session.last_used -= 91
        self.session.release_if_idle()
        self.pages[0].close.assert_called_once()
        self.assertEqual(self.status()["result"]["browser_starts"], 2)

    def test_profile_handoff(self):
        self.status()
        self.session.marker.touch()
        self.session.release_if_idle()
        self.pages[0].close.assert_called_once()
        self.assertFalse(self.status()["result"]["browser_reused"])

    def test_expired_drops_page_and_next_read_reopens(self):
        self.status()
        self.pages[0].wait_for_function.side_effect = BrowserTimeout("private")
        self.assertEqual(self.status(), {"error": "AUTH_EXPIRED"})
        self.assertIsNone(self.session.page)
        self.assertEqual(self.status()["result"]["browser_starts"], 2)

    def test_status_uses_library_and_classifies_denials(self):
        for status, expected in [(401,"AUTH_REQUIRED"), (403,"LIBRARY_FORBIDDEN")]:
            page = MockPage([{"status":status, "errors":[{"title":"private"}]}])
            with self.assertRaisesRegex(RuntimeError, "^"+expected+"$"):
                bw.WebLibrary(page).request("check_access")
        page = MockPage([{"data":[]}])
        self.assertTrue(bw.WebLibrary(page).request("check_access"))
        self.assertEqual(page.paths, ["/v1/me/library/playlists?limit=1"])

    def test_login_requires_access_probe(self):
        page = Mock()
        page.is_closed.return_value = False
        page.evaluate.side_effect = [False, True, BrowserError("AUTH_REQUIRED"), True, True]
        self.assertEqual(auth.wait_for_login(page), "ready")
        self.assertEqual(page.evaluate.call_count, 5)
        page.is_closed.return_value = True
        self.assertEqual(auth.wait_for_login(page), "cancelled")
        self.assertEqual(auth.wait_for_login(page, timeout=0), "timeout")

    def test_worker_errors_do_not_resubmit(self):
        with patch.object(bw, "execute", side_effect=BrowserError("internal detail")) as run:
            reply = bw.handle({"operation":"apply_playlist_change"}, True, self.session)
            self.assertEqual(reply, {"error":"BROWSER_UNAVAILABLE"})
            run.assert_called_once()


class StatusTools(unittest.IsolatedAsyncioTestCase):
    async def call(self, app, name):
        return json.loads((await app.call_tool(name, {}))[0][0].text)

    async def test_login_expired_and_explicit_login_only_once(self):
        app = server.build_server(offline=False, manage=True)
        with patch.object(server.WorkerClient, "call", side_effect=RuntimeError("AUTH_EXPIRED")), \
             patch.object(server.subprocess, "Popen") as launch:
            launch.return_value.poll.return_value = None
            status = await self.call(app, "get_status")
            self.assertEqual(status["state"], "login_expired")
            self.assertEqual(status["next_step"], "start_login")
            launch.assert_not_called()
            for _ in range(2):
                self.assertEqual((await self.call(app, "start_login"))["state"], "login_in_progress")
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-1], "--login")

    async def test_denied_or_ready_never_opens_login(self):
        app = server.build_server(offline=False, manage=True)
        with patch.object(server.WorkerClient, "call", side_effect=[
                RuntimeError("LIBRARY_FORBIDDEN"), {"state":"ready"}, TimeoutError("BROWSER_TIMEOUT")]), \
             patch.object(server.subprocess, "Popen") as launch:
            for state in ("access_denied","ready","unavailable"):
                self.assertEqual((await self.call(app,"start_login"))["state"],state)
            launch.assert_not_called()
