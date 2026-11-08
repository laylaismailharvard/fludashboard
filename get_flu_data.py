import csv
import io
import math
from datetime import date, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


DATA_DIR = Path(__file__).resolve().parent / "data"
FLUSIGHT_URL = (
    "https://raw.githubusercontent.com/cdcepi/FluSight-forecast-hub/"
    "main/target-data/target-hospital-admissions.csv"
)
CDC_HRD_URL = "https://data.cdc.gov/resource/mpgq-jmmr.csv"
CSV_COLUMNS = ("date", "location", "location_name", "value", "weekly_rate")
CDC_COLUMNS = ("weekendingdate", "jurisdiction", "totalconfflunewadm")
STATE_NAMES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}
JURISDICTION_NAMES = {
    **STATE_NAMES,
    "DC": "District of Columbia",
    "PR": "Puerto Rico",
}
JURISDICTION_CODES = {
    "AL": "01",
    "AK": "02",
    "AZ": "04",
    "AR": "05",
    "CA": "06",
    "CO": "08",
    "CT": "09",
    "DE": "10",
    "DC": "11",
    "FL": "12",
    "GA": "13",
    "HI": "15",
    "ID": "16",
    "IL": "17",
    "IN": "18",
    "IA": "19",
    "KS": "20",
    "KY": "21",
    "LA": "22",
    "ME": "23",
    "MD": "24",
    "MA": "25",
    "MI": "26",
    "MN": "27",
    "MS": "28",
    "MO": "29",
    "MT": "30",
    "NE": "31",
    "NV": "32",
    "NH": "33",
    "NJ": "34",
    "NM": "35",
    "NY": "36",
    "NC": "37",
    "ND": "38",
    "OH": "39",
    "OK": "40",
    "OR": "41",
    "PA": "42",
    "RI": "44",
    "SC": "45",
    "SD": "46",
    "TN": "47",
    "TX": "48",
    "UT": "49",
    "VT": "50",
    "VA": "51",
    "WA": "53",
    "WV": "54",
    "WI": "55",
    "WY": "56",
    "PR": "72",
}


def download(url):
    with urlopen(url, timeout=60) as response:
        return response.read()


def parse_csv(payload):
    text = payload.decode("utf-8-sig")
    return csv.DictReader(io.StringIO(text, newline=""))


def load_flusight(payload):
    reader = parse_csv(payload)
    if not reader.fieldnames or not set(CSV_COLUMNS).issubset(reader.fieldnames):
        raise ValueError("FluSight CSV is missing required columns")
    rows = list(reader)
    if not rows:
        raise ValueError("FluSight CSV contains no data")
    return rows


def load_cdc_hrd(payload):
    reader = parse_csv(payload)
    if not reader.fieldnames or not set(CDC_COLUMNS).issubset(reader.fieldnames):
        raise ValueError("CDC HRD CSV is missing required columns")

    rows = []
    for row in reader:
        code = row["jurisdiction"].strip().upper()
        if code not in JURISDICTION_NAMES or not row["totalconfflunewadm"]:
            continue
        rows.append(
            {
                "date": row["weekendingdate"][:10],
                "location": JURISDICTION_CODES[code],
                "location_name": JURISDICTION_NAMES[code],
                "value": row["totalconfflunewadm"],
                "weekly_rate": "",
            }
        )
    if not rows:
        raise ValueError("CDC HRD CSV contains no state admission data")
    return rows


def save_snapshot(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows):
    dates = [date.fromisoformat(row["date"][:10]) for row in rows]
    states = {
        row["location_name"]
        for row in rows
        if row["location_name"] in STATE_NAMES.values()
    }
    has_dc = any(row["location_name"] == "District of Columbia" for row in rows)
    print(f"Date range: {min(dates)} to {max(dates)}")
    print(f"Number of states: {len(states)}")
    print(f"District of Columbia present: {'yes' if has_dc else 'no'}")

    massachusetts = sorted(
        (row for row in rows if row["location_name"] == "Massachusetts"),
        key=lambda row: row["date"],
        reverse=True,
    )[:5]
    print("Five most recent weeks for Massachusetts:")
    if not massachusetts:
        print("No Massachusetts data available.")
    for row in massachusetts:
        print(f"  {row['date']}: {row['value']}")


def save_chart(rows, path):
    import matplotlib.pyplot as plt

    fig, axis = plt.subplots(figsize=(10, 6))
    for state in ("Massachusetts", "New York", "California"):
        state_rows = sorted(
            (row for row in rows if row["location_name"] == state),
            key=lambda row: row["date"],
        )
        if state_rows:
            dates = [
                datetime.strptime(row["date"][:10], "%Y-%m-%d")
                for row in state_rows
            ]
            values = [
                float(value)
                if (value := row["value"].strip())
                and value.lower() not in {"na", "n/a"}
                else math.nan
                for row in state_rows
            ]
            axis.plot(dates, values, label=state)

    if not axis.lines:
        plt.close(fig)
        raise ValueError("No data available for Massachusetts, New York, or California")

    axis.set_title("Weekly Flu Hospital Admissions")
    axis.set_xlabel("Week ending")
    axis.set_ylabel("Admissions")
    axis.legend()
    axis.grid(True, alpha=0.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    try:
        rows = load_flusight(download(FLUSIGHT_URL))
        source = "CDC FluSight forecast hub"
    except (OSError, URLError, TimeoutError, UnicodeError, csv.Error, ValueError) as error:
        print(f"FluSight download failed ({error}); trying CDC HRD.")
        from urllib.parse import urlencode

        query = urlencode(
            {
                "$select": ",".join(CDC_COLUMNS),
                "$limit": "50000",
            }
        )
        rows = load_cdc_hrd(download(f"{CDC_HRD_URL}?{query}"))
        source = "CDC Weekly Hospital Respiratory Data (HRD)"

    print(f"Source used: {source}")
    today = date.today().isoformat()
    snapshot_path = DATA_DIR / "snapshots" / f"flu_admissions_{today}.csv"
    save_snapshot(rows, snapshot_path)
    print(f"Snapshot saved to: {snapshot_path}")

    summarize(rows)
    chart_path = DATA_DIR / "flu_admissions.png"
    save_chart(rows, chart_path)
    print(f"Chart saved to: {chart_path}")


if __name__ == "__main__":
    main()
