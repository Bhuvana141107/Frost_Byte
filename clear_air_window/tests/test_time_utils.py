import unittest

from data_collector.time_utils import normalize_utc, utc_now_iso


class TestTimeUtils(unittest.TestCase):
    def test_normalize_utc_z(self):
        self.assertEqual(normalize_utc("2026-12-19T10:00:00Z"), "2026-12-19T10:00:00Z")

    def test_normalize_utc_offset(self):
        self.assertEqual(normalize_utc("2026-12-19T15:30:00+05:30"), "2026-12-19T10:00:00Z")

    def test_normalize_utc_negative_offset_and_microseconds(self):
        self.assertEqual(
            normalize_utc("2026-12-19T05:00:00.987654-05:00"),
            "2026-12-19T10:00:00Z",
        )

    def test_normalize_utc_naive_and_no_seconds(self):
        self.assertEqual(normalize_utc("2026-12-19T12:00"), "2026-12-19T12:00:00Z")
        self.assertEqual(normalize_utc("2026-12-19T12:30:00"), "2026-12-19T12:30:00Z")

    def test_normalize_utc_invalid_timestamps(self):
        invalid_values = [
            None,
            "",
            "   ",
            12345,
            "not-a-timestamp",
            "2026-12-19",
            "2026-13-45T99:00:00Z",
            "2026-12-19T25:00:00Z",
        ]
        for bad in invalid_values:
            with self.subTest(value=bad):
                self.assertIsNone(normalize_utc(bad))

    def test_utc_now_iso_format(self):
        now = utc_now_iso()
        self.assertTrue(now.endswith("Z"))
        self.assertEqual(normalize_utc(now), now)


if __name__ == "__main__":
    unittest.main()
