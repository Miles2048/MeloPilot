import json
import random
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from music_mcp.provider import FakeProvider, Track
from music_mcp.resolver import resolve, verify

FIXTURE = json.loads((Path(__file__).parent / "fixtures/gta_vi.json").read_text(encoding="utf-8"))
SOURCE = FIXTURE["source_ids"]
EXPECTED = FIXTURE["expected_target_ids"]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()

    def decisions(self, ids=SOURCE):
        return resolve(self.provider, ids, FIXTURE["source_storefront"], FIXTURE["target_storefront"])

    def test_gta_vi_independent_oracle_and_calls(self):
        ds = self.decisions()
        self.assertEqual(len(SOURCE), 18)
        self.assertEqual(len(set(EXPECTED)), 18)
        self.assertEqual([d.position for d in ds], list(range(1, 19)))
        self.assertEqual([d.selected.id for d in ds], EXPECTED)
        self.assertEqual([d.position for d in ds if d.selected.id != d.source_id], [15, 18])
        self.assertEqual([d.status for d in ds].count("exact_id"), 16)
        self.assertEqual({str(d.position): d.selected.isrc for d in ds if d.status == "same_recording"},
                         FIXTURE["expected_recording_codes_by_position_1_based"])
        self.assertEqual(self.provider.calls, {("by_ids", "cn"): 1, ("by_ids", "us"): 1,
                                               ("by_isrc", "cn"): 2})

    def test_shuffled_response_restores_order(self):
        rng = random.Random(42)
        for _ in range(10):
            rng.shuffle(self.provider.catalog["cn"])
            rng.shuffle(self.provider.catalog["us"])
            self.assertEqual([d.selected.id for d in self.decisions()], EXPECTED)

    def test_repeated_input_preserves_occurrences(self):
        ds = self.decisions([SOURCE[6], SOURCE[14], SOURCE[6]])
        self.assertEqual([d.selected.id for d in ds], [EXPECTED[6], EXPECTED[14], EXPECTED[6]])

    def test_danza_wrong_recordings_even_if_provider_returns_all_versions(self):
        candidates = self.provider.search("cn", "Danza Kuduro", 10)
        self.assertEqual(candidates[0].version, "Version MTO")
        self.assertEqual(len(candidates), 5)
        with patch.object(self.provider, "by_isrc", return_value=candidates):
            d, = self.decisions([SOURCE[14]])
            self.assertEqual((d.selected.id, d.delta_ms), ("1582910596", 0))
        with patch.object(self.provider, "by_isrc", return_value=candidates[:-1]):
            d, = self.decisions([SOURCE[14]])
            self.assertIsNone(d.selected)
            self.assertEqual(d.status, "needs_review")

    def test_conga_closest_duration(self):
        d, = self.decisions([SOURCE[17]])
        self.assertEqual((d.selected.id, d.delta_ms), ("254813665", 66))
        self.assertEqual(len(d.candidates), 2)

    def test_tie_needs_review(self):
        self.provider.catalog["cn"].append(replace(self.decisions()[-1].selected, id="tie"))
        d, = self.decisions([SOURCE[-1]])
        self.assertEqual(d.status, "needs_review")
        self.assertIsNone(d.selected)

    def test_artist_or_version_conflict_with_matching_code(self):
        original = self.provider.catalog["us"][14]
        for change in (dict(artist="Different artist"), dict(version="Live"), dict(title="Other")):
            with self.subTest(change=change):
                self.provider.catalog["cn"] = [replace(original, id="alt", **change)]
                d, = self.decisions([original.id])
                self.assertEqual(d.status, "needs_review")
                self.assertIsNone(d.selected)

    def test_unicode_comparison_preserves_raw_metadata(self):
        p = self.provider
        self.assertEqual(p.search("cn", "Titi\u0301 Me Pregunto\u0301", 1)[0].title, "Tití Me Preguntó")
        self.assertEqual(p.search("cn", "Crockett's Theme", 1)[0].artist, "Jan Hammer")
        p.catalog["cn"].append(Track("demo", "夜曲", "テスト歌手"))
        self.assertEqual(p.search("cn", "テスト歌手", 1)[0].title, "夜曲")

    def test_missing_source_and_no_target_are_distinct(self):
        self.provider.catalog["cn"] = []
        ds = self.decisions(["not-in-source", SOURCE[14]])
        self.assertEqual([d.status for d in ds], ["needs_review", "no_match"])
        self.assertTrue(all(d.selected is None for d in ds))

    def test_unknown_storefront_does_not_default_to_us(self):
        with self.assertRaisesRegex(ValueError, "STOREFRONT_UNKNOWN"):
            resolve(self.provider, SOURCE, "us", "")
        self.assertFalse(self.provider.calls)

    def test_timeout_is_not_a_missing_track(self):
        fetch = self.provider.by_isrc

        def fail_one(region, code):
            if code == "USUM71020778":
                raise TimeoutError
            return fetch(region, code)

        with patch.object(self.provider, "by_isrc", side_effect=fail_one):
            ds = self.decisions()
        self.assertEqual([d.position for d in ds if d.status == "retryable_error"], [15])
        self.assertEqual(sum(d.selected is not None for d in ds), 17)

    def test_source_lookup_timeout_preserves_direct_hits(self):
        fetch = self.provider.by_ids

        def fail_us(region, ids):
            if region == "us":
                raise TimeoutError
            return fetch(region, ids)

        with patch.object(self.provider, "by_ids", side_effect=fail_us):
            ds = self.decisions()
        self.assertEqual([d.position for d in ds if d.status == "retryable_error"], [15, 18])


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()
        self.expected = [d.selected for d in resolve(self.provider, SOURCE, "us", "cn")]
        self.actual = self.expected.copy()

    def diff(self):
        result = verify(self.expected, self.actual)
        self.assertFalse(result["verified"])
        return result

    def test_exact(self):
        self.assertTrue(verify(self.expected, self.actual)["verified"])

    def test_missing_position_15(self):
        del self.actual[14]
        self.assertEqual(self.diff()["missing"], {EXPECTED[14]: 1})

    def test_duplicate_position_7(self):
        self.actual.insert(7, self.actual[6])
        self.assertEqual(self.diff()["extra"], {EXPECTED[6]: 1})

    def test_reordered_equal_count(self):
        self.actual[1], self.actual[8] = self.actual[8], self.actual[1]
        result = self.diff()
        self.assertEqual(result["different_positions"], [2, 9])
        self.assertFalse(result["missing"] or result["extra"])

    def test_wrong_version(self):
        self.actual[14] = self.provider.search("cn", "Danza Kuduro", 1)[0]
        self.assertEqual(self.diff()["version_conflicts"], [15])
