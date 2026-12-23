import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import playwright
from mcp.server.fastmcp.exceptions import ToolError
from playwright.sync_api import Error as BrowserError

import auth
import browser_worker
import server
from music_mcp.library import read
from music_mcp.insights import TOOLS
from tests.stdio import READ_ONLY, ROOT, connect

FIXTURE = json.loads((ROOT / "tests/fixtures/gta_vi.json").read_text(encoding="utf-8"))
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if os.name == "nt" else "node")


class MockPage:
    """Playwright interface with canned GET responses and the real MusicKit JS."""

    def __init__(self, *replies):
        self.replies = iter(replies)
        self.paths = []

    def evaluate(self, script, arg=None):
        if arg is None:
            return "cn"
        if script != browser_worker.MUSICKIT:
            raise AssertionError("Expected the fixed MusicKit function")
        raw = subprocess.check_output(
            [NODE, ROOT / "tests/musickit_stub.cjs"],
            input=json.dumps(dict(request=arg, replies=next(self.replies))).encode(), timeout=10,
        )
        output = json.loads(raw)
        self.paths.extend(output["paths"])
        if "error" in output:
            raise BrowserError(output["error"])
        return output["result"]


def song(id_, title="Song", artist="Artist", kind="library-songs", **extra):
    return dict(id=id_, type=kind, attributes=dict(name=title, artistName=artist, **extra))


def linked(library_id, catalog_id):
    return dict(id=library_id, relationships={"catalog": {"data": [{"id": catalog_id}]}})


