import csv
import math
from pathlib import Path
from textwrap import wrap

from location_lookup import zip_to_coords


PROVIDER_DATA_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "flu_vaccinating_provider_locations.csv"
)
EARTH_RADIUS_MILES = 3958.7613


def _haversine_miles(latitude_a, longitude_a, latitude_b, longitude_b):
    latitude_a, longitude_a, latitude_b, longitude_b = map(
        math.radians, (latitude_a, longitude_a, latitude_b, longitude_b)
    )
    latitude_delta = latitude_b - latitude_a
    longitude_delta = longitude_b - longitude_a
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_a)
        * math.cos(latitude_b)
        * math.sin(longitude_delta / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(min(1, haversine)))


def _optional_field(row, name):
    value = row.get(name, "").strip()
    return value if value and value != "-" else None


def nearest_clinics(zip_code: str, n: int = 5) -> list[dict]:
    """Return the nearest in-stock flu providers to a ZIP code."""
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError("n must be a non-negative integer")
    if n < 0:
        raise ValueError("n must be a non-negative integer")

    origin_latitude, origin_longitude = zip_to_coords(zip_code)
    if n == 0:
        return []

    ranked_clinics = []
    seen_provider_ids = set()
    with PROVIDER_DATA_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row.get("in_stock", "").strip().lower() != "true":
                continue
            provider_id = row.get("provider_location_guid", "").strip()
            if provider_id and provider_id in seen_provider_ids:
                continue
            try:
                latitude = float(row["latitude"])
                longitude = float(row["longitude"])
            except (KeyError, ValueError):
                continue
            if provider_id:
                seen_provider_ids.add(provider_id)

            distance = _haversine_miles(
                origin_latitude, origin_longitude, latitude, longitude
            )
            address_parts = [
                _optional_field(row, field)
                for field in (
                    "loc_admin_street1",
                    "loc_admin_street2",
                    "loc_admin_city",
                    "loc_admin_state",
                    "loc_admin_zip",
                )
            ]
            clinic = {
                "name": _optional_field(row, "loc_name"),
                "address": ", ".join(part for part in address_parts if part),
                "distance_miles": round(distance, 2),
                "website": _optional_field(row, "web_address"),
                "phone": _optional_field(row, "loc_phone"),
            }
            ranked_clinics.append((distance, clinic))

    ranked_clinics.sort(key=lambda result: result[0])
    return [clinic for _, clinic in ranked_clinics[:n]]


def _print_clinic_table(clinics):
    widths = (3, 30, 42, 9, 34)
    headers = ("#", "Clinic", "Address", "Miles", "Phone / website")
    print(
        f"{headers[0]:>{widths[0]}}  {headers[1]:<{widths[1]}}  "
        f"{headers[2]:<{widths[2]}}  {headers[3]:>{widths[3]}}  "
        f"{headers[4]:<{widths[4]}}"
    )
    print(
        f"{'-' * widths[0]}  {'-' * widths[1]}  {'-' * widths[2]}  "
        f"{'-' * widths[3]}  {'-' * widths[4]}"
    )

    for number, clinic in enumerate(clinics, start=1):
        values = (
            str(number),
            clinic["name"] or "Unknown clinic",
            clinic["address"] or "Address unavailable",
            f'{clinic["distance_miles"]:.2f}',
            clinic["phone"] or clinic["website"] or "Not available",
        )
        cells = [
            [values[0]],
            wrap(values[1], widths[1]),
            wrap(values[2], widths[2]),
            [values[3]],
            wrap(values[4], widths[4]),
        ]
        line_count = max(len(cell) for cell in cells)
        for line_number in range(line_count):
            line = [cell[line_number] if line_number < len(cell) else "" for cell in cells]
            print(
                f"{line[0]:>{widths[0]}}  {line[1]:<{widths[1]}}  "
                f"{line[2]:<{widths[2]}}  {line[3]:>{widths[3]}}  "
                f"{line[4]:<{widths[4]}}"
            )


def main():
    zip_code = input("Enter your five-digit ZIP code: ").strip()
    if len(zip_code) != 5 or not zip_code.isascii() or not zip_code.isdigit():
        print("Please enter a valid five-digit ZIP code.")
        return

    try:
        clinics = nearest_clinics(zip_code, n=5)
    except ValueError:
        print(
            f"Sorry, ZIP code {zip_code} was not found in the Census ZCTA Gazetteer. "
            "Please check it and try again."
        )
        return

    if not clinics:
        print(f"No in-stock flu vaccine clinics were found near {zip_code}.")
        return

    print(f"\nFive nearest flu vaccine clinics to {zip_code}:\n")
    _print_clinic_table(clinics)


if __name__ == "__main__":
    main()