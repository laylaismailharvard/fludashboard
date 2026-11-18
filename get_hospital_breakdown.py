import csv
import json
import math
from datetime import date
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
DATASET_ID = "mpgq-jmmr"
METADATA_URL = f"https://data.cdc.gov/api/views/{DATASET_ID}.json"
RESOURCE_URL = f"https://data.cdc.gov/resource/{DATASET_ID}.json"
METRIC_LABELS = (
    ("total_flu_admissions", "total influenza admissions"),
    ("flu_patients_in_icu", "total icu patients hospitalized with influenza"),
    ("flu_patients_in_inpatient_beds", "total patients hospitalized with influenza"),
    ("pediatric_flu_admissions", "total pediatric influenza admissions"),
    ("adult_flu_admissions", "total adult influenza admissions"),
)


def fetch_json(url):
    with urlopen(url, timeout=60) as response:
        return json.load(response)


def get_schema():
    metadata = fetch_json(METADATA_URL)
    columns = [
        column
        for column in metadata.get("columns", [])
        if column.get("fieldName")
    ]
    if not columns:
        raise ValueError("CDC dataset metadata did not contain column definitions")

    flu_columns = [
        column
        for column in columns
        if "flu" in column.get("name", "").lower()
        or "influenza" in column.get("name", "").lower()
        or "flu" in column["fieldName"].lower()
        or "influenza" in column["fieldName"].lower()
    ]
    print("Influenza-related CDC column names:")
    for column in flu_columns:
        print(f"  {column['fieldName']} - {column.get('name', '')}")

    date_column = next(
        (column for column in columns if column.get("name", "").lower() == "week ending date"),
        None,
    )
    state_column = next(
        (
            column
            for column in columns
            if column.get("name", "").strip().lower() == "geographic aggregation"
        ),
        None,
    )
    if date_column is None or state_column is None:
        raise ValueError("CDC dataset is missing its date or jurisdiction field")

    metrics = {}
    labels = {column.get("name", "").strip().lower(): column for column in flu_columns}
    for output_name, label in METRIC_LABELS:
        column = labels.get(label)
        if column is not None:
            metrics[output_name] = column["fieldName"]
    return date_column["fieldName"], state_column["fieldName"], metrics


def download_rows(date_field, state_field, metrics):
    selected_fields = [date_field, state_field, *metrics.values()]
    query = urlencode(
        {
            "$select": ",".join(selected_fields),
            "$limit": "50000",
            "$order": f"{date_field} DESC",
        }
    )
    rows = fetch_json(f"{RESOURCE_URL}?{query}")
    if not isinstance(rows, list) or not rows:
        raise ValueError("CDC dataset returned no hospital data")
    return rows


def numeric_value(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def write_snapshot(rows, date_field, state_field, metrics):
    columns = ["date", "state", *metrics.keys(), "flu_icu_share_percent"]
    path = SNAPSHOTS_DIR / f"flu_hospital_breakdown_{date.today().isoformat()}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized_rows = []
    for row in rows:
        normalized = {
            "date": row.get(date_field, "")[:10],
            "state": row.get(state_field, ""),
        }
        for output_name, source_name in metrics.items():
            normalized[output_name] = row.get(source_name, "")

        icu_count = numeric_value(normalized.get("flu_patients_in_icu"))
        hospitalized_count = numeric_value(
            normalized.get("flu_patients_in_inpatient_beds")
        )
        normalized["flu_icu_share_percent"] = (
            f"{100 * icu_count / hospitalized_count:.2f}"
            if icu_count is not None and hospitalized_count is not None and hospitalized_count > 0
            else ""
        )
        normalized_rows.append(normalized)

    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(
            destination, fieldnames=columns, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(normalized_rows)
    return path, normalized_rows


def print_latest_by_state(rows):
    latest = {}
    for row in rows:
        state = row["state"].strip()
        if state and (state not in latest or row["date"] > latest[state]["date"]):
            latest[state] = row
    print("\nLatest hospital breakdown by jurisdiction:")
    headers = (
        "State",
        "Date",
        "New flu admissions",
        "Flu patients in ICU",
        "Flu patients hospitalized",
        "ICU share",
    )
    formatted = []
    for state, row in sorted(latest.items()):
        formatted.append(
            (
                state,
                row["date"],
                row.get("total_flu_admissions", "") or "NA",
                row.get("flu_patients_in_icu", "") or "NA",
                row.get("flu_patients_in_inpatient_beds", "") or "NA",
                f"{row['flu_icu_share_percent']}%"
                if row["flu_icu_share_percent"]
                else "NA",
            )
        )
    if not formatted:
        print("No jurisdiction rows were returned by the CDC dataset.")
        return
    widths = [
        max(len(header), *(len(row[index]) for row in formatted))
        for index, header in enumerate(headers)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in formatted:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def main():
    try:
        date_field, state_field, metrics = get_schema()
        if not metrics:
            raise ValueError("CDC schema did not contain any requested influenza metrics")
        rows = download_rows(date_field, state_field, metrics)
        path, normalized_rows = write_snapshot(
            rows, date_field, state_field, metrics
        )
    except (OSError, URLError, TimeoutError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        print(f"Could not download the CDC hospital breakdown dataset: {error}")
        return 1

    print(f"\nHospital breakdown snapshot saved to: {path}")
    print(f"Rows saved: {len(normalized_rows)}")
    print_latest_by_state(normalized_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
