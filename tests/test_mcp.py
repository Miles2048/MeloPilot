import json
import unittest
from unittest.mock import Mock

from mcp.server.fastmcp.exceptions import ToolError

from readonly_server import build_server
from tests.stdio import READ_ONLY, ROOT, connect

EXPECTED = json.loads((ROOT / "tests/fixtures/gta_vi.json").read_text(encoding="utf-8"))["expected_target_ids"]


class ReadOnlyTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_reads_and_denies_writes(self):
        async with connect(ROOT / "readonly_server.py") as (client, info, names):
            self.assertTrue(info.serverInfo.name.startswith("MeloPilot"))
            self.assertIn("offline", info.serverInfo.name)
            self.assertCountEqual(names, READ_ONLY)
            for tool in (await client.list_tools()).tools:
                self.assertTrue(tool.annotations.readOnlyHint)

            async def read(tool, **params):
                result = await client.call_tool(tool, params)
                self.assertFalse(result.isError)
                return json.loads(result.content[0].text)

            for name in ("create_playlist", "delete_playlist", "add_songs_to_playlist",
                         "reorder_playlist_tracks", "run_in_browser"):
                result = await client.call_tool(name, {})
                self.assertTrue(result.isError)
                self.assertIn("Unknown tool", result.content[0].text)
            song, = await read("search_songs", query="Tití", limit=1)
            self.assertEqual(song["name"], "Tití Me Preguntó")
            playlist, = await read("get_my_playlists")
            self.assertEqual(playlist, {"id": "offline-gta-vi", "name": "GTA VI"})
            tracks = await read("get_playlist_tracks", playlist_id=playlist["id"])
            self.assertEqual([t["id"] for t in tracks], EXPECTED)
            self.assertEqual([t["index"] for t in tracks], list(range(1, 19)))
            self.assertEqual([tracks[i]["name"] for i in (0, 4, 14, 17)],
                             ["Love Is A Long Road", "Crockett's Theme", "Danza Kuduro", "Conga"])

    async def test_disallowed_calls_never_reach_provider(self):
        library = Mock()
        app = build_server(library, offline=True)
        for name, params, error in [
            ("create_playlist", {"name": "offline-test", "songs": []}, "Unknown tool"),
            ("delete_playlist", {"playlist_id": "offline-test"}, "Unknown tool"),
            ("search_songs", {"query": "x", "limit": 26}, "INVALID_SEARCH"),
            ("get_playlist_tracks", {"playlist_id": "../invalid"}, "INVALID_PLAYLIST_ID"),
        ]:
            with self.assertRaisesRegex(ToolError, error):
                await app.call_tool(name, params)
        self.assertEqual(library.mock_calls, [])
