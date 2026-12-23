import asyncio
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from music_mcp.operations import Changes, MANAGEMENT, Refused, journal
from music_mcp.provider import FakeProvider
from music_mcp.confirmation import Declined, confirm
from server import build_server
from music_mcp.insights import TOOLS
from tests.stdio import READ_ONLY, ROOT, connect

IDS = ["1807108572", "1582910596", "254813665"]
NEW = "1442447970"


class Library:
    storefront = "cn"

    def __init__(self):
        self.provider = FakeProvider()
        self.lists = {"p.demo": ["test", IDS.copy()]}
        self.writes = 0
        self.fail = None

    def get_my_playlists(self, name):
        return [{"id": i, "name": n} for i, (n, _) in self.lists.items() if name == n]

    def playlist_meta(self, pid):
        return {"id": pid, "name": self.lists[pid][0]}

    def get_playlist_tracks(self, pid):
        return [{"index": n, "id": "i." + i, "catalog_id": i, "name": "Music", "artist": "Artist"}
                for n, i in enumerate(self.lists[pid][1], 1)]

    def prepare_removal(self, plan):
        pass

    def submit(self, plan):
        self.writes += 1
        if self.fail == "before":
            raise TimeoutError
        pid = plan["playlist_id"] or "p.created"
        action = plan["action"]
        if action == "create":
            self.lists[pid] = [plan["body"]["attributes"]["name"],
                               [x["id"] for x in plan["body"]["relationships"]["tracks"]["data"]]]
        elif action == "append":
            self.lists[pid][1].extend(x["id"] for x in plan["body"]["data"])
        elif action == "rename":
            self.lists[pid][0] = plan["body"]["attributes"]["name"]
        else:
            self.lists[pid][1].remove(plan["member"].removeprefix("i."))
        if self.fail == "after":
            raise TimeoutError
        if self.fail == "order":
            self.lists[pid][1].reverse()
        return pid


class ManagementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "op.sqlite"
        self.lib = Library()
        self.ask = Mock(return_value=True)
        self.changes = self.session()

    def session(self, scope="scope"):
        db = journal(self.path)
        self.addCleanup(db.close)
        return Changes(self.lib, db, scope, self.ask, mode=lambda: "safe", delays=(0,))

    def create(self, name="demo"):
        return self.changes.prepare("create_playlist", name=name, catalog_ids=IDS)["plan_id"]

    def append(self):
        return self.changes.prepare("add_songs_to_playlist", playlist_id="p.demo", catalog_ids=[NEW])["plan_id"]

    def test_all_four_through_tool_interface(self):
        async def run():
            app = build_server(self.lib, offline=True, manage=True, changes=self.changes)
            async def call(tool_name, **args):
                res = await app.call_tool(tool_name, args)
                return json.loads(res[0][0].text)
            for i, (tool, args) in enumerate([
                ("create_playlist", dict(name="demo", catalog_ids=IDS)),
                ("add_songs_to_playlist", dict(playlist_id="p.created", catalog_ids=[NEW])),
                ("rename_playlist", dict(playlist_id="p.created", name="new name")),
                ("remove_song_from_playlist", dict(playlist_id="p.created", position=4, catalog_id=NEW)),
            ]):
                plan = await call(tool, **args)
                self.assertEqual(plan["state"], "awaiting_confirmation")
                self.assertEqual(self.lib.writes, i)
                result = await call("apply_playlist_change", plan_id=plan["plan_id"], request_id=str(i))
                self.assertEqual(result["state"], "verified")
                self.assertTrue(result["order_verified"])
                self.assertEqual((await call("get_operation", plan_id=plan["plan_id"]))["state"], "verified")
            self.assertEqual(self.lib.lists["p.created"], ["new name", IDS])
            self.assertEqual(self.lib.lists["p.demo"], ["test", IDS])
            self.assertEqual(self.ask.call_count, 4)
        asyncio.run(run())

    def test_cancel_fail_closed(self):
        self.ask.return_value = False
        key = self.append()
        self.assertEqual(self.changes.apply(key, "a")["state"], "cancelled")
        self.ask.return_value = True
        self.assertEqual(self.changes.apply(key, "a")["state"], "cancelled")
        self.assertEqual(self.lib.writes, 0)

    def test_expired_and_scope_changed(self):
        key = self.append()
        with self.assertRaisesRegex(Refused, "PLAN_NOT_FOUND"):
            self.session("other").apply(key, "x")
        with patch("music_mcp.operations.time.time", return_value=10**12):
            with self.assertRaisesRegex(Refused, "EXPIRED_PLAN"):
                self.changes.apply(key, "x")
        self.ask.assert_not_called()

    def test_external_change_during_confirmation(self):
        key = self.append()
        def external(_):
            self.lib.lists["p.demo"][1].reverse()
            return True
        self.ask.side_effect = external
        with self.assertRaisesRegex(Refused, "STALE_PLAN"):
            self.changes.apply(key, "a")
        self.assertEqual(self.lib.writes, 0)

    def test_duplicate_and_name_conflict(self):
        with self.assertRaisesRegex(Refused, "NAME_CONFLICT"):
            self.create("test")
        with self.assertRaisesRegex(Refused, "DUPLICATE_TRACK"):
            self.changes.prepare("add_songs_to_playlist", playlist_id="p.demo", catalog_ids=[IDS[0]])
        key = self.create()
        self.lib.lists["p.external"] = ["demo", []]
        with self.assertRaisesRegex(Refused, "NAME_CONFLICT"):
            self.changes.apply(key, "a")
        self.assertEqual(self.lib.writes, 0)

    def test_duplicate_occurrence_or_wrong_position(self):
        self.lib.lists["p.demo"][1].append(IDS[0])
        for pos, code in [(1, "AMBIGUOUS_OCCURRENCE"), (2, "TRACK_MISMATCH"), (0, "INVALID_POSITION")]:
            with self.assertRaisesRegex(Refused, code):
                self.changes.prepare("remove_song_from_playlist", playlist_id="p.demo", position=pos, catalog_id=IDS[0])
        self.assertEqual(self.lib.writes, 0)

    def test_retry_across_clients_and_different_request(self):
        key = self.append()
        self.assertTrue(self.changes.apply(key, "same")["verified"])
        self.assertTrue(self.session().apply(key, "same")["verified"])
        with self.assertRaisesRegex(Refused, "PLAN_ALREADY_USED"):
            self.changes.apply(key, "changed")
        with self.assertRaisesRegex(Refused, "REQUEST_ID_CONFLICT"):
            self.changes.apply(self.create(), "same")
        self.assertEqual(self.lib.writes, 1)

    def test_response_lost_after_remote_commit(self):
        self.lib.fail = "after"
        key = self.create()
        self.assertTrue(self.changes.apply(key, "a")["verified"])
        self.assertTrue(self.session().apply(key, "a")["verified"])
        self.assertEqual(self.lib.writes, 1)

    def test_unknown_blocks_parallel_requests_then_recovers_by_reading(self):
        self.lib.fail = "before"
        key, other = self.append(), self.append()
        self.assertEqual(self.changes.apply(key, "first")["state"], "outcome_unknown")
        client = self.session()
        with self.assertRaisesRegex(Refused, "REQUEST_OR_TARGET_BUSY"):
            client.apply(other, "second")
        self.lib.lists["p.demo"][1].append(NEW)
        self.assertTrue(client.status(key)["verified"])
        self.assertEqual(self.lib.writes, 1)

    def test_two_clients_during_submit(self):
        key = self.append()
        client = self.session()
        submit = self.lib.submit
        def parallel(plan):
            self.assertFalse(client.apply(key, "a")["verified"])
            return submit(plan)
        self.lib.submit = parallel
        self.assertTrue(self.changes.apply(key, "a")["verified"])
        self.assertEqual(self.lib.writes, 1)

    def test_delayed_remove_blocks_rename_and_only_rechecks_original_request(self):
        self.lib.lists["p.demo"] = ["test Updated", IDS + [NEW]]
        key = self.changes.prepare("remove_song_from_playlist", playlist_id="p.demo",
                                   position=4, catalog_id=NEW)["plan_id"]
        with patch.object(self.lib, "submit", return_value="p.demo") as submit:
            result = self.changes.apply(key, "remove")
            self.assertEqual(result["state"], "outcome_unknown")
            self.assertEqual(result["extra"], {NEW: 1})
            self.assertEqual(result["missing"], {})
            client = self.session()
            self.assertEqual(client.apply(key, "remove")["state"], "outcome_unknown")
            rename = client.prepare("rename_playlist", playlist_id="p.demo", name="test")
            with self.assertRaisesRegex(Refused, "REQUEST_OR_TARGET_BUSY"):
                client.apply(rename["plan_id"], "rename")
            self.lib.lists["p.demo"][1].pop()
            self.assertTrue(client.status(key)["verified"])
            submit.assert_called_once()
        fresh = client.prepare("rename_playlist", playlist_id="p.demo", name="test")
        self.assertTrue(client.apply(fresh["plan_id"], "restore")["verified"])
        self.assertEqual(self.lib.lists["p.demo"], ["test", IDS])

    def test_order_mismatch_not_verified(self):
        self.lib.fail = "order"
        report = self.changes.apply(self.create(), "a")
        self.assertEqual(report["state"], "outcome_unknown")
        self.assertFalse(report["order_verified"])

    def pending_remove(self):
        self.lib.lists["p.demo"][1].append(NEW)
        key = self.changes.prepare("remove_song_from_playlist", playlist_id="p.demo",
                                   position=4, catalog_id=NEW)["plan_id"]
        self.lib.fail = "before"
        self.assertEqual(self.changes.apply(key, "r")["state"], "outcome_unknown")
        self.lib.fail = None
        return key

    def test_explicit_remove_recovery_once_across_sessions(self):
        key = self.pending_remove()
        with self.assertRaisesRegex(Refused, "INVALID_RECOVERY"):
            self.changes.recover_removal(key, "other")
        self.ask.return_value = Declined.CANCELLED
        result = self.changes.recover_removal(key, "r")
        self.assertEqual(result["recovery_declined"], "USER_CANCELLED")
        self.assertFalse(result["recovery_used"])
        self.assertEqual(self.lib.writes, 1)
        self.ask.return_value = True
        self.lib.fail = "before"
        for _ in range(2):
            result = self.session().dispatch("apply_playlist_change", dict(
                plan_id=key, request_id="r", retry_unverified_removal=True))
            self.assertEqual(result["state"], "outcome_unknown")
            self.assertTrue(result["recovery_used"])
        self.assertTrue(self.ask.call_args.args[0]["recovery"])
        self.assertEqual(self.lib.writes, 2)

    def test_recovery_rechecks_before_and_after_dialog(self):
        key = self.pending_remove()
        self.lib.lists["p.demo"][0] = "changed"
        with self.assertRaisesRegex(Refused, "STALE_PLAN"):
            self.changes.recover_removal(key, "r")
        self.assertEqual(self.ask.call_count, 1)
        self.lib.lists["p.demo"][0] = "test"
        def external(_):
            self.lib.lists["p.demo"][1].reverse()
            return True
        self.ask.side_effect = external
        with self.assertRaisesRegex(Refused, "STALE_PLAN"):
            self.changes.recover_removal(key, "r")
        self.assertEqual(self.lib.writes, 1)

    def test_recovery_already_applied_or_expired(self):
        key = self.pending_remove()
        with patch("music_mcp.operations.time.time", return_value=10**12):
            with self.assertRaisesRegex(Refused, "EXPIRED_PLAN"):
                self.changes.recover_removal(key, "r")
        self.lib.lists["p.demo"][1].pop()
        self.assertTrue(self.changes.recover_removal(key, "r")["verified"])
        self.assertEqual(self.lib.writes, 1)
        self.assertEqual(self.ask.call_count, 1)

    def test_recovery_verified_and_cannot_target_append(self):
        key = self.pending_remove()
        self.assertTrue(self.changes.recover_removal(key, "r")["verified"])
        self.assertEqual(self.lib.lists["p.demo"][1], IDS)
        append = self.append()
        self.lib.fail = "before"
        self.changes.apply(append, "append")
        with self.assertRaisesRegex(Refused, "INVALID_RECOVERY"):
            self.changes.recover_removal(append, "append")

    def test_dialog_decline_on_timeout(self):
        s = self.changes.status(self.create())
        with patch("sys.platform", "darwin"), patch("subprocess.run", side_effect=subprocess.TimeoutExpired("x", 45)):
            self.assertIs(confirm(s), Declined.TIMEOUT)

    def test_dialog_reason_persisted_without_submission(self):
        self.changes.confirm = confirm
        for i, (code, answer, reason) in enumerate([
            (0, "cancel", "USER_CANCELLED"),
            (0, "timeout", "CONFIRMATION_TIMEOUT"),
            (1, "cancel", "CONFIRMATION_UNAVAILABLE"),
            (0, "unexpected", "CONFIRMATION_UNAVAILABLE"),
        ]):
            key = self.append()
            reply = subprocess.CompletedProcess([], code, answer + "\n")
            with self.subTest(answer=answer, code=code), patch("sys.platform", "darwin"), \
                    patch("subprocess.run", return_value=reply):
                result = self.changes.apply(key, str(i))
                self.assertEqual(result["state"], "cancelled")
                self.assertEqual(result["reason"], reason)
                self.assertEqual(self.session().apply(key, str(i)), result)
        self.assertEqual(self.lib.writes, 0)

    def test_only_exact_dialog_approval_submits(self):
        self.changes.confirm = confirm
        reply = subprocess.CompletedProcess([], 0, "确认追加歌曲\n")
        with patch("sys.platform", "darwin"), patch("subprocess.run", return_value=reply):
            self.assertTrue(self.changes.apply(self.append(), "yes")["verified"])
        self.assertEqual(self.lib.writes, 1)

    def test_managed_stdio_and_legacy_read_only(self):
        async def run():
            async with connect(ROOT / "server.py", "--web", "--manage") as (_, _, names):
                self.assertCountEqual(names, MANAGEMENT | READ_ONLY | TOOLS | {"export_playlist_backup", "get_status", "start_login", "sync_music_cache", "prepare_music_report", "generate_music_report"})
            async with connect(ROOT / "readonly_server.py", "--web") as (_, _, names):
                self.assertCountEqual(names, READ_ONLY | TOOLS | {"get_status"})
        asyncio.run(run())
