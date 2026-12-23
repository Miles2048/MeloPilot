"""Single-track removal through the scoped Apple Music web player menu."""
import re
from urllib.parse import urlsplit

from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout

from .operations import Refused, require

MORE = re.compile(r"^(?:更多|更多選項|More|More Options)$", re.I)
REMOVE = re.compile(r"^(?:从播放列表移除|从播放列表中移除|從播放列表移除|從播放清單移除|Remove from Playlist)$", re.I)


def row_ids(rows):
    # The title link points to the catalog song. Refuse mismatched or partial lists.
    return rows.evaluate_all("""rows => rows.map(row => {
        const link = row.querySelector('[data-testid="track-title"]')?.closest('a[href]');
        if (!link || link.origin !== 'https://music.apple.com') return null;
        if (link.pathname.includes('/song/')) return link.pathname.split('/').pop();
        if (link.pathname.includes('/album/')) return new URL(link.href).searchParams.get('i');
        return null;
    })""")


def open_removal(page, plan, authorized):
    """Locate the exact button without committing a change. Return a pinned element."""
    pid, region = plan["playlist_id"], plan["storefront"]
    before, change = plan["before"], plan["changes"][0]
    pos = change["position"] - 1
    require(0 <= pos < len(before["ids"]) and before["ids"][pos] == change["catalog_id"]
            and before["members"][pos] == plan["member"]
            and before["ids"].count(change["catalog_id"]) == 1
            and before["members"].count(plan["member"]) == 1, "TRACK_MISMATCH")
    path = f"/{region}/library/playlist/{pid}"
    try:
        page.goto("https://music.apple.com" + path, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_function(authorized, timeout=15000)
        listing = page.get_by_test_id("tracklist")
        rows = listing.get_by_test_id("track-list-item")
        rows.nth(pos).wait_for(state="attached", timeout=12000)
        location = urlsplit(page.url)
        require(location.scheme == "https" and location.netloc == "music.apple.com" and
                location.path.rstrip("/") == path and
                page.get_by_role("heading", name=before["name"], exact=True).count() == 1,
                "PLAYLIST_VIEW_MISMATCH")
        require(listing.count() == 1 and row_ids(rows) == before["ids"], "TRACK_VIEW_MISMATCH")
        row = rows.nth(pos)
        require(row.get_by_test_id("track-title").inner_text(timeout=3000).strip() == change["name"],
                "TRACK_VIEW_MISMATCH")
        require(page.get_by_role("menu").count() == 0, "AMBIGUOUS_MENU")
        row.hover(timeout=4000)
        row.get_by_role("button", name=MORE).click(timeout=4000)
        menu = page.get_by_role("menu")
        button = menu.get_by_role("button", name=REMOVE)
        button.wait_for(timeout=5000)
        require(menu.count() == 1 and button.count() == 1 and row_ids(rows) == before["ids"],
                "AMBIGUOUS_MENU")
        return button.element_handle(timeout=2000)
    except BrowserError:
        raise Refused("REMOVE_MENU_UNAVAILABLE") from None


def classify_response(response, plan):
    """Keep only the status, verb and route class, never request contents or identifiers."""
    method = response.request.method
    if method not in ("DELETE", "PATCH", "POST", "PUT"):
        return None
    url = urlsplit(response.url)
    if url.scheme != "https" or not (url.hostname or "").endswith(".music.apple.com"):
        return None
    relative = url.path.partition("/me/library/playlists/" + plan["playlist_id"])
    if not relative[1] or (relative[2] and not relative[2].startswith("/")):
        return None
    suffix = relative[2]
    if suffix == "/tracks/" + plan["member"]:
        route = "library_member"
    elif suffix == "/tracks/" + plan["changes"][0]["catalog_id"]:
        route = "catalog_track"
    elif suffix.startswith("/tracks/"):
        route = "other_track_reference"
    elif suffix == "/tracks":
        route = "tracks"
    elif not suffix:
        route = "playlist"
    else:
        route = "other_playlist_path"
    return {"method": method, "route": route, "http_status": response.status}


def click_removal(page, plan, button):
    # A single click. No generic delete, no alternate route, no retry on timeout.
    require(button is not None and REMOVE.fullmatch(button.inner_text().strip()),
            "REMOVE_MENU_UNAVAILABLE")
    try:
        with page.expect_response(lambda r: classify_response(r, plan) is not None, timeout=6500) as event:
            button.click(timeout=4000)
        return classify_response(event.value, plan)
    except BrowserTimeout:
        return {"response": "unobserved"}
