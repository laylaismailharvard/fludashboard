import csv
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import call_to_action as call_to_action_module
import check_flu_data


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
FORECASTS_DIR = ROOT_DIR / "data" / "forecasts"
STATE_LINKS_PATH = ROOT_DIR / "state_links.csv"
EXPECTED_COLUMNS = {"location", "location_name", "forecast_origin",
                    "forecast_date", "horizon_week", "forecast_value",
                    "lower_50", "upper_50", "lower_95", "upper_95"}
FORECAST_VALUE_COLUMNS = (
    "forecast_value",
    "lower_50",
    "upper_50",
    "lower_95",
    "upper_95",
)
ER_VISITS_PATTERN = "flu_er_visits_*.csv"


def report(results, name, passed, explanation):
    status = passed if isinstance(passed, str) else ("PASS" if passed else "FAIL")
    results.append((name, status, explanation))


def read_forecast(path):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not EXPECTED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"{path.name} is missing required forecast columns")
        return list(reader)


def get_latest_values(snapshot_rows):
    latest = {}
    for row in snapshot_rows:
        name = row.get("location_name", "").strip()
        if name not in check_flu_data.JURISDICTIONS:
            continue
        value = check_flu_data.parse_admissions(row.get("value", ""))
        if value is None:
            continue
        observed_date = check_flu_data.parse_date(row["date"])
        if name not in latest or observed_date > latest[name][0]:
            latest[name] = (observed_date, value)
    return latest


def covers_all_forecasts(forecasts):
    expected_names = check_flu_data.JURISDICTIONS
    names = {row.get("location_name", "").strip() for row in forecasts}
    return (
        len(forecasts) == len(expected_names) * 4
        and names == expected_names
        and all(
            sum(
                row.get("location_name", "").strip() == name
                and row.get("horizon_week", "").strip() == str(horizon)
                for row in forecasts
            )
            == 1
            for name in expected_names
            for horizon in (1, 2, 3, 4)
        )
    )


def validate_forecast(path, forecasts, snapshot_rows, results):
    location_names = {row.get("location_name", "").strip() for row in forecasts}
    expected_names = check_flu_data.JURISDICTIONS
    report(
        results,
        "Baseline forecast contains all 50 states plus DC",
        covers_all_forecasts(forecasts),
        (
            f"{len(forecasts)} rows, {len(location_names)} unique locations "
            f"in {path.name}"
        ),
    )

    latest_values = get_latest_values(snapshot_rows)
    mismatches = []
    for row in forecasts:
        name = row.get("location_name", "").strip()
        expected = latest_values.get(name)
        try:
            forecast_value = float(row["forecast_value"])
        except (KeyError, TypeError, ValueError):
            mismatches.append(f"{name}: invalid forecast value")
            continue
        if expected is None:
            mismatches.append(f"{name}: no observed admission value")
        elif not math.isclose(forecast_value, expected[1], rel_tol=1e-9, abs_tol=1e-9):
            mismatches.append(
                f"{name}: forecast {forecast_value:g}, latest observed {expected[1]:g}"
            )
    report(
        results,
        "Forecast point equals each location's latest observed value",
        not mismatches and len(latest_values) == len(expected_names),
        (
            "all point forecasts match the newest non-missing observations"
            if not mismatches and len(latest_values) == len(expected_names)
            else "; ".join(mismatches[:8])
            or f"only {len(latest_values)} of 51 locations have observed values"
        ),
    )

    negative = []
    outside_ranges = []
    parsed_forecasts = []
    for row in forecasts:
        name = row.get("location_name", "").strip()
        try:
            values = {column: float(row[column]) for column in FORECAST_VALUE_COLUMNS}
            horizon = int(row["horizon_week"])
        except (KeyError, TypeError, ValueError):
            negative.append(f"{name}: invalid forecast/range number")
            continue
        if not all(math.isfinite(value) for value in values.values()):
            negative.append(f"{name}: non-finite forecast/range number")
        elif any(value < 0 for value in values.values()):
            negative.append(f"{name}: negative forecast/range value")
        if (
            values["lower_95"] > values["lower_50"]
            or values["upper_50"] > values["upper_95"]
        ):
            outside_ranges.append(name)
        parsed_forecasts.append((name, horizon, values))

    report(
        results,
        "No forecast or range value is negative",
        not negative and len(parsed_forecasts) == len(forecasts),
        "all forecast and range values are finite and nonnegative"
        if not negative
        else "; ".join(negative[:8]),
    )
    report(
        results,
        "50% ranges are contained within 95% ranges",
        not outside_ranges and not negative,
        "all 50% lower/upper bounds are inside the corresponding 95% bounds"
        if not outside_ranges and not negative
        else "outside for: " + ", ".join(sorted(set(outside_ranges))[:8]),
    )

    grouped = {}
    for name, horizon, values in parsed_forecasts:
        grouped.setdefault(name, {})[horizon] = (
            values["upper_50"] - values["lower_50"],
            values["upper_95"] - values["lower_95"],
        )
    width_failures = []
    for name in sorted(expected_names):
        widths = grouped.get(name, {})
        if set(widths) != {1, 2, 3, 4}:
            width_failures.append(f"{name}: missing forecast horizon")
            continue
        if any(
            widths[later][band] + 1e-9 < widths[earlier][band]
            for band in range(2)
            for earlier, later in zip((1, 2, 3), (2, 3, 4))
        ):
            width_failures.append(f"{name}: range narrows")
    report(
        results,
        "Range widths do not decrease from week 1 to week 4",
        not width_failures,
        "50% and 95% range widths stay the same or widen at each horizon"
        if not width_failures
        else "; ".join(width_failures[:8]),
    )


