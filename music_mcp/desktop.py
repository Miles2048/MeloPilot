"""Report only non-sensitive setup facts. This does not launch Chrome or query Apple."""
import json
import platform
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
from auth import CONFIG_DIR, channel
from .permissions import read_mode


def doctor():
    with sync_playwright() as driver:
        browser = channel()
        names = {"chrome": "Google Chrome", "msedge": "Microsoft Edge"}
        if browser == "chromium":
            installed = Path(driver.chromium.executable_path).is_file()
        elif sys.platform == "win32":
            from .windows import browser_installed
            installed = browser_installed(browser)
        elif sys.platform == "darwin":
            installed = any((base / (names[browser] + ".app")).exists()
                            for base in (Path("/Applications"), Path.home() / "Applications"))
        else:
            installed = None
        print(json.dumps(dict(system=platform.system(), architecture=platform.machine(),
                              runtime=platform.python_version(), bundled=bool(getattr(sys, "frozen", False)),
                              driver_ready=True, browser=browser, browser_installed=installed,
                              profile_present=(CONFIG_DIR / browser).is_dir(),
                              permission_mode=read_mode(CONFIG_DIR),
                              native_confirmation=sys.platform == "win32" or sys.platform == "darwin" and Path("/usr/bin/osascript").exists())))
