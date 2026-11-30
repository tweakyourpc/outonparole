#!/usr/bin/env python3
"""Hermetic city search, cache, bounds, download and launch contracts."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import city_library as library
from test_osm_city_pack import sample


class CityLibraryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cache = Path(self.directory.name)

    def test_coordinates_require_no_network_and_bounds_fit_world(self):
        with patch.object(library, "request_json", side_effect=AssertionError("network")):
            city = library.search("40.7005,-74.0005", self.cache)[0]
        s, w, n, e = library.district_bounds(city["latitude"], city["longitude"])
        self.assertAlmostEqual((n - s) * 111132, 1200)
        self.assertLess(e - w, 0.02)
        for lat, lon in ((90, 0), (float("nan"), 0), (0, 180)):
            with self.assertRaises(ValueError):
                library.district_bounds(lat, lon)

    def test_search_is_cached_and_ambiguous_matches_are_retained(self):
        results = {"results": [{"name": "Paris", "admin1": "Texas", "country": "United States", "latitude": 33.66, "longitude": -95.55},
                               {"name": "Paris", "country": "France", "latitude": 48.85, "longitude": 2.35}]}
        with patch.object(library, "request_json", return_value=results) as request:
            first = library.search("Paris", self.cache)
            second = library.search("paris", self.cache)
            self.assertEqual(first, second)
            self.assertEqual(request.call_count, 1)
            self.assertEqual(len(first), 2)

    def test_download_saves_pack_metadata_and_replays_offline(self):
        city = {"name": "Test District", "latitude": 40.7005, "longitude": -74.0005}
        with patch.object(library, "request_json", return_value=sample()) as request:
            first = library.download(city, self.cache)
            second = library.download(city, self.cache)
            self.assertEqual(first["path"], second["path"])
            self.assertEqual(request.call_count, 1)
        blob = Path(first["path"]).read_bytes()
        self.assertEqual(blob[:4], b"OPC1")
        self.assertEqual(int.from_bytes(blob[4:8], "little"), 3)
        self.assertTrue(any(c["name"] == city["name"] for c in library.saved_cities(self.cache)))
        command = library.game_command(Path("/tmp/game"), first, 12)
        self.assertIn("--require-city", command)
        self.assertIn(first["path"], command)
        self.assertIn(city["name"], command)

    def test_partial_and_empty_responses_do_not_become_saved_cities(self):
        city = library.PRESETS[0]
        for data in ({"elements": []}, {"elements": sample()["elements"], "remark": "timed out"}):
            with patch.object(library, "request_json", return_value=data):
                with self.assertRaises(ValueError):
                    library.download(city, self.cache)
            self.assertEqual(list(self.cache.glob("city-*")), [])

    def test_corrupt_metadata_does_not_break_offline_list(self):
        (self.cache / "city-bad.json").write_text("{not json")
        self.assertEqual(len(library.saved_cities(self.cache)), 1)
        command = library.game_command(Path("/tmp/game"), {"name": "Procedural", "procedural": True}, 22)
        self.assertEqual(command[command.index("--world") + 1], "procedural")
        country = library.game_command(Path("/tmp/game"), {"name": "The Countryside", "country": True}, 22)
        self.assertEqual(country[country.index("--world") + 1], "country")
        self.assertNotIn("--require-city", command)

    def test_provider_errors_are_not_cached_as_empty_matches(self):
        with patch.object(library, "request_json", return_value={"error": True, "reason": "Provider busy"}):
            with self.assertRaisesRegex(ValueError, "Provider busy"):
                library.search("Paris", self.cache)
        self.assertEqual(list(self.cache.glob("search-*")), [])

    def test_weather_and_clock_settings_apply_to_both_world_modes(self):
        for city in ({"name": "City", "path": "/tmp/test.osmcity"}, {"name": "Procedural"}):
            command = library.game_command(Path("/tmp/game"), city, 22, "rain", 0)
            self.assertEqual(command[command.index("--weather") + 1], "rain")
            self.assertEqual(command[command.index("--time-scale") + 1], "0")

    def test_drone_view_and_driving_settings_are_explicit(self):
        command = library.game_command(Path("/tmp/game"), {"name": "Procedural"}, 12,
                                       drone=True, view="ascii", driving="classic")
        self.assertIn("--drone", command)
        self.assertEqual(command[command.index("--view") + 1], "ascii")
        self.assertEqual(command[command.index("--driving") + 1], "classic")
        self.assertEqual(command[command.index("--steer") + 1], "mouse")
        keys = library.game_command(Path("/tmp/game"), {"name": "Procedural"}, 12, steer="keys")
        self.assertEqual(keys[keys.index("--steer") + 1], "keys")


    def test_radio_stations_are_nearest_playable_and_deduplicated(self):
        raw = [
            {"name": "Far FM", "url_resolved": "https://far.example/a.mp3", "geo_lat": 45.0, "geo_long": -74.0},
            {"name": "Near FM", "url_resolved": "https://near.example/a.mp3", "geo_lat": 40.72, "geo_long": -74.0},
            {"name": "near fm", "url_resolved": "https://dup.example/a.mp3", "geo_lat": 40.73, "geo_long": -74.0},
            {"name": "HLS Only", "url_resolved": "https://x.example/live.m3u8", "geo_lat": 40.71, "geo_long": -74.0},
            {"name": "Tab\tName", "url_resolved": "http://tab.example/s", "geo_lat": 40.74, "geo_long": -74.0},
            {"name": "No Geo", "url_resolved": "https://x.example/s", "geo_lat": None, "geo_long": None},
        ]
        picked = library.select_stations(raw, 40.7128, -74.006)
        self.assertEqual([name for name, _, _ in picked], ["Near FM", "Tab Name"])
        self.assertTrue(all(km <= library.RADIO_RADIUS_KM for _, km, _ in picked))

    def test_radio_file_is_passed_only_when_present(self):
        city = {"name": "City", "path": "/tmp/test.osmcity"}
        self.assertNotIn("--radio", library.game_command(Path("/tmp/game"), city, 12))
        command = library.game_command(Path("/tmp/game"), city, 12, radio=Path("/tmp/radio.tsv"))
        self.assertEqual(command[command.index("--radio") + 1], "/tmp/radio.tsv")

if __name__ == "__main__":
    unittest.main()
