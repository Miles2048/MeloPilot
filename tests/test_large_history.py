import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from browser_worker import WebLibrary
from music_mcp.operations import Changes, Refused, journal
from music_mcp.provider import FakeProvider, Track
from tests.test_integration import MockPage, song, linked
from tests.test_management import Library


class LargeAndHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"ops.sqlite"
        self.lib = Library()
        self.ids = [str(i) for i in range(1, 1002)]
        self.lib.provider = FakeProvider({"cn":[Track(i,"Title "+i,"Artist") for i in self.ids]})
        self.ops = self.connect()

    def connect(self, scope="one"):
        db = journal(self.path)
        self.addCleanup(db.close)
        return Changes(self.lib, db, scope, Mock(side_effect=AssertionError), mode=lambda:"auto", delays=(0,))

    def test_read_pagination_and_batch_order(self):
        for n in (100,101,200,501,1000):
            ids = self.ids[:n]
            replies = []
            for i in range(0,n,100):
                page = dict(data=[song(x) for x in ids[i:i+100]],meta=dict(total=n))
                if i+100<n:
                    page["next"]=str(i+100)
                replies.append(page)
            for i in range(0,n,25):
                replies.append(dict(data=[linked(x,x) for x in reversed(ids[i:i+25])]))
            mock = MockPage(replies)
            self.assertEqual([t["catalog_id"] for t in WebLibrary(mock).get_playlist_tracks("p.demo")],ids)
            self.assertEqual(len(mock.paths), len(replies))

    def test_1000_tracks_modify_and_history(self):
        pid="p.created"
        for i,(tool,args) in enumerate([
            ("create_playlist",dict(name="large",catalog_ids=self.ids[:1000])),
            ("add_songs_to_playlist",dict(playlist_id=pid,catalog_ids=self.ids[1000:])),
            ("rename_playlist",dict(playlist_id=pid,name="renamed")),
            ("remove_song_from_playlist",dict(playlist_id=pid,position=101,catalog_id="101")),
        ]):
            key=self.ops.prepare(tool,**args)["plan_id"]
            self.assertTrue(self.ops.apply(key,str(i))["verified"])
            self.assertTrue(self.connect().apply(key,str(i))["verified"])
        self.assertEqual(self.lib.writes,4)
        self.assertEqual(self.lib.lists[pid][1],self.ids[:100]+self.ids[101:])
        page=self.ops.history(limit=2)
        self.assertEqual([i["action"] for i in page["items"]],["remove","rename"])
        second=self.ops.history(before=page["next_before"],limit=2)
        self.assertEqual([i["action"] for i in second["items"]],["append","create"])
        self.assertIsNone(second["next_before"])
        self.assertNotIn("catalog_id",json.dumps(second))
        self.assertFalse(self.connect("two").history()["items"])

    def test_crash_recovery_after_restart_no_write(self):
        key=self.ops.prepare("rename_playlist",playlist_id="p.demo",name="updated")["plan_id"]
        self.assertFalse(self.ops.history()["items"])
        self.assertEqual(len(self.ops.history(include_previews=True)["items"]),1)
        with self.ops.db:
            self.ops.db.execute("UPDATE changes SET state='submitting',request_id='req' WHERE plan_id=?",(key,))
        ops=self.connect()
        item=ops.recover_pending()["items"][0]
        self.assertEqual(item["issue"],"UNCHANGED")
        self.lib.lists["p.demo"][0]="updated"
        self.assertTrue(ops.recover_pending()["items"][0]["verified"])
        self.assertFalse(ops.recover_pending()["items"])
        self.assertEqual([e["state"] for e in ops.status(key)["events"]],
                         ["prepared","submitting","outcome_unknown","verified"])
        self.assertEqual(self.lib.writes,0)

    def test_partial_update_is_never_resubmitted(self):
        key=self.ops.prepare("add_songs_to_playlist",playlist_id="p.demo",catalog_ids=self.ids[:101])["plan_id"]
        self.lib.fail="before"
        self.ops.apply(key,"req")
        self.lib.lists["p.demo"][1].extend(self.ids[:100])
        self.assertEqual(self.connect().recover_pending()["items"][0]["issue"],"TRACK_MISMATCH")
        self.assertEqual(self.ops.status(key)["missing"],{"101":1})
        self.assertEqual(self.lib.writes,1)

    def test_limits(self):
        for args in [dict(before=-1),dict(limit=51),dict(limit=0)]:
            with self.assertRaises(Refused):
                self.ops.history(**args)
        with self.assertRaises(Refused):
            self.ops.recover_pending(limit=6)
