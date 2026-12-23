import asyncio
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
READ_ONLY = {"search_songs", "get_my_playlists", "get_playlist_tracks"}


@asynccontextmanager
async def connect(script, *args, executable=sys.executable):
    with tempfile.TemporaryDirectory() as home:
        params = StdioServerParameters(
            command=str(executable),
            args=[str(ROOT / "tests/offline_child.py"), str(script), *args],
            cwd=str(script.parent),
            env={"HOME": home, "USERPROFILE": home, "UV_OFFLINE": "1", "PYTHONUTF8": "1"},
        )
        async with asyncio.timeout(30), stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                info = await client.initialize()
                result = await client.list_tools()
                if result.nextCursor:
                    raise AssertionError("Unexpected extra page of tools")
                yield client, info, [t.name for t in result.tools]
