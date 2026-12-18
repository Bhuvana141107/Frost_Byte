import math
import unittest

from src.distance import (
    InvalidLocationError,
    haversine_distance_km,
    validate_coordinates,
)


class TestDistance(unittest.TestCase):
    def test_identical_coordinates_return_zero(self) -> None:
        dist = haversine_distance_km(13.0827, 80.2707, 13.0827, 80.2707)
        self.assertEqual(dist, 0.0)

    def test_known_haversine_distance_chennai_stations(self) -> None:
        # Chennai Central (13.0827, 80.2707) to Guindy (13.0067, 80.2206) ~ 10.04 km
        dist = haversine_distance_km(13.0827, 80.2707, 13.0067, 80.2206)
        self.assertIsNotNone(dist)
        self.assertAlmostEqual(dist, 10.04, delta=0.2)

    def test_missing_station_coordinates_return_none(self) -> None:
        self.assertIsNone(haversine_distance_km(13.0827, 80.2707, None, 80.2707))
        self.assertIsNone(haversine_distance_km(13.0827, 80.2707, 13.0827, None))

    def test_invalid_user_coordinates_raise_error(self) -> None:
        invalid_cases = [
            (91.0, 80.0),
            (-90.1, 80.0),
            (13.0, 181.0),
            (13.0, -180.5),
            ("abc", "80.0"),
            (None, 80.0),
            (True, 80.0),
            (float("nan"), 80.0),
            (13.0, float("inf")),
        ]
        for lat, lon in invalid_cases:
            with self.subTest(lat=lat, lon=lon):
                with self.assertRaises(InvalidLocationError):
                    validate_coordinates(lat, lon)

    def test_valid_string_coordinates_are_parsed(self) -> None:
        lat, lon = validate_coordinates("13.0827", "80.2707")
        self.assertTrue(math.isclose(lat, 13.0827))
        self.assertTrue(math.isclose(lon, 80.2707))


if __name__ == "__main__":
    unittest.main()
