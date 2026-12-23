"""Offline catalog data. No account, authorization state or browser dependencies."""
import json
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artist: str
    isrc: str | None = None
    duration_ms: int | None = None
    version: str = ""


class MusicProvider(Protocol):
    def by_ids(self, region: str, ids: Sequence[str]) -> Sequence[Track]: ...
    def by_isrc(self, region: str, code: str) -> Sequence[Track]: ...


class FakeProvider:
    def __init__(self, catalog: dict[str, list[Track]] | None = None):
        if catalog is None:
            data = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
            catalog = {sf: [Track(**row) for row in rows] for sf, rows in data.items()}
        self.catalog = catalog
        self.calls = Counter()

    def by_ids(self, region, ids):
        self.calls["by_ids", region] += 1
        wanted = set(ids)
        # Return catalog order, never assume a positional batch response.
        return [t for t in self.catalog[region] if t.id in wanted]

    def by_isrc(self, region, code):
        self.calls["by_isrc", region] += 1
        return [t for t in self.catalog[region] if t.isrc == code]

    def search(self, region, query, limit):
        self.calls["search", region] += 1
        return [t for t in self.catalog[region]
                if normalize(query) in normalize(f"{t.title} {t.artist} {t.version}")][:limit]
