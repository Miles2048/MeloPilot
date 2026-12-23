"""Run an MCP entry point with Python network and worker creation blocked in tests."""
import runpy
import sys
from pathlib import Path


def guard(event, args):
    # Windows asyncio creates its internal wake-up socket pair over loopback.
    if (sys.platform == "win32" and event == "socket.connect"
            and args[1][0] in ("127.0.0.1", "::1")
            and sys._getframe(1).f_globals.get("__name__") == "socket"):
        return
    if event in {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system",
                 "os.posix_spawn", "os.exec"}:
        raise PermissionError(f"unexpected offline activity: {event}")


sys.addaudithook(guard)
sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
runpy.run_path(sys.argv[0], run_name="__main__")
