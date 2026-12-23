"""Pure read operations. Positions are one-based and include repeated requests."""
import re
from collections import Counter
from dataclasses import dataclass
from typing import Sequence

from .provider import MusicProvider, Track, normalize


@dataclass(frozen=True)
class Decision:
    position: int
    source_id: str
    status: str
    selected: Track | None = None
    candidates: tuple[str, ...] = ()
    delta_ms: int | None = None


def artists(track):
    return {normalize(a) for a in re.split(r"\s+(?:&|feat\.?|featuring)\s+", track.artist,
                                           flags=re.I) if a.strip()}


def same_recording(position, original, candidates):
    # A matching code alone cannot override an explicit version or artist conflict.
    compatible = [
        t for t in candidates if t.isrc == original.isrc
        and normalize(t.version) == normalize(original.version)
        and normalize(t.title) == normalize(original.title)
        and artists(t) & artists(original)
    ]
    ids = tuple(t.id for t in candidates)
    if not compatible:
        return Decision(position, original.id, "needs_review" if ids else "no_match", candidates=ids)

    def distance(t):
        if t.duration_ms is None or original.duration_ms is None:
            return float("inf")
        return abs(t.duration_ms - original.duration_ms)

    ranked = sorted(compatible, key=distance)
    if len(ranked) > 1 and distance(ranked[0]) == distance(ranked[1]):
        return Decision(position, original.id, "needs_review", candidates=ids)
    delta = distance(ranked[0])
    return Decision(position, original.id, "same_recording", ranked[0], ids,
                    None if delta == float("inf") else delta)


def resolve(provider: MusicProvider, ids: Sequence[str], source: str, target: str) -> list[Decision]:
    unique = list(dict.fromkeys(ids))
    if not target or not source:
        raise ValueError("STOREFRONT_UNKNOWN")
    direct = {}
    try:
        direct = {t.id: t for t in provider.by_ids(target, unique)}
        missing = [i for i in unique if i not in direct]
        originals = {t.id: t for t in provider.by_ids(source, missing)} if missing else {}
    except TimeoutError:
        # Preserve known direct hits if only the source lookup failed.
        return [Decision(pos, i, "exact_id", direct[i]) if i in direct
                else Decision(pos, i, "retryable_error") for pos, i in enumerate(ids, 1)]

    result = []
    for pos, i in enumerate(ids, 1):
        if i in direct:
            decision = Decision(pos, i, "exact_id", direct[i])
        elif (original := originals.get(i)) is None or not original.isrc:
            decision = Decision(pos, i, "needs_review")
        else:
            try:
                matches = provider.by_isrc(target, original.isrc)
                decision = same_recording(pos, original, matches)
            except TimeoutError:
                decision = Decision(pos, i, "retryable_error")
        result.append(decision)
    return result


def verify(expected: Sequence[Track], observed: Sequence[Track]) -> dict:
    """Compare a complete catalog snapshot including multiplicity and order."""
    before, after = (Counter(t.id for t in seq) for seq in (expected, observed))
    different = [p for p, (a, b) in enumerate(zip(expected, observed), 1) if a.id != b.id]
    conflicts = [
        p for p, (a, b) in enumerate(zip(expected, observed), 1)
        if normalize(a.title) == normalize(b.title) and artists(a) & artists(b)
        and ((a.isrc and b.isrc and a.isrc != b.isrc) or normalize(a.version) != normalize(b.version))
    ]
    return dict(verified=before == after and not different and not conflicts,
                missing=dict(before - after), extra=dict(after - before),
                different_positions=different, version_conflicts=conflicts)
