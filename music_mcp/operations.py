"""Immutable playlist previews and a durable, cross-client submission journal."""
import json
import re
import secrets
import sqlite3
import time
from collections import Counter
from pathlib import Path

from .confirmation import Declined
from .permissions import DEFAULT_MODE, needs_confirmation
from .planner import preview

ACTIONS = {"create_playlist": "create", "add_songs_to_playlist": "append",
           "rename_playlist": "rename", "remove_song_from_playlist": "remove"}
BACKUP_TOOLS = {"backup_playlist", "list_playlist_backups", "get_playlist_backup",
                "restore_playlist_backup", "undo_playlist_change"}
MANAGEMENT = BACKUP_TOOLS | set(ACTIONS) | {"apply_playlist_change", "get_operation", "list_operations", "recover_operations"}
ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}")
PENDING = ("submitting", "submitted", "outcome_unknown")


class Refused(ValueError):
    """Only pass fixed public codes to this exception."""


def require(condition, code):
    if not condition:
        raise Refused(code)


def journal(path: Path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS backups(
            backup_id TEXT PRIMARY KEY,scope TEXT,pid TEXT,name TEXT,created INTEGER,count INTEGER,tracks TEXT);
        CREATE TABLE IF NOT EXISTS verified_snapshots(
            plan_id TEXT PRIMARY KEY,scope TEXT,pid TEXT,snapshot TEXT,undo_of TEXT);
        CREATE INDEX IF NOT EXISTS snapshot_target ON verified_snapshots(scope,pid);
        CREATE TABLE IF NOT EXISTS cached_lists(
            scope TEXT,pid TEXT,stamp TEXT,fetched INTEGER,payload TEXT,PRIMARY KEY(scope,pid));
        CREATE TABLE IF NOT EXISTS changes (
            plan_id TEXT PRIMARY KEY, scope TEXT NOT NULL, target TEXT NOT NULL,
            expires REAL NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL,
            request_id TEXT UNIQUE, remote TEXT, result TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS pending_change ON changes(scope,target)
          WHERE state IN ('submitting','submitted','outcome_unknown');
        CREATE TABLE IF NOT EXISTS removal_recoveries (
            plan_id TEXT PRIMARY KEY REFERENCES changes(plan_id), started REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS operation_events (
            seq INTEGER PRIMARY KEY, plan_id TEXT NOT NULL, state TEXT NOT NULL, at INTEGER
        );
        CREATE INDEX IF NOT EXISTS events_by_plan ON operation_events(plan_id,seq);
        CREATE TRIGGER IF NOT EXISTS record_plan AFTER INSERT ON changes
        BEGIN
            INSERT INTO operation_events(plan_id,state,at) VALUES(NEW.plan_id,'prepared',unixepoch());
        END;
        CREATE TRIGGER IF NOT EXISTS record_transition AFTER UPDATE OF state ON changes
        WHEN OLD.state <> NEW.state
        BEGIN
            INSERT INTO operation_events(plan_id,state,at) VALUES(NEW.plan_id,NEW.state,unixepoch());
        END;
        INSERT INTO operation_events(plan_id,state,at)
          SELECT plan_id,state,NULL FROM changes c
          WHERE NOT EXISTS (SELECT 1 FROM operation_events e WHERE e.plan_id=c.plan_id)
          ORDER BY c.rowid;
    """)
    return db


def snapshot(library, pid, *, append_prefix=0, allow_readonly=False):
    require(ID.fullmatch(pid), "INVALID_PLAYLIST_ID")
    meta = library.playlist_meta(pid)
    require(meta["id"] == pid and (allow_readonly or meta.get("editable") is not False), "PLAYLIST_UNAVAILABLE")
    rows = library.get_playlist_tracks(pid)
    require(all(row.get("index") == i and row.get("id") and (row.get("catalog_id") or
                (i <= append_prefix and row.get("type") == "library-songs" and
                 row.get("name") and row.get("artist")))
                for i, row in enumerate(rows, 1)), "INCOMPLETE_SNAPSHOT")
    # Only an existing append prefix may contain unmapped members. The position
    # marker isn't a catalog ID. Verify the real membership IDs independently.
    return {"name": meta["name"], "ids": [r.get("catalog_id") or f"unmapped@{r['index']}" for r in rows],
            "members": [r["id"] for r in rows]}, rows


def build_plan(lib, action, args):
    pid = args.get("playlist_id", "")
    before, rows = (snapshot(lib, pid, append_prefix=100000 if action == "append" else 0) if action != "create" else
                    ({"name": "", "ids": [], "members": []}, []))
    name = args.get("name", before["name"])
    require(name.strip() and len(name) <= 150 and name.isprintable(), "INVALID_NAME")
    if action in ("create", "rename"):
        require(not lib.get_my_playlists(name), "NAME_CONFLICT")
    plan = dict(action=action, playlist_id=pid, before=before, name=name,
                expected=before["ids"].copy(), changes=[], storefront=lib.storefront)
    if action in ("create", "append"):
        ids = args["catalog_ids"]
        require(ids and all(re.fullmatch("[0-9]{1,24}", i) for i in ids), "INVALID_CATALOG_IDS")
        source = args.get("source_storefront") or lib.storefront
        require(re.fullmatch("[a-z]{2}", source), "INVALID_STOREFRONT")
        resolved = preview(lib.provider, ids, source, lib.storefront,
                           name=name if action == "create" else "", playlist_id=pid)
        require(not resolved["unresolved"], "UNRESOLVED_TRACKS")
        body = resolved["body"]
        items = body["relationships"]["tracks"] if action == "create" else body
        target = [i["id"] for i in items["data"]]
        require(len(set(target)) == len(target) and not set(target).intersection(before["ids"]),
                "DUPLICATE_TRACK")
        catalog = {t.id: t for t in lib.provider.by_ids(lib.storefront, target)}
        require(all(i in catalog for i in target), "UNRESOLVED_TRACKS")
        if action == "append":
            recordings = {r["isrc"] for r in rows if r.get("isrc")}
            names = {(r["name"].casefold(), r["artist"].casefold()) for r in rows if not r.get("catalog_id")}
            for i in target:
                song = catalog[i]
                require((not song.isrc or song.isrc not in recordings) and
                        (song.title.casefold(), song.artist.casefold()) not in names, "DUPLICATE_TRACK")
                if song.isrc:
                    recordings.add(song.isrc)
        plan["changes"] = [{"catalog_id": i, "name": catalog[i].title, "artist": catalog[i].artist}
                           for i in target]
        plan["expected"].extend(target)
        plan["body"] = body
    elif action == "remove":
        pos = args["position"]
        require(1 <= pos <= len(rows), "INVALID_POSITION")
        row = rows[pos - 1]
        require(row["catalog_id"] == args["catalog_id"], "TRACK_MISMATCH")
        require(ID.fullmatch(row["id"]) and row.get("type", "library-songs") == "library-songs",
                "UNSUPPORTED_TRACK")
        require(before["members"].count(row["id"]) == 1 and before["ids"].count(row["catalog_id"]) == 1,
                "AMBIGUOUS_OCCURRENCE")
        plan["member"] = row["id"]
        plan["expected"].pop(pos - 1)
        plan["changes"] = [dict(position=pos, **{k: row[k] for k in ("catalog_id", "name", "artist")})]
    elif action == "rename":
        plan["body"] = {"attributes": {"name": name}}
    else:
        raise Refused("UNSUPPORTED_OPERATION")
    return plan


def summary(plan):
    return {**{k: plan[k] for k in ("action", "playlist_id", "name", "changes", "storefront")},
            "old_name": plan["before"]["name"], "before_count": len(plan["before"]["ids"]),
            "after_count": len(plan["expected"])}


class Changes:
    def __init__(self, library, db, scope, confirm, *, mode=lambda: DEFAULT_MODE, delays=(0, 1, 2, 4, 8)):
        self.lib, self.db, self.scope = library, db, scope
        self.confirm, self.delays = confirm, delays
        self.mode = mode

    def check_mode(self, plan):
        require(plan.get("permission_mode") == self.mode(), "PERMISSION_MODE_CHANGED")

    def authorize(self, plan, *, recovery=False):
        self.check_mode(plan)
        if needs_confirmation(plan["permission_mode"], plan["action"]):
            return self.confirm(dict(summary(plan), recovery=recovery))
        return True

    def load(self, key):
        record = self.db.execute("SELECT * FROM changes WHERE plan_id=? AND scope=?",
                                 (key, self.scope)).fetchone()
        require(record is not None, "PLAN_NOT_FOUND")
        return record

    def prepare(self, operation, **args):
        plan = build_plan(self.lib, ACTIONS[operation], args)
        return self.store(plan)

    def store(self, plan):
        plan["permission_mode"] = self.mode()
        key = secrets.token_hex(16)
        target = ("id:" + plan["playlist_id"] if plan["playlist_id"]
                  else "name:" + plan["name"].strip().casefold())
        expires = int(time.time()) + 600
        with self.db:
            self.db.execute("""INSERT INTO changes(plan_id,scope,target,expires,payload,state)
                               VALUES (?,?,?,?,?,'awaiting_confirmation')""",
                            (key, self.scope, target, expires, json.dumps(plan)))
        return self.status(key, reconcile=False)

    def status(self, key, *, reconcile=True):
        r = self.load(key)
        plan = json.loads(r["payload"])
        if reconcile and r["state"] in PENDING:
            return self.reconcile(key, plan, (0,))
        state = r["state"]
        if state == "awaiting_confirmation" and time.time() >= r["expires"]:
            state = "expired"
        mode = plan.get("permission_mode", "safe")
        prompt = needs_confirmation(mode, plan["action"])
        if state == "awaiting_confirmation":
            if plan.get("permission_mode") != self.mode():
                state = "permission_mode_changed"
            elif not prompt:
                state = "ready_to_apply"
        report = dict(plan_id=key, state=state, expires_at=r["expires"], **summary(plan),
                      permission_mode=mode, confirmation_required=prompt,
                      **json.loads(r["result"] or "{}"))
        for field in ("undo_of","remaining_after_step","original_position","restored_from"):
            if field in plan:
                report[field] = plan[field]
        if self.db.execute("SELECT 1 FROM backups WHERE scope=? AND backup_id=?", (self.scope,key)).fetchone():
            report["backup_id"] = key
        report["events"] = [dict(e) for e in self.db.execute(
            "SELECT state,at FROM operation_events WHERE plan_id=? ORDER BY seq", (key,))]
        if state in PENDING:
            report["next_action"] = "recheck_only"
        if plan["action"] == "remove":
            report["recovery_used"] = bool(self.db.execute(
                "SELECT 1 FROM removal_recoveries WHERE plan_id=?", (key,)).fetchone())
        return report

    def history(self, limit=10, before=None, pending_only=False, include_previews=False):
        require(1 <= limit <= 50 and (before is None or 0 < before < 2**63), "INVALID_PAGE")
        rows = self.db.execute("""
            SELECT c.plan_id,c.expires,e.seq,e.at FROM changes c
            JOIN operation_events e ON e.seq=(
                SELECT max(seq) FROM operation_events WHERE plan_id=c.plan_id)
            WHERE c.scope=? AND (? OR c.request_id IS NOT NULL)
              AND (?=0 OR c.state IN ('submitting','submitted','outcome_unknown'))
              AND (? IS NULL OR e.seq<?)
            ORDER BY e.seq DESC LIMIT ?""",
            (self.scope, include_previews, pending_only, before, before, limit+1)).fetchall()
        items = []
        for row in rows[:limit]:
            report = self.status(row["plan_id"], reconcile=False)
            item = {k: report[k] for k in ("plan_id","state","action","name","before_count",
                    "after_count","observed","issue","next_action","reason") if k in report}
            item.update(created_at=int(row["expires"])-600, updated_at=row["at"])
            items.append(item)
        return dict(items=items, next_before=rows[limit-1]["seq"] if len(rows)>limit else None)

    def recover_pending(self, limit=3, before=None):
        require(1 <= limit <= 5, "INVALID_PAGE")
        page = self.history(limit=limit, before=before, pending_only=True)
        for item in page["items"]:
            # Re-read the original immutable plan. Never issue a new mutation.
            report = self.status(item["plan_id"])
            item.clear()
            item.update({k: report[k] for k in ("plan_id","action","state","observed","after_count",
                        "verified","issue","next_action","order_verified","name_verified") if k in report})
        return page

    def apply(self, key, request_id):
        require(ID.fullmatch(request_id), "INVALID_REQUEST_ID")
        r = self.load(key)
        if r["request_id"] is not None:
            require(r["request_id"] == request_id, "PLAN_ALREADY_USED")
            return self.status(key)
        require(r["state"] == "awaiting_confirmation" and time.time() < r["expires"], "EXPIRED_PLAN")
        require(not self.db.execute("SELECT 1 FROM changes WHERE request_id=?", (request_id,)).fetchone(),
                "REQUEST_ID_CONFLICT")
        plan = json.loads(r["payload"])
        # A cancelled prompt never consumes a write. Plans cannot be revived after cancellation.
        decision = self.authorize(plan)
        if decision is not True:
            reason = decision.value if isinstance(decision, Declined) else "CONFIRMATION_DECLINED"
            with self.db:
                self.db.execute("""UPDATE changes SET state='cancelled',request_id=?,result=?
                                   WHERE plan_id=? AND state='awaiting_confirmation'""",
                                (request_id, json.dumps({"reason": reason}), key))
            return self.status(key, reconcile=False)
        if plan["action"] == "remove":
            self.lib.prepare_removal(plan)
        if plan["playlist_id"]:
            current, rows = snapshot(self.lib, plan["playlist_id"],
                                  append_prefix=len(plan["before"]["ids"]) if plan["action"] == "append" else 0)
            require(current == plan["before"], "STALE_PLAN")
        if plan["action"] in ("create", "rename"):
            require(not self.lib.get_my_playlists(plan["name"]), "NAME_CONFLICT")
        require(plan["storefront"] == self.lib.storefront and time.time() < r["expires"], "STALE_PLAN")
        self.check_mode(plan)
        # Commit the reservation before the first network mutation. Concurrent clients
        # cannot claim the same target or request. No transaction spans a network call.
        try:
            with self.db:
                from .backups import check_anchor, save
                self.db.execute("BEGIN IMMEDIATE")
                check_anchor(self,plan)
                updated = self.db.execute("""UPDATE changes SET state='submitting',request_id=?
                    WHERE plan_id=? AND state='awaiting_confirmation' AND expires>?""",
                    (request_id, key, time.time())).rowcount
                if updated and plan["playlist_id"]:
                    save(self,plan["playlist_id"],current,rows,key)
                    self.db.execute("DELETE FROM cached_lists WHERE scope=? AND pid=?",
                                    (self.scope,plan["playlist_id"]))
        except sqlite3.IntegrityError:
            raise Refused("REQUEST_OR_TARGET_BUSY") from None
        if not updated:
            return self.status(key, reconcile=False)
        return self._submit(key, plan)

    def recover_removal(self, key, request_id):
        """One explicit, locally confirmed second attempt on the exact same membership."""
        r = self.load(key)
        plan = json.loads(r["payload"])
        require(plan["action"] == "remove" and r["request_id"] == request_id
                and bool(request_id), "INVALID_RECOVERY")
        report = self.status(key)
        if r["state"] != "outcome_unknown" or report["state"] != "outcome_unknown" or report["recovery_used"]:
            return report

        def check():
            require(time.time() < r["expires"], "EXPIRED_PLAN")
            require(self.lib.storefront == plan["storefront"], "STALE_PLAN")
            current, _ = snapshot(self.lib, plan["playlist_id"])
            require(current == plan["before"], "STALE_PLAN")
            pos = plan["changes"][0]["position"] - 1
            require(current["members"][pos] == plan["member"] and
                    current["members"].count(plan["member"]) == 1 and
                    current["ids"][pos] == plan["changes"][0]["catalog_id"] and
                    current["ids"].count(current["ids"][pos]) == 1, "AMBIGUOUS_OCCURRENCE")

        check()
        decision = self.authorize(plan, recovery=True)
        if decision is not True:
            reason = decision.value if isinstance(decision, Declined) else "CONFIRMATION_DECLINED"
            return dict(self.status(key, reconcile=False), recovery_declined=reason)
        self.lib.prepare_removal(plan)
        check()
        self.check_mode(plan)
        with self.db:
            claimed = self.db.execute("""UPDATE changes SET state='submitting'
                WHERE plan_id=? AND scope=? AND request_id=? AND state='outcome_unknown'
                AND expires>? AND NOT EXISTS (SELECT 1 FROM removal_recoveries WHERE plan_id=?)""",
                (key, self.scope, request_id, time.time(), key)).rowcount
            if claimed:
                self.db.execute("INSERT INTO removal_recoveries VALUES (?,?)", (key, time.time()))
        if not claimed:
            return self.status(key, reconcile=False)
        return self._submit(key, plan)

    def _submit(self, key, plan):
        try:
            remote = self.lib.submit(plan)
        except Exception:
            # An empty response or timeout can follow a successful mutation.
            remote = None
        evidence = {}
        if plan["action"] == "remove":
            evidence["removal_receipt"] = getattr(self.lib, "removal_receipt", None) or {"response": "unobserved"}
        with self.db:
            self.db.execute("""UPDATE changes SET state=?,remote=?,result=? WHERE plan_id=? AND state='submitting'""",
                            ("submitted" if remote else "outcome_unknown", remote, json.dumps(evidence), key))
        return self.reconcile(key, plan, self.delays)

    def reconcile(self, key, plan, delays):
        for wait in delays:
            if wait:
                time.sleep(wait)
            r = self.load(key)
            if r["state"] not in PENDING:
                break
            details = {"verified": False}
            receipt = json.loads(r["result"] or "{}").get("removal_receipt")
            if receipt:
                details["removal_receipt"] = receipt
            try:
                pid = plan["playlist_id"] or r["remote"]
                if plan["action"] in ("create", "rename"):
                    hits = self.lib.get_my_playlists(plan["name"])
                    details["name_matches"] = len(hits)
                    if hits:
                        require(len(hits) == 1 and (not pid or hits[0]["id"] == pid), "NOT_UNIQUE")
                        pid = hits[0]["id"]
                    else:
                        require(pid, "NAME_NOT_FOUND")
                prefix = len(plan["before"]["ids"]) if plan["action"] == "append" else 0
                now, _ = snapshot(self.lib, pid, append_prefix=prefix)
                if prefix:
                    require(now["members"][:prefix] == plan["before"]["members"], "MEMBERS_CHANGED")
                expected, actual = plan["expected"], now["ids"]
                details.update(observed=len(actual), order_verified=actual == expected,
                               missing=dict(Counter(expected) - Counter(actual)),
                               extra=dict(Counter(actual) - Counter(expected)),
                               name_verified=now["name"] == plan["name"])
                if details["order_verified"] and details["name_verified"] and details.get("name_matches", 1) == 1:
                    details.update(verified=True, verified_playlist_id=pid)
                elif now == plan["before"]:
                    details["issue"] = "UNCHANGED"
                elif details.get("name_matches") == 0:
                    details["issue"] = "NAME_NOT_FOUND"
                elif not details["name_verified"]:
                    details["issue"] = "NAME_MISMATCH"
                elif details["missing"] or details["extra"]:
                    details["issue"] = "TRACK_MISMATCH"
                else:
                    details["issue"] = "ORDER_MISMATCH"
            except Exception as exc:
                details["issue"] = str(exc) if str(exc) in {
                    "MEMBERS_CHANGED", "NOT_UNIQUE", "NAME_NOT_FOUND", "AUTH_REQUIRED", "INCOMPLETE_PAGE", "INCOMPLETE_SNAPSHOT",
                    "LIBRARY_FORBIDDEN", "PLAYLIST_UNAVAILABLE"} else "READ_FAILED"
            with self.db:
                updated = self.db.execute("""UPDATE changes SET state=?,result=? WHERE plan_id=?
                                   AND state IN ('submitting','submitted','outcome_unknown')""",
                                ("verified" if details["verified"] else "outcome_unknown",
                                 json.dumps(details), key)).rowcount
                if updated and details["verified"]:
                    self.db.execute("INSERT INTO verified_snapshots VALUES(?,?,?,?,?)",
                                    (key,self.scope,pid,json.dumps(now),plan.get("undo_of")))
                    self.db.execute("DELETE FROM cached_lists WHERE scope=? AND pid=?", (self.scope,pid))
            if details["verified"]:
                break
        return self.status(key, reconcile=False)

    def dispatch(self, operation, params):
        if operation in BACKUP_TOOLS:
            from .backups import dispatch
            return dispatch(self,operation,params)
        if operation == "list_operations":
            return self.history(**params)
        if operation == "recover_operations":
            return self.recover_pending(**params)
        if operation == "apply_playlist_change":
            if params.get("retry_unverified_removal") is True:
                return self.recover_removal(params["plan_id"], params["request_id"])
            return self.apply(params["plan_id"], params["request_id"])
        if operation == "get_operation":
            return self.status(params["plan_id"])
        return self.prepare(operation, **params)
