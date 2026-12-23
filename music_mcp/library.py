"""Shared read path for the offline fixture and the upstream MusicKit adapter."""
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .provider import FakeProvider, Track
from .resolver import resolve, verify


class OfflineLibrary:
    storefront = "cn"

    def __init__(self):
        self.provider = FakeProvider()
        self.playlist = json.loads(Path(__file__).with_name("playlist.json").read_text(encoding="utf-8"))

    @staticmethod
    def row(track):
        return dict(id=track.id, name=track.title, artist=track.artist, version=track.version,
                    catalog_id=track.id, isrc=track.isrc, duration_ms=track.duration_ms)

    def search_songs(self, query, limit):
        return [self.row(t) for t in self.provider.search(self.storefront, query, limit)]

    def get_my_playlists(self, name=None):
        if name is not None and self.playlist["name"] != name:
            return []
        return [{k: self.playlist[k] for k in ("id", "name")}]

    def get_playlist_tracks(self, playlist_id):
        if playlist_id != self.playlist["id"]:
            raise ValueError("PLAYLIST_NOT_FOUND")
        ids = self.playlist["tracks"]
        lookup = {t.id: t for t in self.provider.by_ids(self.storefront, ids)}
        return [dict(index=n, **self.row(lookup[i])) for n, i in enumerate(ids, 1)]


def compare_tracks(library, rows, source_ids, source_storefront):
    """Resolve the expected sequence against the same storefront as the read."""
    decisions = resolve(library.provider, source_ids, source_storefront, library.storefront)
    selected = [d.selected for d in decisions if d.selected]
    unmapped = [row["index"] for row in rows if not row.get("catalog_id")]
    unresolved = [d.position for d in decisions if not d.selected]
    report = dict(storefront=library.storefront, requested=len(source_ids), observed=len(rows),
                  matched=len(selected), status=Counter(d.status for d in decisions),
                  unresolved=unresolved, unmapped=unmapped,
                  decisions=[asdict(d) for d in decisions])
    # A partial sequence would shift positions and produce misleading differences.
    if unmapped or unresolved:
        report.update(verified=False, verification_level="incomplete")
    else:
        actual = [Track(row["catalog_id"], row["name"], row["artist"], row.get("isrc"),
                        row.get("duration_ms"), row.get("version", "")) for row in rows]
        report.update(verify(selected, actual), verification_level="catalog_id")
    return report


def read(library, operation, params):
    if operation == "search_songs":
        return library.search_songs(params["query"], params["limit"])
    if operation == "get_my_playlists":
        return library.get_my_playlists(params.get("name"))
    if operation == "get_playlist_tracks":
        rows = library.get_playlist_tracks(params["playlist_id"])
        if params.get("expected_ids") is None:
            return rows
        return compare_tracks(library, rows, params["expected_ids"], params["source_storefront"])
    raise ValueError("UNSUPPORTED_OPERATION")
