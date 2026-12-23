"""A human decision at the computer, outside of the model's tool arguments."""
import subprocess
import sys
import time
from enum import Enum


class Declined(Enum):
    CANCELLED = "USER_CANCELLED"
    TIMEOUT = "CONFIRMATION_TIMEOUT"
    UNAVAILABLE = "CONFIRMATION_UNAVAILABLE"

    def __bool__(self):
        return False


DIALOG = '''
on run argv
    try
        set choice to display dialog (item 1 of argv) with title "MeloPilot · Apple Music" buttons {"取消", item 2 of argv} default button "取消" cancel button "取消" with icon caution giving up after 45
    on error number -128
        return "cancel"
    end try
    if gave up of choice then return "timeout"
    return button returned of choice
end run
'''


def confirm(change):
    if sys.platform not in ("darwin", "win32"):
        return Declined.UNAVAILABLE
    verb = {"create": "新建歌单", "append": "追加歌曲", "rename": "重命名歌单",
            "remove": "仅从此歌单移除歌曲"}[change["action"]]
    def clean(value):
        return ''.join(c if c.isprintable() else ' ' for c in value)
    target = change["old_name"] or change["name"]
    text = [f'{verb}  ·  {change["storefront"].upper()}', f'「{clean(target)}」']
    if change.get("recovery"):
        text.insert(0, "上次移除结果未明。已核对歌单未变，确认再尝试一次？")
        verb = "再次移除此曲"
    if change["playlist_id"]:
        text.append('ID ' + change["playlist_id"])
    if change["action"] == "rename":
        text.append('新名称「' + clean(change["name"]) + '」')
    text.append(f'{change["before_count"]} 首 → {change["after_count"]} 首')
    lines = [f'{t.get("position", i)}. {clean(t["name"])} — {clean(t["artist"])}  [{t["catalog_id"]}]'
             for i, t in enumerate(change["changes"], 1)]
    deadline = time.monotonic() + 45
    for start in range(0, max(len(lines), 1), 6):
        label = "下一页" if start + 6 < len(lines) else "确认" + verb
        body = "\n".join(text + lines[start:start + 6])
        try:
            if sys.platform == "win32":
                from pathlib import Path
                cmd = [sys.executable]
                if not getattr(sys, "frozen", False):
                    cmd.append(str(Path(__file__).resolve().parents[1] / "server.py"))
                result = subprocess.run(cmd + ["--native-dialog"], input=body+"\n\n"+label+"？",
                                        encoding="utf-8", capture_output=True, creationflags=0x08000000,
                                        timeout=max(0, deadline - time.monotonic()))
                if result.returncode or result.stdout.strip() not in ("yes", "no"):
                    return Declined.UNAVAILABLE
                if result.stdout.strip() != "yes":
                    return Declined.CANCELLED
                continue
            result = subprocess.run(["/usr/bin/osascript", "-e", DIALOG, "--", body, label],
                                    capture_output=True, text=True, timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            return Declined.TIMEOUT
        except OSError:
            return Declined.UNAVAILABLE
        if result.returncode:
            return Declined.UNAVAILABLE
        answer = result.stdout.strip()
        if answer != label:
            return {"cancel": Declined.CANCELLED, "timeout": Declined.TIMEOUT}.get(
                answer, Declined.UNAVAILABLE)
    return True
