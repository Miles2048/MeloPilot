import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from browser_worker import WebLibrary
from music_mcp.reports import collect, library_rows, publish, render
from tests.test_integration import MockPage, song


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [dict(id="x", name="A&B", artist="<artist>", url="javascript:alert(1)", isrc="X")]
        self.lists = [dict(id="a",name="First"),dict(id="b",name="Second")]

    def read(self, op, **args):
        if op=="list_playlists":
            return dict(items=self.lists,total=2,next_offset=None)
        self.assertEqual(op,"get_playlist_tracks")
        return self.tracks

    def test_library_pages(self):
        page = MockPage([dict(data=[song("i.a")],next="next",meta=dict(total=2))],
                        [dict(data=[song("i.b")],meta=dict(total=2))])
        rows = library_rows(WebLibrary(page).request)
        self.assertEqual([t["id"] for t in rows],["i.a","i.b"])
        self.assertEqual(page.paths[-1],"/v1/me/library/songs?limit=100&offset=1")

    def test_partial_or_repeated_result(self):
        for more in (True, False):
            with self.assertRaises(ValueError):
                library_rows(Mock(return_value=dict(items=self.tracks,total=2,more=more)))

    def test_selected_and_excluded(self):
        for scope, ids, exclude in [("selected",["b"],[]),("all_playlists",[],["a"])]:
            d = collect(self.read,scope,ids,exclude)
            self.assertEqual([g["name"] for g in d["groups"]],["Second"])
        with self.assertRaises(ValueError):
            collect(self.read,"selected",[],[])
        with self.assertRaises(ValueError):
            collect(self.read,"selected",["bad"],[])
        with self.assertRaises(ValueError):
            collect(self.read,"library",["a"],[])

    def test_dedup_and_safe_html(self):
        d = collect(self.read,"all_playlists",[],[])
        self.assertEqual((d["positions"], d["count"], d["shared"][0]["playlists"]),(2,1,2))
        page = render(d,"<script>","</p>",[],[],"today")
        for unsafe in ("<script>","javascript:","<artist>"):
            self.assertNotIn(unsafe,page)
        self.assertIn("A&amp;B",page)
        with self.assertRaises(ValueError):
            render(d,"title","letter",["only one"],[],"today")
        with tempfile.TemporaryDirectory() as folder:
            a,b=[publish(page,Path(folder)) for _ in range(2)]
            self.assertNotEqual(a,b)
            if os.name != "nt":
                self.assertEqual(a.stat().st_mode & 0o777,0o600)

    def test_empty(self):
        self.tracks=[]
        with self.assertRaisesRegex(ValueError,"NO_TRACKS"):
            collect(self.read,"all_playlists",[],[])

    def test_group_recommendations(self):
        from music_mcp.reports import recommendations
        read = Mock(return_value=[dict(id="2"),dict(id="1")])
        out = recommendations(read, [["1","2"],[],["1"]])
        self.assertEqual(out, [[dict(id="1"),dict(id="2")],[],[dict(id="1")]])
        read.assert_called_once_with("get_track_details",catalog_ids=["1","2"])
        with self.assertRaises(ValueError):
            recommendations(read,[["3"]])
