import unittest
from unittest.mock import patch

from music_mcp.planner import preview
from music_mcp.provider import FakeProvider


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()

    def test_three_track_example_from_handoff(self):
        plan = preview(self.provider, ["1807108572", "1776033041", "254800938"], "us", "cn",
                       name="MCP-LAB-offline", folder_id="folder-demo")
        self.assertFalse(plan["write_performed"])
        self.assertEqual(plan["body"], {
            "attributes": {"name": "MCP-LAB-offline", "description": ""},
            "relationships": {
                "tracks": {"data": [{"id": i, "type": "songs"} for i in
                                    ["1807108572", "1582910596", "254813665"]]},
                "parent": {"data": [{"id": "folder-demo", "type": "library-playlist-folders"}]},
            },
        })
        self.assertFalse(self.provider.calls["search", "cn"])

    def test_append_preserves_repeats(self):
        plan = preview(self.provider, ["254800938", "254800938"], "us", "cn", playlist_id="demo")
        self.assertEqual(plan["body"]["data"], [{"id": "254813665", "type": "songs"}] * 2)
        self.assertFalse(plan["write_performed"])

    def test_timeout_produces_no_partial_body(self):
        with patch.object(self.provider, "by_isrc", side_effect=TimeoutError):
            plan = preview(self.provider, ["1807108572", "254800938"], "us", "cn", name="demo")
        self.assertNotIn("body", plan)
        self.assertEqual(plan["unresolved"], [{"position": 2, "status": "retryable_error"}])

    def test_ambiguous_target_rejected_before_lookup(self):
        with self.assertRaises(ValueError):
            preview(self.provider, ["1807108572"], "us", "cn", name="X", playlist_id="Y")
        self.assertFalse(self.provider.calls)
