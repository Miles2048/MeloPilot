"""Scoped read cache. Never a source for write plans, backups or verification."""
import json
import time

from .operations import require, ID
from .reports import library_rows


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cached_songs(
      scope TEXT, sid TEXT, pos INTEGER, payload TEXT, PRIMARY KEY(scope,sid));
    CREATE TABLE IF NOT EXISTS monthly_library(
        scope TEXT, month TEXT, fetched INTEGER, ids TEXT, PRIMARY KEY(scope,month));
    CREATE TABLE IF NOT EXISTS song_sync(scope TEXT PRIMARY KEY, fetched INTEGER);
    """)


def remember_month(db, scope, stamp, ids):
    month = time.strftime("%Y-%m", time.localtime(stamp))
    db.execute("INSERT OR REPLACE INTO monthly_library VALUES(?,?,?,?)",
               (scope,month,stamp,json.dumps(sorted(ids))))
    db.execute("""DELETE FROM monthly_library WHERE scope=? AND month NOT IN
               (SELECT month FROM monthly_library WHERE scope=? ORDER BY month DESC LIMIT 13)""",
               (scope,scope))


def timeline(db, scope):
    result = []
    previous = None
    for month, fetched, payload in db.execute(
            "SELECT month,fetched,ids FROM monthly_library WHERE scope=? ORDER BY month", (scope,)):
        ids = set(json.loads(payload))
        item = dict(month=month, count=len(ids), fetched=fetched)
        if previous is not None:
            item.update(added=len(ids-previous), removed=len(previous-ids))
        result.append(item)
        previous = ids
    return result


def sync_songs(db, scope, rows):
    # No per-library change token. Validate the entire paginated scan before
    # replacing changed records and pruning vanished IDs in one transaction.
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = {r[0]: (r[1],r[2]) for r in db.execute(
            "SELECT sid,pos,payload FROM cached_songs WHERE scope=?", (scope,))}
        stamp = db.execute("SELECT fetched FROM song_sync WHERE scope=?", (scope,)).fetchone()
        if stamp:
            remember_month(db, scope, stamp[0], old)
        added = changed = moved = 0
        for pos,row in enumerate(rows):
            key = row["id"]
            payload = json.dumps(row, ensure_ascii=False, sort_keys=True)
            prev = old.pop(key, None)
            if prev == (pos,payload):
                continue
            if not prev:
                added += 1
            elif prev[1] != payload:
                changed += 1
            else:
                moved += 1
                db.execute("UPDATE cached_songs SET pos=? WHERE scope=? AND sid=?", (pos,scope,key))
                continue
            db.execute("INSERT OR REPLACE INTO cached_songs VALUES(?,?,?,?)", (scope,key,pos,payload))
        db.executemany("DELETE FROM cached_songs WHERE scope=? AND sid=?", ((scope,k) for k in old))
        now = int(time.time())
        remember_month(db, scope, now, [r["id"] for r in rows])
        db.execute("INSERT OR REPLACE INTO song_sync VALUES(?,?)", (scope,now))
    return dict(total=len(rows), added=added, changed=changed, moved=moved, removed=len(old))


def cached(db, scope, lib, op, p):
    initialize(db)
    if op == "cache_library":
        if p["refresh"]:
            return sync_songs(db, scope, library_rows(lambda op, **k: lib.request(op, **k)))
        stamp = db.execute("SELECT fetched FROM song_sync WHERE scope=?", (scope,)).fetchone()
        require(stamp is not None,"SYNC_LIBRARY_FIRST")
        return dict(fetched=stamp[0], history=timeline(db,scope), rows=[json.loads(r[0]) for r in db.execute(
            "SELECT payload FROM cached_songs WHERE scope=? ORDER BY pos",(scope,))])
    if op == "cache_index":
        items = lib.request("list_playlists")
        ids = {t["id"] for t in items}
        require(len(ids)==len(items),"PLAYLISTS_CHANGED")
        with db:
            gone = {r[0] for r in db.execute("SELECT pid FROM cached_lists WHERE scope=?", (scope,))}-ids
            db.executemany("DELETE FROM cached_lists WHERE scope=? AND pid=?", ((scope,k) for k in gone))
        return dict(items=items, removed=len(gone), scope=scope)
    require(p["scope"] == scope, "LOGIN_CHANGED")
    item = p["item"]
    pid = item["id"]
    require(ID.fullmatch(pid), "INVALID_PLAYLIST_ID")
    stamp = json.dumps([item.get(k) for k in ("modified","name","count")])
    entry = db.execute("SELECT stamp,fetched,payload FROM cached_lists WHERE scope=? AND pid=?",
                       (scope,pid)).fetchone()
    hit = bool(entry and not p["force"] and item.get("modified") and entry[0]==stamp
               and 0 <= time.time()-entry[1] < 86400)
    if hit:
        rows = json.loads(entry[2])
    else:
        rows = lib.get_playlist_tracks(pid)
        require(all(r.get("index")==i and r.get("id") for i,r in enumerate(rows,1)), "INCOMPLETE_PAGE")
        with db:
            db.execute("INSERT OR REPLACE INTO cached_lists VALUES(?,?,?,?,?)",
                       (scope,pid,stamp,int(time.time()),json.dumps(rows,ensure_ascii=False)))
    return dict(hit=hit, count=len(rows), rows=rows if p["include"] else [])


def synchronize(read, *, ids=None, exclude=(), force=False, include=False):
    index = read("cache_index")
    lookup = {t["id"]:t for t in index["items"]}
    for keys in (ids or [], exclude):
        if len(set(keys)) != len(keys) or set(keys)-lookup.keys():
            raise ValueError("CHECK_PLAYLIST_IDS")
    groups = []
    hits = count = 0
    for pid in (ids if ids is not None else lookup):
        if pid in exclude:
            continue
        item = lookup[pid]
        result = read("cache_one", item=item, scope=index["scope"], force=force, include=include)
        hits += result["hit"]
        count += result["count"]
        groups.append((item["name"],result["rows"]))
    return groups if include else dict(playlists=len(groups), reused=hits, refreshed=len(groups)-hits,
                                       removed=index["removed"], positions=count)


def register_sync(app, invoke):
    from typing import Literal
    from mcp.types import ToolAnnotations

    def read(op, **kw):
        result = json.loads(invoke(op, **kw))
        if result.get("state") == "refused":
            raise ValueError(result["reason"])
        return result

    @app.tool(annotations=ToolAnnotations(destructiveHint=False,openWorldHint=True))
    def sync_music_cache(scope: Literal["playlists","library","both"]="playlists",
                         force: bool=False) -> str:
        """Sync private local cache. Playlists reuse unchanged versions unless forced.
        Library scans all saved songs and updates changed records. Never modifies Apple Music."""
        result = {}
        if scope != "library":
            result["playlists"] = synchronize(read, force=force)
        if scope != "playlists":
            result["library"] = read("cache_library",refresh=True)
        return json.dumps(result)
