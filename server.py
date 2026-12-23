"""MeloPilot, derived from davenadkarni/apple-music-mcp (MIT, see LICENSE)."""
import argparse
from contextlib import asynccontextmanager, closing
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from music_mcp.library import OfflineLibrary, read
from music_mcp.tools import register
from music_mcp.insights import register_insights
from music_mcp.permissions import MODES, read_mode, set_mode
from music_mcp.worker_client import WorkerClient

PROJECT = Path(__file__).resolve().parent
VERSION = "0.10.0"
LOGIN_FILE = "02-login.cmd" if sys.platform == "win32" else "02-登录.command"


def run_in_browser(operation, params, *, manage=False, client=None):
    if client is not None:
        try:
            return client.call(operation, params)
        except RuntimeError as exc:
            if str(exc) in ("AUTH_REQUIRED", "AUTH_EXPIRED"):
                how = "请在用户要求登录时调用 start_login" if manage else f"请双击 {LOGIN_FILE}"
                raise RuntimeError(f"{exc} 登录不可用。{how}，并用 get_status 核查。请勿自动重试写入。") from None
            raise
    with closing(WorkerClient(manage)) as worker:
        return worker.call(operation, params)


def build_server(library=None, *, offline=True, manage=False, changes=None):
    if offline and library is None:
        library = OfflineLibrary()
    if manage and offline and changes is None:
        raise ValueError("MANAGEMENT_REQUIRES_WEB")
    title = "MeloPilot" if manage else "MeloPilot Read Only"
    worker = WorkerClient(manage)

    @asynccontextmanager
    async def lifespan(_):
        try:
            yield {}
        finally:
            worker.close()

    app = FastMCP(title + (" (offline fixture)" if offline else ""),
                  log_level="WARNING", lifespan=lifespan)
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=not offline)

    def invoke(operation, **params):
        result = read(library, operation, params) if offline else run_in_browser(operation, params, manage=manage, client=worker)
        return json.dumps(result, ensure_ascii=False)

    if not offline:
        register_insights(app, invoke, hints)
        from auth import CONFIG_DIR, channel
        login = None

        def status():
            facts = dict(version=VERSION, service="running", management_enabled=manage,
                         permission_mode=read_mode(CONFIG_DIR) if manage else "read_only",
                         library_access=None, storefront=None)
            try:
                facts["browser"] = channel()
                if login is not None and login.poll() is None:
                    return dict(facts, state="login_in_progress")
                result = worker.call("get_status", {})
                return {**facts, **result}
            except (ValueError, RuntimeError, TimeoutError) as exc:
                code = str(exc)
                state = {"AUTH_REQUIRED":"login_required", "AUTH_EXPIRED":"login_expired",
                         "PROFILE_BUSY":"busy", "LOGIN_IN_PROGRESS":"login_in_progress",
                         "LIBRARY_FORBIDDEN":"access_denied"}.get(code, "unavailable")
                if state in ("login_required", "login_expired"):
                    facts.update(library_access=False, next_step="start_login" if manage else LOGIN_FILE)
                if state == "access_denied":
                    facts["library_access"] = False
                return dict(facts, state=state, reason=code)

        @app.tool(annotations=hints)
        def get_status() -> str:
            """Check MCP, permission mode, browser, storefront and actual library access. Never opens a login window."""
            return json.dumps(status(), ensure_ascii=False)

        if manage:
            @app.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=True))
            def start_login() -> str:
                """Only when the user requests sign-in, open the dedicated login window if needed.
                The user signs in there. Never request credentials in chat. Poll get_status afterwards."""
                nonlocal login
                result = status()
                if result["state"] not in ("login_required", "login_expired"):
                    return json.dumps(result, ensure_ascii=False)
                cmd = [sys.executable]
                if not getattr(sys, "frozen", False):
                    cmd.append(str(PROJECT / "server.py"))
                try:
                    login = subprocess.Popen(cmd + ["--login"], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError:
                    return json.dumps({"state":"unavailable", "reason":"LOGIN_LAUNCH_FAILED"})
                return json.dumps({"state":"login_in_progress", "next_step":"get_status"})

    @app.tool(annotations=hints)
    def search_songs(query: str, limit: int = 10) -> str:
        """Search the Apple Music streaming catalog for songs."""
        if not query.strip() or len(query) > 256 or not 1 <= limit <= 25:
            raise ValueError("INVALID_SEARCH")
        return invoke("search_songs", query=query, limit=limit)

    @app.tool(annotations=hints)
    def get_my_playlists(name: str | None = None) -> str:
        """List playlists by exact name. Web mode requires a name for privacy."""
        if (name is None and not offline) or (name is not None and not name.strip()):
            raise ValueError("PLAYLIST_NAME_REQUIRED")
        return invoke("get_my_playlists", name=name)

    @app.tool(annotations=hints)
    def get_playlist_tracks(playlist_id: str, expected_ids: list[str] | None = None,
                            source_storefront: str | None = None) -> str:
        """Read ordered tracks. Supply expected_ids and source_storefront for a comparison report."""
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}", playlist_id):
            raise ValueError("INVALID_PLAYLIST_ID")
        if expected_ids is not None or source_storefront is not None:
            if not source_storefront or not re.fullmatch("[a-z]{2}", source_storefront):
                raise ValueError("INVALID_STOREFRONT")
            if not expected_ids or any(not re.fullmatch("[0-9]{1,24}", i) for i in expected_ids):
                raise ValueError("INVALID_CATALOG_IDS")
        return invoke("get_playlist_tracks", playlist_id=playlist_id, expected_ids=expected_ids,
                      source_storefront=source_storefront)

    if manage:
        def change(operation, **params):
            if offline:
                result = changes.dispatch(operation, params)
            else:
                result = run_in_browser(operation, params, manage=True, client=worker)
            return json.dumps(result, ensure_ascii=False)
        register(app, change)
        if not offline:
            from music_mcp.reports import register_reports
            from music_mcp.cache import register_sync
            register_sync(app, invoke)
            register_reports(app, invoke, hints)
    return app


