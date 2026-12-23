"""Exercise the same mapping and comparison path as the read-only MCP tool."""
import argparse
import json
from pathlib import Path

from music_mcp.library import OfflineLibrary, read
from music_mcp.planner import preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true", help="Show the offline three-track example")
    args = parser.parse_args()
    expected = json.loads((Path(__file__).parent / "tests/fixtures/gta_vi.json").read_text(encoding="utf-8"))
    library = OfflineLibrary()
    report = read(library, "get_playlist_tracks", {
        "playlist_id": library.playlist["id"],
        "expected_ids": expected["source_ids"],
        "source_storefront": expected["source_storefront"],
    })
    decisions = report.pop("decisions")
    selected = [d["selected"]["id"] for d in decisions if d["selected"]]
    changes = [dict(position=d["position"], title=d["selected"]["title"], source_id=d["source_id"],
                    target_id=d["selected"]["id"], isrc=d["selected"]["isrc"], delta_ms=d["delta_ms"])
               for d in decisions if d["selected"] and d["source_id"] != d["selected"]["id"]]
    passed = (report["verified"] and report["storefront"] == expected["target_storefront"]
              and len(selected) == expected["expected_count"]
              and selected == expected["expected_target_ids"]
              and {str(d["position"]): d["isrc"] for d in changes}
              == expected["expected_recording_codes_by_position_1_based"])
    if args.preview:
        sample = [expected["source_ids"][i] for i in (0, 14, 17)]
        plan = preview(library.provider, sample, expected["source_storefront"], library.storefront,
                       name="MCP-LAB-offline")
        report["preview"] = plan
        passed = passed and not plan["unresolved"] and not plan["write_performed"]
    print(json.dumps(dict(mode="offline", passed=passed, changes=changes, **report),
                     indent=2, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