def check_url(item):
    state, url = item
    try:
        parsed_url = urlsplit(url)
        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or any(character.isspace() for character in url)
        ):
            return state, url, "FAIL", "invalid URL"
        parsed_url.port
    except ValueError as error:
        return state, url, "FAIL", f"invalid URL: {error}"

    request = Request(url, headers={"User-Agent": "FluDataProjectChecks/1.0"})
    try:
        with urlopen(request, timeout=10) as response:
            status = response.getcode()
            response.read(1)
        if 200 <= status < 400:
            return state, url, "PASS", f"HTTP {status}"
        return state, url, "CHECK BY HAND", f"HTTP {status}"
    except HTTPError as error:
        status = "FAIL" if error.code == 404 else "CHECK BY HAND"
        return state, url, status, f"HTTP {error.code} {error.reason}"
    except (URLError, TimeoutError, OSError) as error:
        return state, url, "CHECK BY HAND", str(error)


def main():
    results = []
    try:
        test_run = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-v"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        test_output = (test_run.stdout + test_run.stderr).strip().splitlines()
        test_summary = next(
            (line.strip() for line in reversed(test_output) if " tests in " in line),
            "unit-test output did not include a test count",
        )
        report(
            results,
            "Existing clinic finder and location lookup unit tests",
            test_run.returncode == 0,
            test_summary if test_run.returncode == 0 else (test_output[-1] if test_output else "no output"),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        report(
            results,
            "Existing clinic finder and location lookup unit tests",
            False,
            str(error),
        )

    try:
        from zip_to_state import run_zip_tests

        zip_test_status = run_zip_tests()
        report(
            results,
            "ZIP-to-state examples pass",
            zip_test_status == 0,
            "all five required ZIP examples passed"
            if zip_test_status == 0
            else "one or more required ZIP examples failed",
        )
    except (ImportError, OSError, ValueError) as error:
        report(results, "ZIP-to-state examples pass", False, str(error))

    snapshot_path = None
    snapshot_rows = []
    try:
        snapshot_path, snapshot_rows = check_flu_data.load_latest_snapshot(
            SNAPSHOTS_DIR
        )
        all_dates = [
            check_flu_data.parse_date(row["date"])
            for row in snapshot_rows
            if row.get("date")
        ]
        latest_date = max(all_dates) if all_dates else None
        is_recent = (
            latest_date is not None
            and date.today() - timedelta(weeks=3) <= latest_date <= date.today()
        )
        report(
            results,
            "Snapshot exists and is no more than three weeks old",
            is_recent,
            f"{snapshot_path.name}; most recent date: {latest_date or 'none'}",
        )
    except (OSError, ValueError, KeyError) as error:
        report(results, "Snapshot exists and is no more than three weeks old", False, str(error))
        report(results, "Existing flu-data checks", False, "cannot run without a valid snapshot")

    if snapshot_path is not None:
        existing_checks = check_flu_data.run_checks(snapshot_rows)
        for name, passed, explanation in existing_checks:
            report(results, f"Data validation: {name}", passed, explanation)

    forecast_files = sorted(FORECASTS_DIR.glob("baseline_*.csv"))
    if not forecast_files:
        report(
            results,
            "Baseline forecast contains all 50 states plus DC",
            False,
            f"No baseline_*.csv forecast found in {FORECASTS_DIR}",
        )
        for name in (
            "Forecast point equals each location's latest observed value",
            "No forecast or range value is negative",
            "50% ranges are contained within 95% ranges",
            "Range widths do not decrease from week 1 to week 4",
        ):
            report(results, name, False, "cannot validate without a forecast file")
    else:
        forecast_path = forecast_files[-1]
        try:
            forecasts = read_forecast(forecast_path)
            if snapshot_path is None:
                report(
                    results,
                    "Baseline forecast contains all 50 states plus DC",
                    covers_all_forecasts(forecasts),
                    f"{len(forecasts)} rows in {forecast_path.name}; snapshot unavailable",
                )
                for name in (
                    "Forecast point equals each location's latest observed value",
                    "No forecast or range value is negative",
                    "50% ranges are contained within 95% ranges",
                    "Range widths do not decrease from week 1 to week 4",
                ):
                    report(results, name, False, "cannot compare without a valid snapshot")
            else:
                validate_forecast(forecast_path, forecasts, snapshot_rows, results)
        except (OSError, ValueError, KeyError, TypeError) as error:
            for name in (
                "Baseline forecast contains all 50 states plus DC",
                "Forecast point equals each location's latest observed value",
                "No forecast or range value is negative",
                "50% ranges are contained within 95% ranges",
                "Range widths do not decrease from week 1 to week 4",
            ):
                report(results, name, False, f"could not validate {forecast_path.name}: {error}")

    improved_files = sorted(FORECASTS_DIR.glob("improved_*.csv"))
    if not improved_files:
        report(
            results,
            "Improved forecast contains all 50 states plus DC",
            False,
            f"No improved_*.csv forecast found in {FORECASTS_DIR}",
        )
    else:
        improved_path = improved_files[-1]
        try:
            improved_rows = read_forecast(improved_path)
            improved_complete = covers_all_forecasts(improved_rows)
            report(
                results,
                "Improved forecast contains all 50 states plus DC",
                improved_complete,
                f"{len(improved_rows)} rows in {improved_path.name}",
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            report(
                results,
                "Improved forecast contains all 50 states plus DC",
                False,
                f"could not validate {improved_path.name}: {error}",
            )

    er_files = sorted(SNAPSHOTS_DIR.glob(ER_VISITS_PATTERN))
    if not er_files:
        report(
            results,
            "ER visit data covers every state plus DC",
            False,
            f"No {ER_VISITS_PATTERN} file found; run `python get_er_visits.py`",
        )
    else:
        er_path = er_files[-1]
        try:
            with er_path.open("r", encoding="utf-8-sig", newline="") as source:
                er_reader = csv.DictReader(source)
                required = {"date", "location_name", "value", "location"}
                if not er_reader.fieldnames or not required.issubset(er_reader.fieldnames):
                    raise ValueError(f"{er_path.name} is missing required ER columns")
                er_rows = list(er_reader)
            er_dates = [row["date"] for row in er_rows if row.get("date")]
            latest_er_date = max(er_dates) if er_dates else None
            observed_er_states = set()
            latest_er_states = set()
            for row in er_rows:
                value = check_flu_data.parse_admissions(row.get("value", ""))
                if value is not None and value >= 0:
                    state = row.get("location_name", "").strip()
                    observed_er_states.add(state)
                    if row.get("date") == latest_er_date:
                        latest_er_states.add(state)
            missing_er_states = sorted(
                check_flu_data.JURISDICTIONS - observed_er_states
            )
            latest_missing_states = sorted(
                check_flu_data.JURISDICTIONS - latest_er_states
            )
            report(
                results,
                "ER visit data covers every state plus DC",
                not missing_er_states,
                (
                    f"{len(observed_er_states)} jurisdictions have non-missing "
                    f"ER values in {er_path.name}; "
                    + (
                        f"latest week {latest_er_date} also covers all 51."
                        if not latest_missing_states
                        else f"latest week {latest_er_date} has missing values for "
                        f"{', '.join(latest_missing_states)}; those remain missing, not zero."
                    )
                    if not missing_er_states
                    else f"missing values for {', '.join(missing_er_states)} "
                    f"on {latest_er_date or 'no date'}"
                ),
            )
        except (OSError, csv.Error, ValueError, KeyError, TypeError) as error:
            report(
                results,
                "ER visit data covers every state plus DC",
                False,
                str(error),
            )

    try:
        with STATE_LINKS_PATH.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            valid_headers = reader.fieldnames == ["state", "flu_page_url"]
            link_rows = list(reader)
        names = [row.get("state", "").strip() for row in link_rows]
        urls = [row.get("flu_page_url", "").strip() for row in link_rows]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        missing = sorted(check_flu_data.JURISDICTIONS - set(names))
        extra = sorted(set(names) - check_flu_data.JURISDICTIONS)
        valid_links = (
            valid_headers
            and len(link_rows) == 51
            and not duplicates
            and not missing
            and not extra
            and all(url.startswith("https://") for url in urls)
        )
        explanation = (
            "51 unique jurisdictions, all present, URLs use HTTPS"
            if valid_links
            else (
                f"{len(link_rows)} rows; missing: {', '.join(missing) or 'none'}; "
                f"duplicates: {', '.join(duplicates) or 'none'}; "
                f"extra: {', '.join(extra) or 'none'}; "
                f"non-HTTPS URLs: {sum(not url.startswith('https://') for url in urls)}"
            )
        )
        report(
            results,
            "State link CSV has exactly 51 unique states/DC with HTTPS URLs",
            valid_links,
            explanation,
        )

        with ThreadPoolExecutor(max_workers=12) as executor:
            url_results = list(executor.map(check_url, zip(names, urls)))
        for state, url, status, detail in url_results:
            report(results, f"State health URL: {state}", status, f"{url} - {detail}")
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        report(results, "State link CSV has exactly 51 unique states/DC with HTTPS URLs", False, str(error))
        report(results, "State health URL availability", False, "cannot check URLs without a valid CSV")

    try:
        links = call_to_action_module.load_state_links(STATE_LINKS_PATH)
        trends = ("rising", "steady", "falling")
        messages = {
            state: {
                trend: call_to_action_module.call_to_action(state, trend)
                for trend in trends
            }
            for state in links
        }
        has_expected_links = all(
            links[state] in message
            and call_to_action_module.VACCINE_FINDER_URL in message
            and "211" in message
            for state, state_messages in messages.items()
            for message in state_messages.values()
        )
        different = all(
            len(set(state_messages.values())) == len(trends)
            for state_messages in messages.values()
        )
        report(
            results,
            "Calls to action cover every state and differ by trend",
            has_expected_links and different,
            (
                f"{len(messages)} jurisdictions have three distinct messages "
                "including state links, VaccineFinder, and 211"
                if has_expected_links and different
                else f"distinct={different}, all required links present={has_expected_links}"
            ),
        )
    except (OSError, KeyError, ValueError) as error:
        report(
            results,
            "Calls to action cover every state and differ by trend",
            False,
            str(error),
        )

    passed_count = sum(status == "PASS" for _, status, _ in results)
    failed = [(name, explanation) for name, status, explanation in results if status == "FAIL"]
    check_by_hand = [
        (name, explanation)
        for name, status, explanation in results
        if status == "CHECK BY HAND"
    ]
    print("Project checks")
    for name, status, explanation in results:
        print(f"{status}: {name} - {explanation}")

    print(f"\nSummary: {passed_count}/{len(results)} checks passed.")
    if failed:
        print("Failed checks:")
        for name, explanation in failed:
            print(f"- {name}: {explanation}")
    if check_by_hand:
        print("Checks to review by hand:")
        for name, explanation in check_by_hand:
            print(f"- {name}: {explanation}")
    if failed:
        return 1
    if check_by_hand:
        print("No checks failed; some URL responses need manual review.")
    else:
        print("All checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
