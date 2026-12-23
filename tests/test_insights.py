import unittest
from unittest.mock import Mock
from music_mcp.insights import discover, stats, overlaps, lookup
from music_mcp.operations import Changes, Refused, journal
from tests.test_management import Library, NEW
from tests.test_integration import MockPage, song, linked
from browser_worker import WebLibrary
from tempfile import TemporaryDirectory
from pathlib import Path


class InsightTests(unittest.TestCase):
    def test_discovery_and_fuzzy(self):
        rows = [dict(id=str(i), name=n) for i,n in enumerate(["PLAYLIST.ABC","playlist.xyz","中文", "中文"])]
        self.assertEqual(discover(rows, "playlst abc", 0, 1)["items"], rows[:1])
        self.assertEqual(discover(rows, "中文", 0, 1)["next_offset"], 1)
        self.assertEqual(discover(rows, "", 2, 10)["items"], rows[2:])

    def test_catalog_enrichment(self):
        link = linked("i.demo", "123")
        link["relationships"]["catalog"]["data"][0]["attributes"] = dict(
            genreNames=["Jazz","Music"],releaseDate="1965-04-02",isrc="test")
        page = MockPage([{"data":[song("i.demo")]},{"data":[link]}])
        rows = WebLibrary(page).get_playlist_tracks("p.demo")
        self.assertEqual(stats(rows)["genres"], [("Jazz",1)])
        self.assertEqual(stats(rows)["decades"], [(1960,1)])
        self.assertEqual(stats([])["count"],0)

    def test_duplicate_recordings(self):
        def track(i, code):
            return dict(index=1,name="n",artist="a",catalog_id=i,isrc=code)
        groups = [("a",[track("1","xx"),track("1","xx")]),("b",[track("2","xx")]),
                  ("c",[track("2",None),track(None,None)])]
        self.assertEqual(len(overlaps(groups)[0]),4)
        self.assertEqual(overlaps(groups[:1]),[])

    def test_details_preserve_absent_positions(self):
        lib=Mock()
        lib.request.return_value=[dict(id="23")]
        self.assertEqual(lookup(lib,"get_track_details",dict(catalog_ids=["22","23","23"])),
                         [dict(id="22",missing=True),dict(id="23"),dict(id="23")])

    def test_ambiguous_match_never_selected(self):
        lib=Mock()
        lib.search_songs.return_value=[dict(id=i,name="Song",artist="Band",isrc=i) for i in ("1","2")]
        data=lookup(lib,"resolve_tracks",dict(tracks=[dict(title="song",artist="Band")]))
        self.assertIsNone(data[0]["selected"])
        lib.submit.assert_not_called()

    def test_unmapped_prefix_preserves_members_and_blocks_changes(self):
        with TemporaryDirectory() as d:
            db=journal(Path(d)/"db")
            self.addCleanup(db.close)
            lib=Library()
            read=lib.get_playlist_tracks
            def rows(pid):
                data=read(pid)
                data[0].update(type="library-songs",catalog_id=None)
                return data
            lib.get_playlist_tracks=rows
            ops=Changes(lib,db,"scope",Mock(),delays=(0,))
            def plan():
                return ops.prepare("add_songs_to_playlist",playlist_id="p.demo",catalog_ids=[NEW])["plan_id"]
            key=plan()
            lib.lists["p.demo"][1][0]="123"
            with self.assertRaisesRegex(Refused,"STALE_PLAN"):
                ops.apply(key,"r1")
            self.assertTrue(ops.apply(plan(),"r2")["verified"])
            with self.assertRaisesRegex(Refused,"INCOMPLETE_SNAPSHOT"):
                ops.prepare("rename_playlist",playlist_id="p.demo",name="new")
