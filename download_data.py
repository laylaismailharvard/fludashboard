import csv
import io
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile


DATA_DIR = Path(__file__).resolve().parent / "data"
CLINIC_URL = (
    "https://data.cdc.gov/api/v3/views/bugr-bbfr/export.csv?accessType=DOWNLOAD"
)
CENSUS_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"
    "2024_Gazetteer/2024_Gaz_zcta_national.zip"
)


def download(url, destination):
    with urlopen(url, timeout=60) as response, destination.open("wb") as output:
        output.write(response.read())


def print_csv_summary(path, label):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        columns = next(reader)
        row_count = sum(1 for _ in reader)
    print(f"{label}: {row_count} rows")
    print(f"Columns: {', '.join(columns)}")


def print_gazetteer_summary(path):
    with ZipFile(path) as archive:
        text_file = next(name for name in archive.namelist() if name.endswith(".txt"))
        with archive.open(text_file) as source:
            reader = csv.reader(
                io.TextIOWrapper(source, encoding="utf-8-sig", newline=""),
                delimiter="\t",
            )
            columns = next(reader)
            row_count = sum(1 for _ in reader)
    print(f"Census ZCTA Gazetteer: {row_count} rows")
    print(f"Columns: {', '.join(columns)}")


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    clinic_path = DATA_DIR / "flu_vaccinating_provider_locations.csv"
    census_path = DATA_DIR / "2024_Gaz_zcta_national.zip"

    download(CLINIC_URL, clinic_path)
    download(CENSUS_URL, census_path)

    print_csv_summary(clinic_path, "Vaccines.gov flu providers")
    print_gazetteer_summary(census_path)


if __name__ == "__main__":
    main()