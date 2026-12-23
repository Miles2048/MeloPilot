import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from music_mcp.operations import Changes, Refused, journal
from music_mcp.permissions import FILE, read_mode, set_mode
from server import build_server
from tests.test_management import IDS, NEW, Library


class PermissionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = journal(self.folder / "ops.sqlite")
        self.addCleanup(self.db.close)
        self.ask = Mock(return_value=True)
        self.library = Library()
        self.changes = Changes(self.library, self.db, "local", self.ask,
                               mode=lambda: read_mode(self.folder), delays=(0,))

    def rename(self):
        return self.changes.prepare("rename_playlist", playlist_id="p.demo", name="new")

    def test_cli_persists_without_touching_real_profile(self):
        def cli(*args):
            return subprocess.check_output([sys.executable, "server.py", *args],
                                           env=dict(os.environ, HOME=str(self.folder), USERPROFILE=str(self.folder)), text=True).strip()
        self.assertEqual(cli("--show-mode"), "smart")
        for mode in ["auto", "safe", "smart"]:
            self.assertEqual(cli("--set-mode", mode), mode)
            self.assertEqual(cli("--show-mode"), mode)
        if os.name != "nt":
            self.assertEqual((self.folder / ".config/melopilot" / FILE).stat().st_mode & 0o777, 0o600)

    def test_invalid_settings_prompt(self):
        path = self.folder / FILE
        for bad in (b"", b"invalid", b"\xff", b"auto\nsafe"):
            path.write_bytes(bad)
            self.assertEqual(read_mode(self.folder), "safe")
        with self.assertRaises(ValueError):
            set_mode(self.folder, "invalid")
        self.assertTrue(self.rename()["confirmation_required"])

    def test_modes_through_mcp(self):
        async def exercise():
            app = build_server(self.library, manage=True, changes=self.changes)
            async def call(tool, **args):
                return json.loads((await app.call_tool(tool, args))[0][0].text)
            for mode, prompts in [("smart", [False, False, False, True]),
                                  ("safe", [True]*4), ("auto", [False]*4)]:
                if mode != "smart":
                    set_mode(self.folder, mode)
                self.library.lists.pop("p.created", None)
                for index, (tool, args) in enumerate([
                    ("create_playlist", dict(name="created", catalog_ids=IDS)),
                    ("add_songs_to_playlist", dict(playlist_id="p.created", catalog_ids=[NEW])),
                    ("rename_playlist", dict(playlist_id="p.created", name="changed")),
                    ("remove_song_from_playlist", dict(playlist_id="p.created", position=4, catalog_id=NEW)),
                ]):
                    self.ask.reset_mock()
                    before = self.library.writes
                    p = await call(tool, **args)
                    self.assertEqual(p["permission_mode"], mode)
                    self.assertEqual(p["confirmation_required"], prompts[index])
                    self.assertEqual(p["state"], "awaiting_confirmation" if prompts[index] else "ready_to_apply")
                    self.assertEqual(self.library.writes, before)
                    for _ in range(2):
                        result = await call("apply_playlist_change", plan_id=p["plan_id"],
                                            request_id=f"{mode}-{index}")
                        self.assertEqual(result["state"], "verified")
                    self.assertEqual(self.ask.call_count, int(prompts[index]))
                    self.assertEqual(self.library.writes, before+1)
        asyncio.run(exercise())

    def test_change_mode_invalidates_pending_plan_both_directions(self):
        for first, second in [("safe", "auto"), ("auto", "safe")]:
            set_mode(self.folder, first)
            key = self.rename()["plan_id"]
            set_mode(self.folder, second)
            self.assertEqual(self.changes.status(key)["state"], "permission_mode_changed")
            with self.assertRaisesRegex(Refused, "PERMISSION_MODE_CHANGED"):
                self.changes.apply(key, "r")
        self.ask.assert_not_called()
        self.assertEqual(self.library.writes, 0)

    def test_mode_changes_while_dialog_open(self):
        set_mode(self.folder, "safe")
        def switch(_):
            set_mode(self.folder, "auto")
            return True
        self.ask.side_effect = switch
        with self.assertRaisesRegex(Refused, "PERMISSION_MODE_CHANGED"):
            self.changes.apply(self.rename()["plan_id"], "r")
        self.assertEqual(self.library.writes, 0)

    def test_auto_still_checks_snapshot_and_duplicates(self):
        set_mode(self.folder, "auto")
        key = self.rename()["plan_id"]
        self.library.lists["p.demo"][1].reverse()
        with self.assertRaisesRegex(Refused, "STALE_PLAN"):
            self.changes.apply(key, "r")
        with self.assertRaisesRegex(Refused, "DUPLICATE_TRACK"):
            self.changes.prepare("add_songs_to_playlist", playlist_id="p.demo", catalog_ids=[IDS[0]])
        self.ask.assert_not_called()
        self.assertEqual(self.library.writes, 0)

    def test_auto_does_not_retry_unknown_removal_by_default(self):
        set_mode(self.folder, "auto")
        key = self.changes.prepare("remove_song_from_playlist", playlist_id="p.demo",
                                   position=3, catalog_id=IDS[2])["plan_id"]
        self.library.fail = "before"
        for _ in range(2):
            self.assertEqual(self.changes.apply(key, "r")["state"], "outcome_unknown")
        self.assertEqual(self.library.writes, 1)
        self.library.fail = None
        self.assertTrue(self.changes.recover_removal(key, "r")["verified"])
        self.assertEqual(self.library.writes, 2)
        self.ask.assert_not_called()