class UpstreamTests(unittest.TestCase):
    def test_batch_mapping_keeps_missing_duplicates_and_order(self):
        tracks = [song(str(i)) for i in range(26)] + [song("5")]
        page = MockPage([{"data": tracks}, {"json": {"data": [
            linked(str(i), str(i + 100)) for i in reversed(range(25)) if i != 8
        ]}}, {"data": [linked("25", "125")]}])
        rows = browser_worker.WebLibrary(page).get_playlist_tracks("p.demo")
        self.assertEqual(len(page.paths), 3)
        self.assertIn("ids=25&include=catalog", page.paths[-1])
        self.assertEqual([r["catalog_id"] for r in rows],
                         [str(i + 100) if i != 8 else None for i in range(26)] + ["105"])
        self.assertEqual([r["index"] for r in rows], list(range(1, 28)))

    def test_catalog_bridge_preserves_isrc_and_version_choice(self):
        target = song("1582910596", "Danza Kuduro", "Don Omar", "songs",
                      isrc="USUM71020778", durationInMillis=198787)
        source = dict(target, id="1776033041")
        page = MockPage(
            [{"data": [song("i.demo", "Danza Kuduro", "Don Omar")]},
             {"data": [linked("i.demo", target["id"])]}],
            [{"data": []}], [{"data": [source]}], [{"data": [target]}],
        )
        report = read(browser_worker.WebLibrary(page), "get_playlist_tracks", {
            "playlist_id": "p.demo", "expected_ids": [source["id"]], "source_storefront": "us",
        })
        self.assertTrue(report["verified"])
        self.assertEqual(report["status"], {"same_recording": 1})
        self.assertEqual(page.paths[-3:], [
            "/v1/catalog/cn/songs?ids=1776033041", "/v1/catalog/us/songs?ids=1776033041",
            "/v1/catalog/cn/songs?filter[isrc]=USUM71020778",
        ])

    def test_unmapped_is_incomplete_even_when_library_id_looks_like_catalog_id(self):
        page = MockPage([{"data": [song("42")]}, {"data": []}],
                        [{"data": [song("42", kind="songs")]}])
        report = read(browser_worker.WebLibrary(page), "get_playlist_tracks", {
            "playlist_id": "p.demo", "expected_ids": ["42"], "source_storefront": "us",
        })
        self.assertFalse(report["verified"])
        self.assertEqual(report["unmapped"], [1])
        self.assertEqual(report["verification_level"], "incomplete")

    def test_name_filter_runs_after_pagination(self):
        item = dict(id="p.demo", attributes={"name": "GTA VI"})
        page = MockPage([{"data": [dict(id=str(i), attributes={"name": "Other"}) for i in range(100)]},
                         {"json": {"data": [item]}}])
        self.assertEqual(browser_worker.WebLibrary(page).get_my_playlists("GTA VI"),
                         [{"id": "p.demo", "name": "GTA VI"}])
        self.assertTrue(page.paths[1].endswith("offset=100"))

    def test_incomplete_pages_never_become_empty_success(self):
        for reply in ({"unexpected": []}, {"data": [], "next": "more"}, {"data": [], "meta": {"total": 1}}):
            with self.subTest(reply=reply), self.assertRaisesRegex(RuntimeError, "INCOMPLETE_PAGE"):
                browser_worker.WebLibrary(MockPage([reply])).get_my_playlists("GTA VI")

    def test_repeated_next_cursor_aborts(self):
        reply = {"data": [{"id": "p.demo", "attributes": {"name": "GTA VI"}}], "next": "same"}
        page = MockPage([reply, reply])
        with self.assertRaisesRegex(RuntimeError, "INCOMPLETE_PAGE"):
            browser_worker.WebLibrary(page).get_my_playlists("GTA VI")
        self.assertEqual(len(page.paths), 2)

    def test_search_uses_actual_storefront_and_upstream_space_encoding(self):
        page = MockPage([{"json": {"results": {"songs": {"data": [song("10", kind="songs")]}}}}])
        self.assertEqual(browser_worker.WebLibrary(page).search_songs("A & B", 1)[0]["id"], "10")
        self.assertEqual(page.paths, ["/v1/catalog/cn/search?term=A+%26+B&types=songs&limit=1"])

    def test_worker_never_runs_unknown_operations(self):
        with patch.object(browser_worker, "music_page") as browser:
            with self.assertRaisesRegex(ValueError, "UNSUPPORTED_OPERATION"):
                browser_worker.execute({"operation": "delete_playlist", "params": {}})
            browser.assert_not_called()

    def test_missing_profile_never_launches_or_logs_in(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {
            "HOME": home, "USERPROFILE": home, "APPLE_MUSIC_BROWSER_CHANNEL": "chrome",
        }):
            with self.assertRaisesRegex(RuntimeError, "AUTH_REQUIRED"):
                server.run_in_browser("get_my_playlists", {"name": "GTA VI"})
            self.assertFalse((Path(home) / ".config/melopilot").exists())

    def test_invalid_channel(self):
        with patch.dict(os.environ, {"APPLE_MUSIC_BROWSER_CHANNEL": "safari"}):
            with self.assertRaisesRegex(ValueError, "INVALID_BROWSER"):
                auth.channel()

    def test_worker_errors_are_redacted(self):
        with patch.object(subprocess, "Popen", side_effect=OSError("private data")):
            with self.assertRaisesRegex(RuntimeError, "^BROWSER_WORKER_FAILED$"):
                server.run_in_browser("search_songs", {})


class IntegratedServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_regression_over_stdio(self):
        async with connect(ROOT / "server.py") as (client, _, names):
            self.assertCountEqual(names, READ_ONLY)
            result = await client.call_tool("get_playlist_tracks", {
                "playlist_id": "offline-gta-vi", "expected_ids": FIXTURE["source_ids"],
                "source_storefront": "us",
            })
            self.assertFalse(result.isError)
            report = json.loads(result.content[0].text)
            self.assertTrue(report["verified"])
            self.assertEqual(report["status"], {"exact_id": 16, "same_recording": 2})
            self.assertEqual([d["selected"]["id"] for d in report["decisions"]],
                             FIXTURE["expected_target_ids"])

    async def test_web_whitelist_and_validation_before_browser(self):
        app = server.build_server(offline=False)
        self.assertCountEqual([t.name for t in await app.list_tools()], READ_ONLY | TOOLS | {"get_status"})
        with patch.object(server, "run_in_browser") as worker:
            for name, params in [
                ("create_playlist", {}), ("get_my_playlists", {}),
                ("get_playlist_tracks", {"playlist_id": "p.demo", "expected_ids": ["1"]}),
                ("get_playlist_tracks", {"playlist_id": "p.demo", "expected_ids": ["1&2"],
                                         "source_storefront": "us"}),
            ]:
                with self.assertRaises(ToolError):
                    await app.call_tool(name, params)
            worker.assert_not_called()
