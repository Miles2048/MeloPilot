"""Interactive, user-initiated Apple Music sign-in. Derived from upstream auth.py (MIT)."""
import os
import secrets
import time
from music_mcp.session import profile_lock
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright, Error as BrowserError

BASE_URL = "https://music.apple.com"
CONFIG_DIR = Path.home() / ".config" / "melopilot"
AUTHORIZED = """() => {
    try {
        const mk = MusicKit.getInstance();
        return mk && mk.isAuthorized;
    } catch(e) { return false; }
}"""


def channel():
    name = os.environ.get("APPLE_MUSIC_BROWSER_CHANNEL", "chrome")
    if name not in {"chrome", "msedge", "chromium"}:
        raise ValueError("INVALID_BROWSER")
    return name


@contextmanager
def music_page(*, login=False):
    """One isolated application profile per channel. No import from a daily browser."""
    name = channel()
    profile = CONFIG_DIR / name
    if login:
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Starting a new sign-in invalidates outstanding approvals from this profile.
        (CONFIG_DIR / (name + ".epoch")).write_text(secrets.token_hex(16))
    elif not profile.is_dir():
        raise RuntimeError("AUTH_REQUIRED")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(profile), channel=None if name == "chromium" else name, headless=not login,
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(BASE_URL, wait_until="load", timeout=60000)
            page.wait_for_function("typeof MusicKit !== 'undefined'", timeout=30000)
            yield page
        finally:
            context.close()


def wait_for_login(page, timeout=900):
    probe = (Path(__file__).parent / "music_mcp/musickit.js").read_text(encoding="utf-8")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.is_closed():
            return "cancelled"
        try:
            if page.evaluate(AUTHORIZED) and page.evaluate(probe, {"operation": "check_access", "params": {}}) is True:
                return "ready"
        except BrowserError as exc:
            if "LIBRARY_FORBIDDEN" in str(exc):
                return "access_denied"
            # Login redirects can temporarily destroy the page execution context.
        page.wait_for_timeout(1500)
    return "timeout"


def main():
    print("请在专用浏览器窗口登录 Apple Music。验证资料库可读后窗口会自动关闭。")
    try:
        with profile_lock(CONFIG_DIR, channel(), login=True), music_page(login=True) as page:
            result = wait_for_login(page)
    except (BrowserError, RuntimeError, ValueError, OSError) as exc:
        result = str(exc) if str(exc) in ("PROFILE_BUSY", "LOGIN_IN_PROGRESS") else "unavailable"
    print({"ready": "登录成功，资料库访问已验证。", "timeout": "登录超时，请重新打开登录窗口。",
           "cancelled": "登录已取消。", "access_denied": "请检查 Apple Music 账号的资料库权限。",
           "PROFILE_BUSY": "浏览器正忙，请稍后再试。", "LOGIN_IN_PROGRESS": "已有登录窗口，请在其中继续。"
           }.get(result, "登录窗口已关闭或浏览器不可用，请检查网络与浏览器。"))
    if result != "ready":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
