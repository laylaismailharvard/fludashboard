import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from clinic_finder import main as clinic_finder_main
from clinic_finder import nearest_clinics


class NearestClinicsTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.provider_path = Path(self.temporary_directory.name) / "providers.csv"
        columns = [
            "provider_location_guid",
            "loc_name",
            "loc_admin_street1",
            "loc_admin_street2",
            "loc_admin_city",
            "loc_admin_state",
            "loc_admin_zip",
            "web_address",
            "loc_phone",
            "in_stock",
            "latitude",
            "longitude",
        ]
        rows = [
            {
                "provider_location_guid": "far-id",
                "loc_name": "Far stocked clinic",
                "loc_admin_street1": "1 Far St",
                "loc_admin_city": "Boston",
                "loc_admin_state": "MA",
                "loc_admin_zip": "02138",
                "web_address": "https://far.example",
                "loc_phone": "555-0101",
                "in_stock": "true",
                "latitude": "0",
                "longitude": "1",
            },
            {
                "provider_location_guid": "near-id",
                "loc_name": "Nearest stocked clinic",
                "loc_admin_street1": "2 Near St",
                "loc_admin_city": "Boston",
                "loc_admin_state": "MA",
                "loc_admin_zip": "02138",
                "loc_phone": "555-0102",
                "in_stock": "true",
                "latitude": "0",
                "longitude": "0.5",
            },
            {
                "provider_location_guid": "near-id",
                "loc_name": "Nearest stocked clinic",
                "loc_admin_street1": "2 Near St",
                "loc_admin_city": "Boston",
                "loc_admin_state": "MA",
                "loc_admin_zip": "02138",
                "loc_phone": "555-0102",
                "in_stock": "true",
                "latitude": "0",
                "longitude": "0.5",
            },
            {
                "provider_location_guid": "out-of-stock-id",
                "loc_name": "Out of stock clinic",
                "in_stock": "false",
                "latitude": "0",
                "longitude": "0.1",
            },
        ]
        with self.provider_path.open("w", newline="", encoding="utf-8") as source:
            writer = csv.DictWriter(source, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_returns_nearest_in_stock_clinics_with_details(self):
        with (
            patch("clinic_finder.PROVIDER_DATA_PATH", self.provider_path),
            patch("clinic_finder.zip_to_coords", return_value=(0.0, 0.0)),
        ):
            clinics = nearest_clinics("02138", n=2)

        self.assertEqual(
            [clinic["name"] for clinic in clinics],
            ["Nearest stocked clinic", "Far stocked clinic"],
        )
        self.assertAlmostEqual(clinics[0]["distance_miles"], 34.55, places=2)
        self.assertEqual(clinics[0]["address"], "2 Near St, Boston, MA, 02138")
        self.assertEqual(clinics[0]["phone"], "555-0102")
        self.assertIsNone(clinics[0]["website"])
        self.assertNotIn("Out of stock clinic", [clinic["name"] for clinic in clinics])


class ClinicFinderCliTests(unittest.TestCase):
    def test_bad_zip_format_gets_friendly_message(self):
        for zip_code in ("abcd1", "0213"):
            with self.subTest(zip_code=zip_code):
                output = io.StringIO()
                with patch("builtins.input", return_value=zip_code):
                    with redirect_stdout(output):
                        clinic_finder_main()
                self.assertIn("valid five-digit ZIP code", output.getvalue())

    def test_unknown_zip_gets_friendly_message(self):
        output = io.StringIO()
        with (
            patch("builtins.input", return_value="99999"),
            patch(
                "clinic_finder.nearest_clinics",
                side_effect=ValueError("ZIP code 99999 was not found"),
            ),
            redirect_stdout(output),
        ):
            clinic_finder_main()
        self.assertIn("99999 was not found", output.getvalue())


if __name__ == "__main__":
    unittest.main()