"""One isolated MusicKit worker per MCP connection, based on the upstream worker (MIT)."""
import json
import sys
import time
import select
from contextlib import ExitStack, suppress
from music_mcp.session import profile_lock
from music_mcp.worker_client import ERRORS
from contextlib import closing
from pathlib import Path

from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout

from auth import AUTHORIZED, CONFIG_DIR, channel, music_page
from music_mcp.confirmation import confirm
from music_mcp.operations import MANAGEMENT, Changes, Refused, journal
from music_mcp.permissions import read_mode
from music_mcp.removal import open_removal, click_removal
from music_mcp.library import read
from music_mcp.insights import TOOLS, lookup
from music_mcp.provider import Track
from music_mcp.cache import cached

CACHE_OPS = {"cache_index", "cache_one", "cache_library"}

MUSICKIT = (Path(__file__).parent / "music_mcp/musickit.js").read_text(encoding="utf-8")
SUBMIT = (Path(__file__).parent / "music_mcp/submit.js").read_text(encoding="utf-8")
READS = {"search_songs", "get_my_playlists", "get_playlist_tracks"}


class WebLibrary:
    """Reuse the same browser page for a complete read and any regional lookups."""

    def __init__(self, page):
        self.page = page
        self.storefront = page.evaluate("() => MusicKit.getInstance().storefrontId")
        self.provider = self
        self.removal_button = None
        self.removal_receipt = None

    def request(self, operation, **params):
        try:
            return self.page.evaluate(MUSICKIT, {"operation": operation, "params": params})
        except BrowserError as exc:
            for code in ("INCOMPLETE_PAGE", "AUTH_REQUIRED", "LIBRARY_FORBIDDEN", "STOREFRONT_UNKNOWN"):
                if code in str(exc):
                    raise RuntimeError(code) from None
            raise RuntimeError("READ_FAILED") from None

    def search_songs(self, query, limit):
        return self.request("search_songs", query=query, limit=limit)

    def get_my_playlists(self, name=None):
        if not name:
            raise ValueError("PLAYLIST_NAME_REQUIRED")
        return self.request("get_my_playlists", name=name)

    def get_playlist_tracks(self, playlist_id):
        return self.request("get_playlist_tracks", playlist_id=playlist_id)

    def playlist_meta(self, playlist_id):
        return self.request("playlist_meta", playlist_id=playlist_id)

    def prepare_removal(self, plan):
        self.removal_button = open_removal(self.page, plan, AUTHORIZED)
        if self.page.evaluate("() => MusicKit.getInstance().storefrontId") != self.storefront:
            raise Refused("STALE_PLAN")

    def submit(self, plan):
        if plan["action"] == "remove":
            button, self.removal_button = self.removal_button, None
            self.removal_receipt = click_removal(self.page, plan, button)
            # A click alone cannot establish success. Reconcile by the planned playlist ID.
            return None
        return self.page.evaluate(SUBMIT, {k: plan.get(k) for k in
                                  ("action", "playlist_id", "storefront", "body")})

    def catalog(self, region, **filters):
        rows = self.request("catalog", region=region, **filters)
        return [Track(r["id"], r["name"], r["artist"], r["isrc"], r["duration_ms"]) for r in rows]

    def by_ids(self, region, ids):
        return [track for start in range(0, len(ids), 25)
                for track in self.catalog(region, ids=ids[start:start + 25])]

    def by_isrc(self, region, code):
        return self.catalog(region, isrc=code)


IDLE_SECONDS = 90


