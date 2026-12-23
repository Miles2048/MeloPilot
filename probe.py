"""Probe integrated read-only entries and optionally compare the original checkout."""
import argparse
import asyncio
import json
import subprocess
import sys
from time import perf_counter

from music_mcp.insights import TOOLS
from tests.stdio import READ_ONLY, ROOT, connect

UPSTREAM = ROOT / ".upstream"
COMMIT = "db7d89fc70978fc3851b50f08336fe423b0e78bb"
BASELINE = READ_ONLY | {
    "get_folders", "create_playlist", "add_songs_to_playlist", "rename_playlist",
    "move_playlists_to_folder", "reorder_playlist_tracks", "delete_playlist",
    "set_playlist_artwork", "import_from_spotify", "import_from_setlistfm",
}


async def probe(script, expected, *args, executable=sys.executable):
    start = perf_counter()
    async with connect(script, *args, executable=executable) as (_, info, names):
        if sorted(names) != sorted(expected):
            raise AssertionError(f"Unexpected tool list: {names}")
        print(json.dumps(dict(server=info.serverInfo.name, protocol=info.protocolVersion,
                              elapsed_ms=round((perf_counter() - start) * 1000),
                              count=len(names), tools=sorted(names))))


async def main(compare_upstream=False):
    await probe(ROOT / "server.py", READ_ONLY)
    await probe(ROOT / "server.py", READ_ONLY | TOOLS | {"get_status"}, "--web")
    await probe(ROOT / "readonly_server.py", READ_ONLY | TOOLS | {"get_status"}, "--upstream")
    if not compare_upstream:
        return

    def git(*args):
        return subprocess.check_output(["git", "-C", UPSTREAM, *args], text=True).strip()

    if git("rev-parse", "HEAD") != COMMIT or git("status", "--porcelain"):
        raise SystemExit("Expected a clean upstream checkout at " + COMMIT)
    await probe(UPSTREAM / "server.py", BASELINE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare-upstream", action="store_true")
    asyncio.run(main(parser.parse_args().compare_upstream))
