import csv
from datetime import date, timedelta
from pathlib import Path

from baseline_forecast import HORIZONS, build_forecasts
from check_flu_data import (
    load_latest_snapshot,
    parse_admissions,
    parse_date,
)


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
SCORES_PATH = ROOT_DIR / "data" / "scores" / "baseline_scores.csv"
SEASON_START_YEARS = (2023, 2024, 2025)
REPORTING_GAP_START = date(2024, 5, 18)
REPORTING_GAP_END = date(2024, 10, 5)
SCORE_COLUMNS = (
    "season",
    "location",
    "location_name",
    "forecast_origin",
    "forecast_date",
    "horizon_week",
    "forecast_value",
    "lower_50",
    "upper_50",
    "lower_95",
    "upper_95",
    "actual_value",
    "reporting_gap",
    "inside_50",
    "inside_95",
    "wis",
)
def weighted_interval_score(actual, median, lower_50, upper_50, lower_95, upper_95):
    interval_scores = 0.0
    for alpha, lower, upper in (
        (0.50, lower_50, upper_50),
        (0.05, lower_95, upper_95),
    ):
        score = upper - lower
        if actual < lower:
            score += (2 / alpha) * (lower - actual)
        elif actual > upper:
            score += (2 / alpha) * (actual - upper)
        interval_scores += (alpha / 2) * score

    return (0.5 * abs(actual - median) + interval_scores) / 2.5


def season_saturdays(start_year):
    day = date(start_year, 10, 1)
    last_day = date(start_year + 1, 5, 31)
    while day <= last_day:
        if day.weekday() == 5:
            yield day
        day += timedelta(days=1)


def score_forecasts(rows):
    target_values = {}
    for row in rows:
        state = row.get("location_name", "").strip()
        if state:
            target_values[(state, parse_date(row["date"]))] = parse_admissions(
                row.get("value", "")
            )
    scores = []
    for start_year in SEASON_START_YEARS:
        season = f"{start_year}-{str(start_year + 1)[-2:]}"
        for origin in season_saturdays(start_year):
            rows_as_of_origin = [
                row for row in rows if parse_date(row["date"]) <= origin
            ]
            forecasts, _ = build_forecasts(rows_as_of_origin)
            for forecast in forecasts:
                if forecast["forecast_origin"] != origin.isoformat():
                    continue

                actual = target_values.get(
                    (forecast["location_name"], parse_date(forecast["forecast_date"]))
                )
                if actual is None or actual < 0:
                    continue

                lower_50 = forecast["lower_50"]
                upper_50 = forecast["upper_50"]
                lower_95 = forecast["lower_95"]
                upper_95 = forecast["upper_95"]
                scores.append(
                    {
                        "season": season,
                        **forecast,
                        "actual_value": actual,
                        "reporting_gap": (
                            forecast["location_name"]
                            in {"Massachusetts", "Minnesota", "West Virginia"}
                            and
                            REPORTING_GAP_START
                            <= parse_date(forecast["forecast_date"])
                            <= REPORTING_GAP_END
                        ),
                        "inside_50": lower_50 <= actual <= upper_50,
                        "inside_95": lower_95 <= actual <= upper_95,
                        "wis": weighted_interval_score(
                            actual,
                            forecast["forecast_value"],
                            lower_50,
                            upper_50,
                            lower_95,
                            upper_95,
                        ),
                    }
                )

    return scores


def save_scores(scores, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(
            destination, fieldnames=SCORE_COLUMNS, lineterminator="\n"
        )
        writer.writeheader()
        for score in scores:
            writer.writerow(
                {
                    **score,
                    **{
                        column: f"{score[column]:.6f}"
                        for column in (
                            "forecast_value",
                            "lower_50",
                            "upper_50",
                            "lower_95",
                            "upper_95",
                            "actual_value",
                            "wis",
                        )
                    },
                }
            )


def summary_rows(scores):
    rows = []
    for horizon in HORIZONS:
        horizon_scores = [
            score for score in scores if score["horizon_week"] == horizon
        ]
        if not horizon_scores:
            rows.append((f"+{horizon}", "N/A", "N/A", "N/A", "N/A", "N/A", "0"))
            continue
        count = len(horizon_scores)
        inside_50 = sum(score["inside_50"] for score in horizon_scores)
        inside_95 = sum(score["inside_95"] for score in horizon_scores)
        average_wis = sum(score["wis"] for score in horizon_scores) / count
        coverage_50 = inside_50 / count
        coverage_95 = inside_95 / count
        rows.append(
            (
                f"+{horizon}",
                f"{100 * coverage_50:.1f}%",
                coverage_verdict(coverage_50, 0.50),
                f"{100 * coverage_95:.1f}%",
                coverage_verdict(coverage_95, 0.95),
                f"{average_wis:.2f}",
                str(count),
            )
        )
    return rows


def coverage_verdict(observed, expected):
    tolerance = 0.10
    if observed < expected - tolerance:
        return "too narrow"
    if observed > expected + tolerance:
        return "too wide"
    return "about right"


def print_summary(title, scores):
    print(f"\n{title}")
    headers = (
        "Horizon",
        "Inside 50%",
        "50% verdict",
        "Inside 95%",
        "95% verdict",
        "Average WIS",
        "N",
    )
    rows = summary_rows(scores)
    widths = [
        max(len(header), *(len(row[index]) for row in rows))
        for index, header in enumerate(headers)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def main():
    try:
        snapshot_path, rows = load_latest_snapshot(SNAPSHOTS_DIR)
        scores = score_forecasts(rows)
        if not scores:
            raise ValueError("No forecasts had available actual values to score")
        save_scores(scores, SCORES_PATH)
    except (OSError, ValueError, KeyError) as error:
        print(f"Could not score baseline forecasts: {error}")
        return 1

    print(f"Loaded snapshot: {snapshot_path}")
    print(f"Scored forecasts: {len(scores)}")
    print_summary("Including reporting-gap weeks", scores)
    print_summary(
        "Excluding reporting-gap weeks",
        [score for score in scores if not score["reporting_gap"]],
    )
    print(
        "\nReporting-gap weeks are targets from "
        f"{REPORTING_GAP_START} through {REPORTING_GAP_END} for "
        "Massachusetts, Minnesota, and West Virginia."
    )
    print(f"Full results saved to: {SCORES_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