class BrowserSession:
    def __init__(self):
        self.stack = ExitStack()
        self.page = self.marker = None
        self.used = self.starts = 0
        self.last_used = 0
        self.was_authorized = False

    def close(self):
        self.page = self.marker = None
        self.used = 0
        with suppress(BrowserError):
            self.stack.close()

    def release_if_idle(self):
        if self.page is not None and (self.marker.exists() or
                time.monotonic() - self.last_used >= IDLE_SECONDS or self.page.is_closed()):
            self.close()

    def acquire(self):
        self.release_if_idle()
        if self.page is None:
            self.marker = self.stack.enter_context(profile_lock(CONFIG_DIR, channel()))
            self.page = self.stack.enter_context(music_page())
            self.starts += 1
        try:
            self.page.wait_for_function(AUTHORIZED, timeout=2000 if self.used else 12000)
        except BrowserTimeout:
            raise RuntimeError("AUTH_REQUIRED") from None
        self.used += 1
        self.was_authorized = True
        return WebLibrary(self.page)


def execute(data, *, manage=False, session=None):
    operation = data["operation"]
    if operation not in READS | TOOLS | {"get_status", "library_page"} and not (manage and operation in MANAGEMENT | CACHE_OPS):
        raise ValueError("UNSUPPORTED_OPERATION")
    if session is None:
        with closing(BrowserSession()) as one:
            return execute(data, manage=manage, session=one)
    lib = session.acquire()
    if operation == "get_status":
        if lib.request("check_access") is not True:
            raise RuntimeError("READ_FAILED")
        return dict(state="ready", library_access=True, storefront=lib.storefront,
                    browser_reused=session.used > 1, browser_starts=session.starts)
    if operation == "library_page":
        offset = data["params"]["offset"]
        if type(offset) is not int or offset < 0:
            raise ValueError("INVALID_OFFSET")
        return lib.request(operation, offset=offset)
    if operation in TOOLS:
        return lookup(lib, operation, data["params"])
    if operation in READS:
        return read(lib, operation, data["params"])
    epoch = CONFIG_DIR / (channel() + ".epoch")
    generation = epoch.read_text() if epoch.exists() else "initial"
    if not lib.storefront:
        raise Refused("STOREFRONT_UNKNOWN")
    scope = f"{channel()}:{generation}:{lib.storefront}"
    with closing(journal(CONFIG_DIR / "operations.sqlite")) as db:
        changes = Changes(lib, db, scope, confirm, mode=lambda: read_mode(CONFIG_DIR))
        try:
            if operation in CACHE_OPS:
                return cached(db, scope, lib, operation, data["params"])
            return changes.dispatch(operation, data["params"])
        except Refused as exc:
            return {"state": "refused", "reason": str(exc)}


def handle(data, manage, session):
    try:
        result = execute(data, manage=manage, session=session)
        session.last_used = time.monotonic()
        if data["operation"] == "apply_playlist_change":
            # Do not keep an open menu or stale post-mutation view.
            if isinstance(result, dict) and result.get("action") == "remove":
                session.close()
            elif result.get("state") in ("refused", "outcome_unknown"):
                session.close()
        return {"result": result}
    except BrowserTimeout:
        code = "BROWSER_TIMEOUT"
    except BrowserError:
        code = "BROWSER_UNAVAILABLE"
    except Exception as exc:
        code = str(exc) if str(exc) in ERRORS else "READ_FAILED"
    session.close()
    if code == "AUTH_REQUIRED" and session.was_authorized:
        code = "AUTH_EXPIRED"
    return {"error": code}


def main(*, manage=False):
    with closing(BrowserSession()) as session:
        while True:
            if sys.platform == "win32":
                from music_mcp.windows import has_input
                if not has_input(sys.stdin.buffer, session.release_if_idle):
                    break
            elif session.page is not None:
                if not select.select([sys.stdin], [], [], 0.5)[0]:
                    session.release_if_idle()
                    continue
            line = sys.stdin.buffer.readline()
            if not line:
                break
            try:
                reply = handle(json.loads(line), manage, session)
            except (ValueError, TypeError):
                reply = {"error": "BROWSER_WORKER_FAILED"}
            print(json.dumps(reply), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(manage=sys.argv[1:] == ["--manage"]))
