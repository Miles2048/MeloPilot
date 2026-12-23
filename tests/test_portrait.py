import tempfile
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch
from music_mcp.portrait import cover, movement, poster, mood_cards
from music_mcp.cache import initialize, sync_songs, timeline
from music_mcp.operations import journal
from music_mcp.reports import render, collect, sleeve


class PortraitTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=str(i),index=i+1,name="A&B",album="B" if i==3 else "A",
                          artist="Artist", release_date="1995",genres=["Rock"]) for i in range(4)]

    def read(self,op,**kwargs):
        if op=="cache_library":
            return {} if kwargs["refresh"] else dict(fetched=1,rows=self.rows)
        if op=="cache_index":
            return dict(items=[dict(name="mix",id="x"),dict(name="lab",id="y")],scope="s",removed=0)
        if op=="cache_one":
            return dict(hit=True,count=2,rows=self.rows[:2])
        raise AssertionError(op)

    def test_scopes(self):
        d=collect(self.read,"portrait",[],["y"],use_cache=True)
        self.assertEqual(d["count"],2)
        self.assertEqual(d["library"]["count"],4)
        self.assertEqual(d["library"]["outside"]["count"],1)
        self.assertEqual(d["excluded"],1)
        html=render(d,"Title","Letter",["note"],[],"2026",personality="A&B")
        self.assertIn("移开这张专辑",html)
        self.assertIn("A&amp;B",html)
        self.assertNotIn("lab</",html)

    def test_empty_playlist_scope_keeps_library(self):
        d=collect(self.read,"portrait",[],["x","y"],use_cache=True)
        self.assertEqual(d['groups'],[])
        self.assertIn("首收藏",render(d,"Title","Letter",None,[],"2026"))

    def test_no_external_artwork_requests(self):
        with patch("music_mcp.portrait.build_opener") as download:
            for url in ["http://is1-ssl.mzstatic.com/image/thumb/x", "https://is1-ssl.mzstatic.com.other/image/thumb/x",
                        "https://example.org/a.png","file:///any"]:
                self.assertEqual(cover(url),"")
            download.assert_not_called()

    def test_poster_does_not_publish_track_names(self):
        lib=collect(self.read,"library",[],[],use_cache=True)
        xml=poster(lib,"<hello>","2026",sleeve)
        ET.fromstring(xml)
        self.assertNotIn("A&amp;B",xml)
        self.assertIn("&lt;hello&gt;",xml)

    def test_mood_references(self):
        with self.assertRaises(ValueError):
            mood_cards([dict(label="ok",description="why",groups="2")],[dict(name="one")])
        self.assertIn("&lt;img",mood_cards([dict(label="<img>",description="why",groups="1")],[dict(name="ok")]))

    def test_snapshot_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=journal(Path(tmp)/"test.sqlite")
            initialize(db)
            with patch("music_mcp.cache.time.time",return_value=1713000000):
                sync_songs(db,"a",self.rows)
                sync_songs(db,"a",self.rows[:3])
            self.assertEqual(len(timeline(db,"a")),1)
            with patch("music_mcp.cache.time.time",return_value=1716000000):
                sync_songs(db,"a",self.rows[1:])
            a=timeline(db,"a")
            self.assertEqual((a[1]["added"],a[1]["removed"]),(1,1))
            self.assertEqual(timeline(db,"b"),[])
            self.assertIn("新增 1",movement(dict(history=a)))
            db.close()
