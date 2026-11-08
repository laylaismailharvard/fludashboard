import csv
import math
from datetime import date, timedelta
from pathlib import Path


SNAPSHOTS_DIR = Path(__file__).resolve().parent / "data" / "snapshots"
REQUIRED_COLUMNS = {"date", "location", "location_name", "value", "weekly_rate"}
STATE_NAMES = {
    "Alabama",
    "Alaska",
    "Arizona",
    "Arkansas",
    "California",
    "Colorado",
    "Connecticut",
    "Delaware",
    "Florida",
    "Georgia",
    "Hawaii",
    "Idaho",
    "Illinois",
    "Indiana",
    "Iowa",
    "Kansas",
    "Kentucky",
    "Louisiana",
    "Maine",
    "Maryland",
    "Massachusetts",
    "Michigan",
    "Minnesota",
    "Mississippi",
    "Missouri",
    "Montana",
    "Nebraska",
    "Nevada",
    "New Hampshire",
    "New Jersey",
    "New Mexico",
    "New York",
    "North Carolina",
    "North Dakota",
    "Ohio",
    "Oklahoma",
    "Oregon",
    "Pennsylvania",
    "Rhode Island",
    "South Carolina",
    "South Dakota",
    "Tennessee",
    "Texas",
    "Utah",
    "Vermont",
    "Virginia",
    "Washington",
    "West Virginia",
    "Wisconsin",
    "Wyoming",
}
JURISDICTIONS = STATE_NAMES | {"District of Columbia"}
REPORTING_REQUIRED_DATE = date(2024, 11, 1)


def parse_date(value):
    return date.fromisoformat(value.strip()[:10])


def parse_admissions(value):
    try:
        admissions = float(value)
    except (TypeError, ValueError):
        return None
    return admissions if math.isfinite(admissions) else None


def load_latest_snapshot(directory):
    snapshots = sorted(directory.glob("flu_admissions_*.csv"))
    if not snapshots:
        raise FileNotFoundError(f"No flu_admissions_*.csv files found in {directory}")

    path = snapshots[-1]
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"{path.name} is missing one or more required columns")
        rows = list(reader)
    return path, rows


def print_table(headers, rows):
    widths = [
        max(len(header), *(len(str(row[index])) for row in rows))
        for index, header in enumerate(headers)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(str(value).ljust(widths[index]) for index, value in enumerate(row)))


def recent_massachusetts_rows(rows):
    massachusetts = [
        row for row in rows if row.get("location_name", "").strip() == "Massachusetts"
    ]
    return sorted(massachusetts, key=lambda row: parse_date(row["date"]), reverse=True)


def most_recent_by_state(rows):
    latest = {}
    for row in rows:
        name = row.get("location_name", "").strip()
        if name not in JURISDICTIONS:
            continue
        if name not in latest or parse_date(row["date"]) > parse_date(latest[name]["date"]):
            latest[name] = row
    return sorted(
        latest.values(),
        key=lambda row: (
            parse_admissions(row.get("value", "")) is not None,
            parse_admissions(row.get("value", "")) or 0,
        ),
        reverse=True,
    )


