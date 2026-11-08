import unittest

from location_lookup import zip_to_coords


class ZipToCoordsTests(unittest.TestCase):
    def test_boston_zip_keeps_leading_zero(self):
        self.assertEqual(zip_to_coords("02138"), (42.379637, -71.135152))

    def test_new_york_zip(self):
        self.assertEqual(zip_to_coords("10001"), (40.750649, -73.997298))

    def test_san_francisco_zip(self):
        self.assertEqual(zip_to_coords("94103"), (37.772983, -122.411343))

    def test_unknown_zip_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "99999.*not found"):
            zip_to_coords("99999")


if __name__ == "__main__":
    unittest.main()