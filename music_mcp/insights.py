"""Read-only playlist discovery, descriptive statistics and catalog lookups."""
from collections import Counter
from difflib import SequenceMatcher
import re
import unicodedata
from .provider import normalize

TOOLS = {"list_playlists", "get_playlist_info", "analyze_playlist", "compare_playlists",
         "get_track_details", "resolve_tracks"}


def clean(text):
    return re.sub(r'[\W_]+', '', normalize(unicodedata.normalize("NFKC", text)))


def discover(items, query, offset, limit):
    if query:
        term = clean(query)
        if not term:
            raise ValueError("INVALID_SEARCH")
        def score(item):
            name = clean(item["name"])
            if term == name:
                return 2
            return 1 if term in name else SequenceMatcher(None, term, name).ratio()
        items = sorted((p for p in items if score(p) >= 0.65), key=score, reverse=True)
    return dict(items=items[offset:offset+limit], total=len(items),
                next_offset=offset+limit if offset+limit < len(items) else None)


def stats(rows):
    artists, genres, years = Counter(), Counter(), Counter()
    for t in rows:
        if t.get("artist"):
            artists[t["artist"]] += 1
        genres.update(dict.fromkeys((g for g in t.get("genres", []) if g and g not in ("Music", "音乐")), 1))
        year = (t.get("release_date") or "")[:4]
        if year.isdigit():
            years[int(year)//10*10] += 1
    return dict(count=len(rows), artists=artists.most_common(10), genres=genres.most_common(10),
                decades=years.most_common(), dated=sum(years.values()),
                unmapped=sum(not r.get("catalog_id") for r in rows))


def overlaps(groups):
    # Join equivalent catalog IDs or ISRCs, including rows without one of those fields.
    keys, clusters = {}, []
    for pid, rows in groups:
        for t in rows:
            refs = [(k,t[k]) for k in ("catalog_id","isrc") if t.get(k)]
            if not refs:
                continue
            matches = {keys[k] for k in refs if k in keys}
            if not matches:
                clusters.append([])
            i = min(matches) if matches else len(clusters)-1
            for other in matches-{i}:
                clusters[i].extend(clusters[other])
                clusters[other].clear()
                for key in keys:
                    if keys[key] == other:
                        keys[key] = i
            keys.update(dict.fromkeys(refs, i))
            clusters[i].append(dict(playlist_id=pid, position=t["index"], name=t["name"], artist=t["artist"]))
    return [c for c in clusters if len({r["playlist_id"] for r in c}) > 1]


def lookup(lib, op, p):
    if op == "list_playlists":
        return discover(lib.request(op), **p)
    if op in ("get_playlist_info","analyze_playlist"):
        pid = p["playlist_id"]
        meta = lib.playlist_meta(pid)
        rows = lib.get_playlist_tracks(pid)
        return {**meta, **(stats(rows) if op=="analyze_playlist" else dict(count=len(rows)))}
    if op == "compare_playlists":
        groups = [(pid, lib.get_playlist_tracks(pid)) for pid in p["playlist_ids"]]
        shared = overlaps(groups)
        return dict(shared=shared, count=len(shared),
                    unidentified=sum(not (t.get("catalog_id") or t.get("isrc")) for _,rows in groups for t in rows))
    if op == "get_track_details":
        ids = p["catalog_ids"]
        data = {t["id"]:t for i in range(0,len(ids),25)
                for t in lib.request("catalog",region=lib.storefront,ids=ids[i:i+25])}
        return [data.get(i,dict(id=i,missing=True)) for i in ids]
    if op == "resolve_tracks":
        result = []
        for item in p["tracks"]:
            title, artist = item["title"], item["artist"]
            candidates = lib.search_songs(title+" "+artist, 8)
            exact = [t for t in candidates if clean(t["name"])==clean(title) and clean(t["artist"])==clean(artist)]
            recordings = {t.get("isrc") or t["id"] for t in exact}
            result.append(dict(query=item, selected=exact[0] if len(recordings)==1 else None,
                               candidates=(exact or candidates)[:3]))
        return result
    raise ValueError("UNSUPPORTED_OPERATION")


def register_insights(app, invoke, hints):
    def valid(pid):
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}",pid):
            raise ValueError("INVALID_PLAYLIST_ID")
        return pid

    @app.tool(annotations=hints)
    def list_playlists(query: str = "", offset: int = 0, limit: int = 25) -> str:
        """Page through personal playlists by request. Optional fuzzy name search. Follow next_offset."""
        if not 1 <= limit <= 100 or offset < 0 or len(query)>200:
            raise ValueError("INVALID_PAGE")
        return invoke("list_playlists",query=query,offset=offset,limit=limit)

    @app.tool(annotations=hints)
    def get_playlist_info(playlist_id: str) -> str:
        """Return name, description, editability, modified date and actual track count."""
        return invoke("get_playlist_info",playlist_id=valid(playlist_id))

    @app.tool(annotations=hints)
    def analyze_playlist(playlist_id: str) -> str:
        """Count artists, genre tags and release decades. Interpret the music in the AI client."""
        return invoke("analyze_playlist",playlist_id=valid(playlist_id))

    @app.tool(annotations=hints)
    def compare_playlists(playlist_ids: list[str]) -> str:
        """Find tracks shared across 2-25 playlists by recording code or catalog ID."""
        if not 2 <= len(playlist_ids) <= 25 or len(set(playlist_ids))!=len(playlist_ids):
            raise ValueError("INVALID_GROUP")
        return invoke("compare_playlists",playlist_ids=[valid(i) for i in playlist_ids])

    @app.tool(annotations=hints)
    def get_track_details(catalog_ids: list[str]) -> str:
        """Look up ordered catalog songs including genre, date, ISRC and Apple Music URL."""
        if not 1<=len(catalog_ids)<=100 or not all(re.fullmatch("[0-9]{1,24}",i) for i in catalog_ids):
            raise ValueError("INVALID_CATALOG_IDS")
        return invoke("get_track_details",catalog_ids=catalog_ids)

    @app.tool(annotations=hints)
    def resolve_tracks(tracks: list[dict[str,str]]) -> str:
        """Match up to 10 {title,artist} pairs. Review ambiguous results. Only for a requested
        write, pass chosen IDs to add_songs_to_playlist then apply_playlist_change. Never writes."""
        if not 1<=len(tracks)<=10 or any(set(t)!={"title","artist"} or
                any(not clean(v) or len(v)>120 for v in t.values()) for t in tracks):
            raise ValueError("INVALID_TRACKS")
        return invoke("resolve_tracks",tracks=tracks)
