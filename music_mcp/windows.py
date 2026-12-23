"""Windows desktop integration. No browser state or dialogue text in command lines."""
import os
from pathlib import Path
import sys


def browser_installed(channel):
    relative = {"chrome": "Google/Chrome/Application/chrome.exe",
                "msedge": "Microsoft/Edge/Application/msedge.exe"}[channel]
    return any((Path(os.environ[k]) / relative).is_file()
               for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(k))


def dialog():
    import ctypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    box = user.MessageBoxW
    box.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    box.restype = ctypes.c_int
    body = sys.stdin.buffer.read().decode("utf-8")
    # Yes / No, warning icon, No selected, foreground, topmost.
    answer = box(None, body, "MeloPilot · Apple Music", 4 | 0x30 | 0x100 | 0x10000 | 0x40000)
    print({6:"yes", 7:"no"}.get(answer,"unavailable"))


def has_input(stream, idle):
    """Peek at our worker's anonymous stdin pipe without consuming a line."""
    import ctypes
    import msvcrt
    from time import sleep
    peek = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    peek.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                     ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
    peek.restype = ctypes.c_int
    pipe = msvcrt.get_osfhandle(stream.fileno())
    available = ctypes.c_ulong()
    while True:
        if not peek(pipe, None, 0, None, ctypes.byref(available), None):
            if ctypes.get_last_error() in (109,232,233):
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        if available.value:
            return True
        idle()
        sleep(0.2)
