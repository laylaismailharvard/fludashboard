import csv
import io
from datetime import date
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from get_flu_data import FORECAST_JURISDICTION_NAMES


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
ER_VISITS_URL = (
    "https://raw.githubusercontent.com/cdcepi/FluSight-forecast-hub/"
    "main/target-data/target-ed-visits-prop.csv"
)
REQUIRED_COLUMNS = ("date", "location_name", "value", "location")
SNAPSHOT_COLUMNS = REQUIRED_COLUMNS


def download_rows():
    with urlopen(ER_VISITS_URL, timeout=60) as response:
        payload = response.read()
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames or not set(REQUIRED_COLUMNS).issubset(reader.fieldnames):
        raise ValueError("FluSight ER-visit CSV is missing required columns")
    print("ER-visit source columns: " + ", ".join(reader.fieldnames))

    rows = [
        row
        for row in reader
        if row.get("location_name", "").strip() in FORECAST_JURISDICTION_NAMES
    ]
    if not rows:
        raise ValueError("FluSight ER-visit data contains no state or DC rows")
    return rows


def save_snapshot(rows):
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    path = SNAPSHOTS_DIR / f"flu_er_visits_{date.today().isoformat()}.csv"
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(
            destination, fieldnames=SNAPSHOT_COLUMNS, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def print_massachusetts(rows):
    recent = sorted(
        (row for row in rows if row["location_name"] == "Massachusetts"),
        key=lambda row: row["date"],
        reverse=True,
    )[:5]
    print("\nFive most recent ER-visit weeks for Massachusetts:")
    print("Week ending | ER visits due to flu")
    print("------------+---------------------")
    if not recent:
        print("No Massachusetts ER-visit rows are available.")
        return

    for row in recent:
        try:
            proportion = float(row["value"])
        except (TypeError, ValueError):
            percentage = "N/A"
        else:
            percentage = (
                f"{100 * proportion:.2f}%"
                if proportion >= 0
                else "N/A"
            )
        print(f"{row['date']}  | {percentage}")


def main():
    try:
        rows = download_rows()
        path = save_snapshot(rows)
    except (OSError, URLError, TimeoutError, UnicodeError, csv.Error, ValueError) as error:
        print(f"Could not download FluSight ER-visit data: {error}")
        return 1

    states = {row["location_name"] for row in rows}
    print(f"Snapshot saved to: {path}")
    print(f"Rows saved: {len(rows)}")
    print(f"States plus DC represented: {len(states)}")
    print_massachusetts(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
