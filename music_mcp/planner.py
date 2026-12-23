"""Dry-run counterpart of upstream create_playlist and add_songs_to_playlist.

Keep the payload layout from server.py at db7d89f, using the resolver's ordered
IDs instead of another keyword search. This module has no submission path.
"""
from .provider import MusicProvider
from .resolver import resolve


def preview(provider: MusicProvider, source_ids: list[str], source: str, target: str, *,
            name: str = "", playlist_id: str = "", description: str = "", folder_id: str = ""):
    """Build one create or append payload. No partial writes or implicit deduplication."""
    if bool(name) == bool(playlist_id) or not (name or playlist_id).strip() or not source_ids:
        raise ValueError("EXPECTED_ONE_TARGET_AND_TRACKS")
    if playlist_id and (folder_id or description):
        raise ValueError("CREATE_OPTIONS_ON_APPEND")
    decisions = resolve(provider, source_ids, source, target)
    unresolved = [{"position": d.position, "status": d.status} for d in decisions if not d.selected]
    result = dict(intent="append" if playlist_id else "create", storefront=target,
                  requested=len(decisions), unresolved=unresolved, write_performed=False)
    if unresolved:
        return result
    tracks = {"data": [{"id": d.selected.id, "type": "songs"} for d in decisions]}
    if playlist_id:
        return dict(result, playlist_id=playlist_id, body=tracks)
    relationships = {"tracks": tracks}
    if folder_id:
        relationships["parent"] = {"data": [{"id": folder_id, "type": "library-playlist-folders"}]}
    return dict(result, body={"attributes": {"name": name, "description": description},
                              "relationships": relationships})
