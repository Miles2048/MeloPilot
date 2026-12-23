"""Local per-user policy. Only the desktop CLI changes this setting."""
import os
import tempfile
from pathlib import Path

MODES = ("safe", "smart", "auto")
DEFAULT_MODE = "smart"
FILE = "permission-mode"


def read_mode(directory: Path) -> str:
    path = directory / FILE
    try:
        if path.is_symlink():
            return "safe"
        mode = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return DEFAULT_MODE
    except (OSError, UnicodeError):
        return "safe"
    return mode if mode in MODES else "safe"


def set_mode(directory: Path, mode: str):
    if mode not in MODES:
        raise ValueError("INVALID_PERMISSION_MODE")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, mode="w", encoding="ascii",
                                     delete=False) as temp:
        temp.write(mode + "\n")
    try:
        os.replace(temp.name, directory / FILE)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def needs_confirmation(mode: str, action: str) -> bool:
    if action in ("create", "append", "rename"):
        return mode not in ("smart", "auto")
    if action == "remove":
        return mode != "auto"
    return True