def main(*, readonly=False):
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
        if sys.argv[1:] == ["--native-dialog"]:
            from music_mcp.windows import dialog
            dialog()
            return
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", "--upstream", action="store_true",
                        help="Use the integrated read-only browser provider instead of fixtures")
    if not readonly:
        parser.add_argument("--manage", action="store_true", help="Enable playlist changes under local permission policy")
        policy = parser.add_mutually_exclusive_group()
        policy.add_argument("--set-mode", choices=MODES, help="Persist a local permission mode and exit")
        policy.add_argument("--show-mode", action="store_true", help="Print the effective local mode and exit")
        parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
        parser.add_argument("--login", action="store_true", help="Launch the dedicated login window")
        parser.add_argument("--doctor", action="store_true", help="Check desktop environment without login")
    args = parser.parse_args()
    if not readonly:
        if args.set_mode or args.show_mode:
            if args.web or args.manage or args.worker or args.login or args.doctor:
                parser.error("mode settings must be used alone")
            from auth import CONFIG_DIR
            if args.set_mode:
                set_mode(CONFIG_DIR, args.set_mode)
            print(read_mode(CONFIG_DIR))
            return
        if args.worker:
            import browser_worker
            raise SystemExit(browser_worker.main(manage=args.manage))
        if args.login:
            import auth
            auth.main()
            return
        if args.doctor:
            from music_mcp.desktop import doctor
            doctor()
            return
        if args.manage and not args.web:
            parser.error("--manage requires --web")
    app = build_server(offline=not args.web, manage=not readonly and args.manage)
    if not getattr(sys, "frozen", False):
        app.run(transport="stdio")
        return
    # MCP rewraps and closes the underlying stream. The frozen bootloader flushes
    # the original during shutdown, so let MCP own a duplicate.
    original = sys.stdout
    try:
        sys.stdout = os.fdopen(os.dup(original.fileno()), "w", encoding="utf-8")
        app.run(transport="stdio")
    finally:
        sys.stdout = original


if __name__ == "__main__":
    main()
