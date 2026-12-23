import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from music_mcp.operations import Refused
from music_mcp.removal import REMOVE, classify_response, open_removal
from tests.test_management import IDS, Library
from music_mcp.operations import Changes, journal
from pathlib import Path
from tempfile import TemporaryDirectory


class RemovalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library()
        db = journal(Path(tmp.name) / "db")
        self.addCleanup(db.close)
        self.ops = Changes(self.lib, db, "test", Mock(return_value=True), delays=(0,))
        self.key = self.ops.prepare("remove_song_from_playlist", playlist_id="p.demo",
                                    position=3, catalog_id=IDS[2])["plan_id"]
        self.plan = json.loads(self.ops.load(self.key)["payload"])

    def test_no_broad_delete_label(self):
        for name in ["从资料库删除", "删除", "移除", "Delete from Library", "Delete Playlist",
                     "Remove from Playlist and Library", "从播放列表移除所有歌曲"]:
            self.assertIsNone(REMOVE.fullmatch(name))
        self.assertTrue(REMOVE.fullmatch("从播放列表移除"))
        self.assertTrue(REMOVE.fullmatch("Remove from Playlist"))

    def test_wrong_member_rejected_before_navigation(self):
        page = Mock()
        self.plan["member"] = self.plan["before"]["members"][0]
        with self.assertRaisesRegex(Refused, "TRACK_MISMATCH"):
            open_removal(page, self.plan, "authorized")
        page.goto.assert_not_called()

    def test_menu_failure_does_not_claim_or_submit(self):
        self.lib.prepare_removal = Mock(side_effect=Refused("REMOVE_MENU_UNAVAILABLE"))
        with self.assertRaisesRegex(Refused, "REMOVE_MENU_UNAVAILABLE"):
            self.ops.apply(self.key, "request")
        self.assertEqual(self.lib.writes, 0)
        self.assertIsNone(self.ops.load(self.key)["request_id"])

    def test_change_while_menu_open_aborts(self):
        self.lib.prepare_removal = lambda _: self.lib.lists["p.demo"][1].reverse()
        with self.assertRaisesRegex(Refused, "STALE_PLAN"):
            self.ops.apply(self.key, "request")
        self.assertEqual(self.lib.writes, 0)

    def test_only_scoped_response_metadata(self):
        url = "https://amp-api.music.apple.com/v1/me/library/playlists/p.demo/tracks"
        response = SimpleNamespace(request=SimpleNamespace(method="DELETE"), status=204,
                                   url=url+"?irrelevant=private")
        self.assertEqual(classify_response(response,self.plan),
                         {"method":"DELETE", "route":"tracks", "http_status":204})
        for other in (url.replace("p.demo", "p.demo2"), url.replace("apple.com", "apple.com.example"),
                      url.replace("/playlists/p.demo/tracks", "/songs/i.demo")):
            response.url = other
            self.assertIsNone(classify_response(response, self.plan))

    def test_success_status_does_not_replace_readback(self):
        receipt = {"method":"DELETE", "route":"tracks", "http_status":204}
        self.lib.removal_receipt = receipt
        self.lib.submit = Mock(return_value=None)
        result = self.ops.apply(self.key, "r")
        self.assertEqual(result["state"], "outcome_unknown")
        self.assertEqual(result["removal_receipt"], receipt)
        self.lib.lists["p.demo"][1].pop()
        result = self.ops.status(self.key)
        self.assertTrue(result["verified"])
        self.assertEqual(result["removal_receipt"], receipt)
        self.lib.submit.assert_called_once()