def run_checks(rows, today=None):
    today = today or date.today()
    parsed_dates = [parse_date(row["date"]) for row in rows]
    latest_date = max(parsed_dates) if parsed_dates else None
    recent_ok = (
        latest_date is not None
        and today - timedelta(weeks=3) <= latest_date <= today
    )

    present = {row.get("location_name", "").strip() for row in rows}
    missing_jurisdictions = sorted(JURISDICTIONS - present)

    missing_admissions = []
    negative_admissions = []
    for index, row in enumerate(rows, start=2):
        value = parse_admissions(row.get("value", ""))
        if value is None:
            missing_admissions.append(
                (
                    parse_date(row["date"]),
                    row.get("location_name", "").strip()
                    or row.get("location", "").strip()
                    or "Unknown",
                )
            )
        elif value < 0:
            negative_admissions.append(index)

    missing_states = sorted({name for _, name in missing_admissions})
    missing_date_range = (
        f"{min(day for day, _ in missing_admissions)} to "
        f"{max(day for day, _ in missing_admissions)}"
        if missing_admissions
        else "none"
    )
    missing_after_required_date = [
        (day, name)
        for day, name in missing_admissions
        if day > REPORTING_REQUIRED_DATE
    ]

    massachusetts_dates = sorted(
        parse_date(row["date"])
        for row in rows
        if row.get("location_name", "").strip() == "Massachusetts"
    )
    skipped_weeks = any(
        later - earlier != timedelta(days=7)
        for earlier, later in zip(massachusetts_dates, massachusetts_dates[1:])
    )
    has_massachusetts_weeks = len(massachusetts_dates) >= 2
    continuous_ok = has_massachusetts_weeks and not skipped_weeks

    alabama_codes = {
        row.get("location", "").strip()
        for row in rows
        if row.get("location_name", "").strip() == "Alabama"
    }
    leading_zero_ok = bool(alabama_codes) and alabama_codes == {"01"}

    checks = [
        (
            "Most recent date is within the last three weeks",
            recent_ok,
            f"latest date: {latest_date if latest_date else 'none'}",
        ),
        (
            "All 50 states plus DC are present",
            not missing_jurisdictions,
            (
                "all 50 states plus DC are present"
                if not missing_jurisdictions
                else "missing: " + ", ".join(missing_jurisdictions)
            ),
        ),
        (
            "No admission values are missing or negative",
            not negative_admissions and not missing_after_required_date,
            (
                f"{len(missing_admissions)} missing value(s) in "
                f"{len(missing_states)} state(s)/jurisdiction(s) "
                f"({', '.join(missing_states) if missing_states else 'none'}); "
                f"date range: {missing_date_range}; "
                f"{len(missing_after_required_date)} missing after "
                f"{REPORTING_REQUIRED_DATE}"
                + (
                    f"; {len(negative_admissions)} negative value(s) on "
                    f"CSV row(s): {', '.join(map(str, negative_admissions[:10]))}"
                    if negative_admissions
                    else "; no negative values"
                )
            ),
        ),
        (
            "Massachusetts has no skipped weeks",
            continuous_ok,
            (
                "every consecutive date is exactly 7 days apart"
                if continuous_ok
                else "Massachusetts dates are missing or not exactly 7 days apart"
            ),
        ),
        (
            'Alabama location code is "01"',
            leading_zero_ok,
            (
                'Alabama location code is "01"'
                if leading_zero_ok
                else f"found code(s): {', '.join(sorted(alabama_codes)) or 'none'}"
            ),
        ),
    ]
    return checks


def main():
    try:
        path, rows = load_latest_snapshot(SNAPSHOTS_DIR)
    except (OSError, ValueError) as error:
        print(f"FAIL: Could not load flu snapshot: {error}")
        return 1

    print(f"Loaded: {path}")
    print(f"Rows: {len(rows)}")

    try:
        massachusetts = recent_massachusetts_rows(rows)[:10]
        print("\nMassachusetts: 10 most recent weeks")
        print_table(
            ("Date", "Flu admissions", "Weekly rate per 100,000"),
            [
                (
                    row["date"][:10],
                    row["value"] or "N/A",
                    row["weekly_rate"] or "N/A",
                )
                for row in massachusetts
            ],
        )

        print("\nMost recent week for each state")
        latest_by_state = most_recent_by_state(rows)
        print_table(
            ("State", "Date", "Flu admissions"),
            [
                (
                    row["location_name"],
                    row["date"][:10],
                    row["value"] or "N/A",
                )
                for row in latest_by_state
            ],
        )
    except (KeyError, ValueError) as error:
        print(f"FAIL: Could not display snapshot tables: {error}")
        return 1

    checks = run_checks(rows)
    print("\nData checks")
    for description, passed, explanation in checks:
        print(f"{'PASS' if passed else 'FAIL'}: {description} - {explanation}")

    failed = [description for description, passed, _ in checks if not passed]
    if failed:
        print("\nFailed checks:")
        for description in failed:
            print(f"- {description}")
        return 1
    print("\nData looks good")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
