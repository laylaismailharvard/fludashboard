import csv
import io
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile


GAZETTEER_PATH = (
    Path(__file__).resolve().parent / "data" / "2024_Gaz_zcta_national.zip"
)


@lru_cache(maxsize=1)
def _load_zcta_coordinates():
    coordinates = {}
    with ZipFile(GAZETTEER_PATH) as archive:
        text_filename = next(
            name for name in archive.namelist() if name.endswith(".txt")
        )
        with archive.open(text_filename) as source:
            reader = csv.reader(
                io.TextIOWrapper(source, encoding="utf-8-sig", newline=""),
                delimiter="\t",
            )
            columns = [column.strip() for column in next(reader)]
            geoid_index = columns.index("GEOID")
            latitude_index = columns.index("INTPTLAT")
            longitude_index = columns.index("INTPTLONG")

            for row in reader:
                values = [value.strip() for value in row]
                if values:
                    coordinates[values[geoid_index]] = (
                        float(values[latitude_index]),
                        float(values[longitude_index]),
                    )
    return coordinates


def zip_to_coords(zip_code: str) -> tuple[float, float]:
    """Return a ZCTA's internal-point latitude and longitude for a ZIP string."""
    if not isinstance(zip_code, str):
        raise TypeError("zip_code must be a five-digit string")
    if len(zip_code) != 5 or not zip_code.isascii() or not zip_code.isdigit():
        raise ValueError(f"Invalid ZIP code {zip_code!r}: expected five digits")

    coordinates = _load_zcta_coordinates().get(zip_code)
    if coordinates is None:
        raise ValueError(f"ZIP code {zip_code} was not found in the Census ZCTA Gazetteer")
    return coordinates