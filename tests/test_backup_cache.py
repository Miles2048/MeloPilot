import os
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from music_mcp.cache import cached, synchronize
from music_mcp.operations import Changes, Refused, journal
from tests.test_management import Library, IDS, NEW


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=journal(Path(temp.name)/"operations.sqlite")
        self.addCleanup(self.db.close)
        self.lib=Library()
        self.manager=Changes(self.lib,self.db,"demo",Mock(return_value=True),mode=lambda:"smart",delays=(0,))
        self.pid="p.demo"
        self.metadata=dict(id=self.pid,name="test",modified="v1")
        self.lib.request=Mock(return_value=[self.metadata])

    def read(self,op,**p):
        return cached(self.db,"demo",self.lib,op,p)

    def execute(self,op,**p):
        return self.manager.dispatch(op,p)

    def commit(self,plan):
        key=plan["plan_id"]
        result=self.manager.apply(key,key)
        self.assertTrue(result["verified"])
        return key

    def undo(self,key,**args):
        return self.execute("undo_playlist_change",plan_id=key,**args)

    def test_cache_and_expiry(self):
        self.lib.get_playlist_tracks=Mock(wraps=self.lib.get_playlist_tracks)
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        self.assertEqual(synchronize(self.read)["reused"],1)
        self.assertEqual(self.lib.get_playlist_tracks.call_count,1)
        self.assertEqual(synchronize(self.read,force=True)["refreshed"],1)
        self.metadata["modified"]="v2"
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        with self.db:
            self.db.execute("UPDATE cached_lists SET fetched=0")
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        self.metadata["modified"]=None
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        self.lib.request.return_value=[]
        self.assertEqual(synchronize(self.read)["removed"],1)

    def test_cache_isolation(self):
        synchronize(self.read)
        with self.assertRaisesRegex(Refused,"LOGIN_CHANGED"):
            self.read("cache_one",scope="another")
        self.assertEqual(synchronize(lambda op,**p: cached(self.db,"another",self.lib,op,p))["refreshed"],1)

    def test_song_changes_and_incomplete_read(self):
        def refresh(rows,total):
            self.lib.request.return_value=dict(items=rows,total=total,more=False)
            return self.read("cache_library",refresh=True)
        a,b,c=[dict(id=i) for i in "abc"]
        self.assertEqual(refresh([a,b],2)["added"],2)
        self.assertEqual(refresh([a,b],2)["changed"],0)
        rows=[dict(b,name="renamed"),c]
        result=refresh(rows,2)
        self.assertEqual((result["added"],result["removed"],result["changed"]),(1,1,1))
        with self.assertRaises(ValueError):
            refresh([a],2)
        self.assertEqual(self.read("cache_library",refresh=False)["rows"],rows)
        with self.assertRaises(Refused):
            cached(self.db,"other",self.lib,"cache_library",dict(refresh=False))

    def test_automatic_backup_rename_undo(self):
        synchronize(self.read)
        key=self.commit(self.execute("rename_playlist",playlist_id=self.pid,name="new"))
        self.assertEqual(synchronize(self.read)["refreshed"],1)
        self.assertEqual(self.manager.status(key)["backup_id"],key)
        self.assertEqual(self.execute("get_playlist_backup",backup_id=key)["name"],"test")
        self.commit(self.undo(key))
        self.assertEqual(self.lib.lists[self.pid],["test",IDS])
        with self.assertRaisesRegex(Refused,"ALREADY_UNDONE"):
            self.undo(key)

    def test_batch_undo_and_duplicate_submission(self):
        self.lib.lists[self.pid][1]=IDS[:2]
        key=self.commit(self.execute("add_songs_to_playlist",playlist_id=self.pid,catalog_ids=[IDS[-1],NEW]))
        for step in [1,0]:
            plan=self.undo(key)
            self.assertEqual(plan["remaining_after_step"],step)
            self.assertTrue(plan["confirmation_required"])
            self.commit(plan)
            self.commit(plan)
        self.assertEqual(self.lib.lists[self.pid][1],IDS[:2])
        self.assertEqual(self.lib.writes,3)
        with self.assertRaisesRegex(Refused,"ALREADY_UNDONE"):
            self.undo(key)

    def test_restore_removed_tail(self):
        key=self.commit(self.execute("remove_song_from_playlist",playlist_id=self.pid,position=3,catalog_id=IDS[2]))
        self.commit(self.undo(key))
        self.assertEqual(self.lib.lists[self.pid][1],IDS)

    def test_middle_requires_explicit_strategy(self):
        key=self.commit(self.execute("remove_song_from_playlist",playlist_id=self.pid,position=2,catalog_id=IDS[1]))
        with self.assertRaisesRegex(Refused,"CHOOSE_APPEND"):
            self.undo(key)
        preview=self.execute("restore_playlist_backup",backup_id=key,new_name="copy")
        self.assertEqual(self.lib.writes,1)
        self.commit(preview)
        self.assertEqual(self.lib.lists["p.created"][1],IDS)
        self.commit(self.undo(key,allow_append_at_end=True))
        self.assertEqual(self.lib.lists[self.pid][1],[IDS[0],IDS[2],IDS[1]])

    def test_stale_and_scope_guards(self):
        key=self.commit(self.execute("add_songs_to_playlist",playlist_id=self.pid,catalog_ids=[NEW]))
        plan=self.undo(key)
        self.lib.lists[self.pid][1].reverse()
        with self.assertRaisesRegex(Refused,"UNDO_STALE"):
            self.undo(key)
        with self.assertRaisesRegex(Refused,"STALE_PLAN"):
            self.commit(plan)
        self.manager.scope="other"
        self.assertEqual(self.execute("list_playlist_backups")["items"],[])
        with self.assertRaisesRegex(Refused,"BACKUP_NOT_FOUND"):
            self.execute("get_playlist_backup",backup_id=key)

    def test_backup_survives_unknown(self):
        self.lib.fail="before"
        p=self.execute("rename_playlist",playlist_id=self.pid,name="maybe")
        result=self.manager.apply(p["plan_id"],"one")
        self.assertEqual(result["state"],"outcome_unknown")
        self.assertEqual(len(self.execute("get_playlist_backup",backup_id=result["backup_id"])["tracks"]),3)
        with self.assertRaisesRegex(Refused,"NOT_VERIFIED"):
            self.undo(p["plan_id"])

    def test_no_write_if_backup_fails(self):
        plan=self.execute("rename_playlist",playlist_id=self.pid,name="changed")
        self.db.execute("DROP TABLE backups")
        import sqlite3
        with self.assertRaises(sqlite3.OperationalError):
            self.commit(plan)
        self.assertEqual(self.lib.writes,0)

    def test_manual_and_pagination(self):
        for _ in range(2):
            b=self.execute("backup_playlist",playlist_id=self.pid)
        p=self.execute("list_playlist_backups",limit=1)
        self.assertEqual(p["items"][0]["backup_id"],b["backup_id"])
        self.assertEqual(len(self.execute("list_playlist_backups",before=p["next_before"])["items"]),1)
        self.assertEqual(self.lib.writes,0)

    def test_export_order_and_formula_text(self):
        from music_mcp.backups import export
        import csv
        data=dict(tracks=[dict(index=1,name="=1+1"),dict(index=2,name="夜,风")])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=Path(export(data,"json",root)["path"])
            self.assertEqual(json.loads(path.read_text()),data)
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
            with Path(export(data,"csv",root)["path"]).open() as f:
                rows=list(csv.reader(f))
                self.assertEqual([r[1] for r in rows[1:]],["'=1+1","夜,风"])
            with self.assertRaises(Refused):
                export(data,"../x",root)

    def test_never_undo_creation(self):
        key=self.commit(self.execute("create_playlist",name="extra",catalog_ids=IDS))
        with self.assertRaisesRegex(Refused,"PLAYLIST_DELETE_UNSUPPORTED"):
            self.undo(key)

    def test_no_partial_restore(self):
        self.lib.lists[self.pid][1].append(IDS[0])
        backup=self.execute("backup_playlist",playlist_id=self.pid)
        with self.assertRaisesRegex(Refused,"UNIQUE_MAPPED"):
            self.execute("restore_playlist_backup",backup_id=backup["backup_id"],new_name="copy")
        self.assertEqual(self.lib.writes,0)

    def test_undo_cancelled(self):
        key=self.commit(self.execute("add_songs_to_playlist",playlist_id=self.pid,catalog_ids=[NEW]))
        self.manager.confirm.return_value=False
        plan=self.undo(key)
        self.assertEqual(self.manager.apply(plan["plan_id"],"cancel")["state"],"cancelled")
        self.assertEqual(self.lib.writes,1)
        self.assertEqual(len(self.execute("list_playlist_backups")["items"]),1)
