"""Private ordered snapshots and inverse previews using the ordinary write protocol."""
import json
import secrets
import time

from .operations import Refused, require, snapshot, build_plan



def save(changes, pid, before, rows, key=None):
    key = key or secrets.token_hex(16)
    tracks = [{k:r.get(k) for k in ("index","id","catalog_id","isrc","name","artist","album")} for r in rows]
    changes.db.execute("INSERT INTO backups VALUES(?,?,?,?,?,?,?)",
                       (key, changes.scope, pid, before["name"], int(time.time()),len(rows),json.dumps(tracks)))
    return key


def latest(changes, pid):
    return changes.db.execute("""SELECT * FROM verified_snapshots WHERE scope=? AND pid=?
                                  ORDER BY rowid DESC LIMIT 1""", (changes.scope,pid)).fetchone()


def check_anchor(changes, plan):
    if "undo_of" in plan:
        last = latest(changes,plan["playlist_id"])
        require(last and last["plan_id"]==plan["anchor"],"UNDO_STALE")


def inverse(changes, key, allow_end=False):
    record = changes.load(key)
    require(record["state"]=="verified","NOT_VERIFIED")
    original = json.loads(record["payload"])
    pid, action = original["playlist_id"], original["action"]
    require(action!="create","PLAYLIST_DELETE_UNSUPPORTED")
    last = latest(changes,pid)
    require(last and (last["plan_id"]==key or last["undo_of"]==key), "UNDO_STALE")
    current = json.loads(last["snapshot"])
    remaining = 0
    if action=="append":
        base = original["before"]
        n = len(current["ids"])
        require(n>len(base["ids"]), "ALREADY_UNDONE")
        require(current["ids"]==original["expected"][:n] and current["members"][:len(base["ids"])]==base["members"],
                "UNDO_STALE")
        args = dict(position=n, catalog_id=current["ids"][-1])
        remaining = n-len(base["ids"])-1
        mode = "remove"
    elif last["plan_id"] != key:
        raise Refused("ALREADY_UNDONE")
    elif action=="rename":
        mode, args = "rename",dict(name=original["before"]["name"])
    else:
        item = original["changes"][0]
        require(allow_end or item["position"]==len(original["before"]["ids"]),
                "CHOOSE_APPEND_AT_END_OR_RESTORE_COPY")
        mode, args = "append",dict(catalog_ids=[item["catalog_id"]])
    live, _ = snapshot(changes.lib,pid,append_prefix=len(current["ids"]))
    require(live==current,"UNDO_STALE")
    plan = build_plan(changes.lib,mode,dict(playlist_id=pid,**args))
    require(plan["before"]==current,"UNDO_STALE")
    if mode=="append":
        require(plan["expected"][-1]==item["catalog_id"],"RESTORE_VERSION_CHANGED")
        plan["original_position"] = item["position"]
    plan.update(undo_of=key,anchor=last["plan_id"],remaining_after_step=remaining)
    return changes.store(plan)


def dispatch(changes, op, p):
    db, scope = changes.db, changes.scope
    if op=="undo_playlist_change":
        return inverse(changes,p["plan_id"],p.get("allow_append_at_end",False))
    if op=="backup_playlist":
        pid = p["playlist_id"]
        before,rows = snapshot(changes.lib,pid,append_prefix=100000,allow_readonly=True)
        with db:
            key = save(changes,pid,before,rows)
        return dict(backup_id=key,playlist_id=pid,name=before["name"],count=len(rows))
    if op=="list_playlist_backups":
        n, cursor = p.get("limit",20), p.get("before")
        require(1<=n<=50 and (cursor is None or 0<cursor<2**63),"INVALID_PAGE")
        pid = p.get("playlist_id")
        rows = db.execute("""SELECT rowid AS seq, backup_id,pid AS playlist_id,name,created,count
            FROM backups WHERE scope=? AND (? IS NULL OR pid=?) AND (? IS NULL OR rowid<?)
            ORDER BY rowid DESC LIMIT ?""",(scope,pid,pid,cursor,cursor,n+1)).fetchall()
        return dict(items=[dict(r) for r in rows[:n]],next_before=rows[n-1]["seq"] if len(rows)>n else None)
    row = db.execute("SELECT * FROM backups WHERE backup_id=? AND scope=?",(p["backup_id"],scope)).fetchone()
    require(row is not None,"BACKUP_NOT_FOUND")
    tracks = json.loads(row["tracks"])
    if op=="get_playlist_backup":
        return dict(backup_id=row["backup_id"],name=row["name"],playlist_id=row["pid"],
                    created=row["created"],tracks=tracks)
    ids = [r["catalog_id"] for r in tracks]
    require(ids and all(ids) and len(set(ids))==len(ids),"RESTORE_REQUIRES_UNIQUE_MAPPED_TRACKS")
    plan = build_plan(changes.lib,"create",dict(name=p["new_name"],catalog_ids=ids))
    require(plan["expected"]==ids,"RESTORE_VERSION_CHANGED")
    plan["restored_from"] = row["backup_id"]
    return changes.store(plan)


def export(snapshot_data, format_name, root):
    """Produce a private, non-overwriting file. Never take a client-supplied path."""
    import csv
    import os

    require(format_name in ("json","csv"),"INVALID_FORMAT")
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    path = root / f"MeloPilot-{time.strftime('%Y%m%d')}-{secrets.token_hex(6)}.{format_name}"
    with os.fdopen(os.open(path, os.O_EXCL|os.O_CREAT|os.O_WRONLY, 0o600),
                   "w",encoding="utf-8",newline="") as stream:
        if format_name=="json":
            json.dump(snapshot_data,stream,ensure_ascii=False,indent=2)
        else:
            writer = csv.writer(stream)
            fields = ("index","name","artist","album","isrc","catalog_id","id")
            writer.writerow(fields)
            for track in snapshot_data["tracks"]:
                values = []
                for key in fields:
                    value = str(track.get(key) or "")
                    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t","\r","\n")):
                        value = "'"+value
                    values.append(value)
                writer.writerow(values)
    return dict(path=str(path),count=len(snapshot_data["tracks"]))
