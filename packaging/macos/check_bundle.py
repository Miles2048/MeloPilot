"""Operator-side test harness. Only the external test client uses Python."""
import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED = {"export_playlist_backup", "sync_music_cache", "backup_playlist", "list_playlist_backups", "get_playlist_backup",
            "restore_playlist_backup", "undo_playlist_change", "prepare_music_report", "generate_music_report", "list_playlists", "get_playlist_info", "analyze_playlist", "compare_playlists",
            "get_track_details", "resolve_tracks", "list_operations", "recover_operations", "get_status", "start_login", "search_songs", "get_my_playlists", "get_playlist_tracks", "create_playlist",
            "add_songs_to_playlist", "rename_playlist", "remove_song_from_playlist",
            "apply_playlist_change", "get_operation"}


async def check(exe, live):
    with tempfile.TemporaryDirectory() as folder:
        env = {"HOME": str(Path.home()) if live else folder, "PATH": "/no-external-runtimes",
               "LANG": "en_US.UTF-8", "APPLE_MUSIC_BROWSER_CHANNEL": "chrome"}
        if os.name == "nt":
            env.update(USERPROFILE=env["HOME"], PATH=os.environ["SYSTEMROOT"] + r"\System32",
                       SYSTEMROOT=os.environ["SYSTEMROOT"], TEMP=folder, TMP=folder)
        facts = json.loads(subprocess.check_output([exe, "--doctor"], env=env, cwd=folder, timeout=30))
        assert facts["bundled"] and facts["driver_ready"]
        if not live:
            assert facts["permission_mode"] == "smart"
            for mode in ("safe", "auto", "smart"):
                assert subprocess.check_output([exe, "--set-mode", mode], env=env, cwd=folder).strip().decode() == mode
                assert subprocess.check_output([exe, "--show-mode"], env=env, cwd=folder).strip().decode() == mode
        print(facts, flush=True)
        args = ["--web", "--manage"] if live else []
        spec = StdioServerParameters(command=str(exe), args=args, cwd=folder, env=env)
        async with stdio_client(spec) as (reader, writer), ClientSession(reader, writer) as session:
            info = await session.initialize()
            assert info.serverInfo.name.startswith("MeloPilot")
            tools = {t.name for t in (await session.list_tools()).tools}
            assert tools == (EXPECTED if live else {"search_songs", "get_my_playlists", "get_playlist_tracks"})
            print("discovered", len(tools), flush=True)
            if not live:
                managed = StdioServerParameters(command=str(exe), args=["--web","--manage"], cwd=folder, env=env)
                async with stdio_client(managed) as (r,w), ClientSession(r,w) as check_session:
                    await check_session.initialize()
                    names = {t.name for t in (await check_session.list_tools()).tools}
                    assert names == EXPECTED, names.symmetric_difference(EXPECTED)
                    if os.name == "nt":
                        result = await check_session.call_tool("get_status", {})
                        assert json.loads(result.content[0].text)["state"] == "login_required"
                    print("managed tools",len(names),flush=True)

            async def call(tool, **params):
                assert tool in {"get_my_playlists", "get_playlist_tracks", "create_playlist",
                                "add_songs_to_playlist", "rename_playlist", "remove_song_from_playlist", "get_operation"}
                res = await session.call_tool(tool, params)
                if res.isError:
                    msg = res.content[0].text
                    print(tool, next((code for code in ("BROWSER_UNAVAILABLE", "AUTH_REQUIRED", "READ_FAILED",
                         "BROWSER_TIMEOUT", "PROFILE_BUSY", "BROWSER_WORKER_FAILED") if code in msg), "failed"))
                    raise RuntimeError(tool)
                return json.loads(res.content[0].text)

            if not live:
                rows = await call("get_playlist_tracks", playlist_id="offline-gta-vi")
                assert len(rows) == 18 and rows[14]["id"] == "1582910596"
                print("offline fixture OK")
                return
            matches = await call("get_my_playlists", name="test")
            assert len(matches) == 1 and matches[0]["name"] == "test"
            pid = matches[0]["id"]
            rows = await call("get_playlist_tracks", playlist_id=pid)
            ids = ["1807108572", "1582910596", "254813665"]
            assert [r["catalog_id"] for r in rows] == ids
            print("web test playlist 3/3", flush=True)
            previews = [
                ("create_playlist", dict(name="MCP-LAB-Preview", catalog_ids=ids)),
                ("add_songs_to_playlist", dict(playlist_id=pid, catalog_ids=["1442447970"])),
                ("rename_playlist", dict(playlist_id=pid, name="MCP-LAB-Preview")),
                ("remove_song_from_playlist", dict(playlist_id=pid, position=3, catalog_id=ids[2])),
            ]
            for tool, params in previews:
                result = await call(tool, **params)
                print(tool, result.get("state"), result.get("reason"), result.get("after_count"), flush=True)
                mode = facts["permission_mode"]
                prompt = mode == "safe" or (mode == "smart" and tool == "remove_song_from_playlist")
                assert result["permission_mode"] == mode and result["confirmation_required"] == prompt
                assert result["state"] == ("awaiting_confirmation" if prompt else "ready_to_apply")
            status = await call("get_operation", plan_id=result["plan_id"])
            assert status["state"] == result["state"]
            print("No apply calls", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--live-preview", action="store_true")
    args = parser.parse_args()
    asyncio.run(check(args.exe.resolve(), args.live_preview))
