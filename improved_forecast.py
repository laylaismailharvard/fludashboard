import csv
import math
from datetime import date, timedelta
from pathlib import Path

from baseline_forecast import (
    HORIZONS,
    save_forecasts,
)
from check_flu_data import (
    JURISDICTIONS,
    load_latest_snapshot,
    parse_admissions,
    parse_date,
)
from score_baseline import (
    REPORTING_GAP_END,
    REPORTING_GAP_START,
    SCORE_COLUMNS,
    SEASON_START_YEARS,
    season_saturdays,
    weighted_interval_score,
)


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
SCORES_PATH = ROOT_DIR / "data" / "scores" / "improved_scores.csv"
BASELINE_SCORES_PATH = ROOT_DIR / "data" / "scores" / "baseline_scores.csv"
FORECASTS_DIR = ROOT_DIR / "data" / "forecasts"


def quantile(values, probability):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = probability * (len(ordered) - 1)
    lower_index = math.floor(position)
    upper_index = math.ceil(position)
    fraction = position - lower_index
    return ordered[lower_index] * (1 - fraction) + ordered[upper_index] * fraction


def build_improved_points(rows):
    by_state = {}
    for row in rows:
        state = row.get("location_name", "").strip()
        if state not in JURISDICTIONS:
            continue
        by_state.setdefault(state, []).append(row)

    forecasts = []
    for state, state_rows in by_state.items():
        dated_values = sorted(
            (
                (parse_date(row["date"]), parse_admissions(row.get("value", "")), row)
                for row in state_rows
            ),
            key=lambda item: item[0],
        )
        observed = [
            (day, value, row)
            for day, value, row in dated_values
            if value is not None and value >= 0
        ]
        if len(observed) < 4:
            continue
        recent = observed[-4:]

        origin, _, latest_row = recent[-1]
        x_values = [
            (day - origin).days / 7 for day, _, _ in recent
        ]
        log_values = [math.log(value + 1) for _, value, _ in recent]
        mean_x = sum(x_values) / len(x_values)
        mean_y = sum(log_values) / len(log_values)
        slope = sum(
            (x_value - mean_x) * (value - mean_y)
            for x_value, value in zip(x_values, log_values)
        ) / sum((x_value - mean_x) ** 2 for x_value in x_values)

        for horizon in HORIZONS:
            damped_steps = sum(0.8**step for step in range(1, horizon + 1))
            log_point = max(0.0, log_values[-1] + slope * damped_steps)
            point = max(0.0, math.exp(log_point) - 1)
            forecasts.append(
                {
                    "location": latest_row["location"],
                    "location_name": state,
                    "forecast_origin": origin.isoformat(),
                    "forecast_date": (origin + timedelta(weeks=horizon)).isoformat(),
                    "horizon_week": horizon,
                    "forecast_value": point,
                    "log_forecast_value": log_point,
                }
            )
    return forecasts


def all_calibration_points(rows):
    if not rows:
        return []
    available_dates = [parse_date(row["date"]) for row in rows]
    first_year = min(available_dates).year - 1
    last_year = max(available_dates).year
    points = []
    for start_year in range(first_year, last_year + 1):
        for origin in season_saturdays(start_year):
            rows_as_of_origin = [
                row for row in rows if parse_date(row["date"]) <= origin
            ]
            points.extend(build_improved_points(rows_as_of_origin))
    return points


def reporting_gap(target_date):
    return REPORTING_GAP_START <= target_date <= REPORTING_GAP_END


def calibration_errors_as_of(origin, historical_points, target_values):
    errors = {horizon: [] for horizon in HORIZONS}
    for forecast in historical_points:
        forecast_origin = parse_date(forecast["forecast_origin"])
        target_date = parse_date(forecast["forecast_date"])
        if forecast_origin >= origin or target_date > origin:
            continue
        actual = target_values.get((forecast["location_name"], target_date))
        if actual is None or actual < 0:
            continue
        errors[forecast["horizon_week"]].append(
            math.log(actual + 1) - forecast["log_forecast_value"]
        )
    return errors


def add_prediction_ranges(points, errors):
    forecasts = []
    for point in points:
        horizon = point["horizon_week"]
        residuals = errors[horizon]
        lower_50_error = quantile(residuals, 0.25)
        upper_50_error = quantile(residuals, 0.75)
        lower_95_error = quantile(residuals, 0.025)
        upper_95_error = quantile(residuals, 0.975)
        log_point = point["log_forecast_value"]
        forecasts.append(
            {
                **point,
                "lower_50": max(0.0, math.exp(max(0.0, log_point + lower_50_error)) - 1),
                "upper_50": max(0.0, math.exp(max(0.0, log_point + upper_50_error)) - 1),
                "lower_95": max(0.0, math.exp(max(0.0, log_point + lower_95_error)) - 1),
                "upper_95": max(0.0, math.exp(max(0.0, log_point + upper_95_error)) - 1),
            }
        )
        forecasts[-1].pop("log_forecast_value")
    return forecasts


def save_improved_scores(scores, path):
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


def score_improved(rows, baseline_scores):
    target_values = {}
    for row in rows:
        state = row.get("location_name", "").strip()
        if state in JURISDICTIONS:
            target_values[(state, parse_date(row["date"]))] = parse_admissions(
                row.get("value", "")
            )

    calibration_points = all_calibration_points(rows)
    scores = []
    for start_year in SEASON_START_YEARS:
        season = f"{start_year}-{str(start_year + 1)[-2:]}"
        for origin in season_saturdays(start_year):
            rows_as_of_origin = [
                row for row in rows if parse_date(row["date"]) <= origin
            ]
            points = [
                point
                for point in build_improved_points(rows_as_of_origin)
                if point["forecast_origin"] == origin.isoformat()
            ]
            errors = calibration_errors_as_of(origin, calibration_points, target_values)
            for forecast in add_prediction_ranges(points, errors):
                actual = target_values.get(
                    (
                        forecast["location_name"],
                        parse_date(forecast["forecast_date"]),
                    )
                )
                if actual is None or actual < 0:
                    continue
                forecast["reporting_gap"] = reporting_gap(
                    parse_date(forecast["forecast_date"])
                )
                scores.append(
                    {
                        "season": season,
                        **forecast,
                        "actual_value": actual,
                        "inside_50": (
                            forecast["lower_50"] <= actual <= forecast["upper_50"]
                        ),
                        "inside_95": (
                            forecast["lower_95"] <= actual <= forecast["upper_95"]
                        ),
                        "wis": weighted_interval_score(
                            actual,
                            forecast["forecast_value"],
                            forecast["lower_50"],
                            forecast["upper_50"],
                            forecast["lower_95"],
                            forecast["upper_95"],
                        ),
                    }
                )

    baseline_by_key = {
        (
            row["forecast_origin"],
            row["forecast_date"],
            row["location_name"],
            int(row["horizon_week"]),
        ): row
        for row in baseline_scores
    }
    return scores, baseline_by_key


def read_baseline_scores(path):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {
            "forecast_origin",
            "forecast_date",
            "location_name",
            "horizon_week",
            "wis",
            "inside_50",
            "inside_95",
        }
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path.name} is missing required baseline score columns")
        return list(reader)


def comparison_metrics(scores):
    result = {}
    for horizon in HORIZONS:
        subset = [row for row in scores if row["horizon_week"] == horizon]
        if not subset:
            result[horizon] = None
            continue
        result[horizon] = {
            "wis": sum(row["wis"] for row in subset) / len(subset),
            "coverage_50": sum(row["inside_50"] for row in subset) / len(subset),
            "coverage_95": sum(row["inside_95"] for row in subset) / len(subset),
            "count": len(subset),
        }
    return result


def print_comparison(improved_scores, baseline_by_key):
    baseline = []
    improved = []
    for score in improved_scores:
        key = (
            score["forecast_origin"],
            score["forecast_date"],
            score["location_name"],
            score["horizon_week"],
        )
        baseline_row = baseline_by_key.get(key)
        if baseline_row is None:
            continue
        baseline.append(
            {
                "horizon_week": score["horizon_week"],
                "wis": float(baseline_row["wis"]),
                "inside_50": baseline_row["inside_50"].lower() == "true",
                "inside_95": baseline_row["inside_95"].lower() == "true",
            }
        )
        improved.append(score)

    baseline_metrics = comparison_metrics(baseline)
    improved_metrics = comparison_metrics(improved)
    print("\nBaseline vs improved (matched backtest forecasts)")
    headers = (
        "Horizon",
        "Baseline WIS",
        "Improved WIS",
        "Baseline 50%",
        "Improved 50%",
        "Baseline 95%",
        "Improved 95%",
        "Winner",
    )
    rows = []
    for horizon in HORIZONS:
        baseline_row = baseline_metrics[horizon]
        improved_row = improved_metrics[horizon]
        if baseline_row is None or improved_row is None:
            rows.append((f"+{horizon}", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A"))
            continue
        if improved_row["wis"] < baseline_row["wis"]:
            winner = "Improved"
        elif baseline_row["wis"] < improved_row["wis"]:
            winner = "Baseline"
        else:
            winner = "Tie"
        rows.append(
            (
                f"+{horizon}",
                f"{baseline_row['wis']:.2f}",
                f"{improved_row['wis']:.2f}",
                f"{100 * baseline_row['coverage_50']:.1f}%",
                f"{100 * improved_row['coverage_50']:.1f}%",
                f"{100 * baseline_row['coverage_95']:.1f}%",
                f"{100 * improved_row['coverage_95']:.1f}%",
                winner,
            )
        )
        print(
            f"At +{horizon} week, {winner.lower()} has the lower average WIS."
            if winner != "Tie"
            else f"At +{horizon} week, the models tie on average WIS."
        )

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
        baseline_scores = read_baseline_scores(BASELINE_SCORES_PATH)
        improved_scores, baseline_by_key = score_improved(rows, baseline_scores)
        if not improved_scores:
            raise ValueError("No improved-model forecasts had available actual values")
        save_improved_scores(improved_scores, SCORES_PATH)

        current_points = build_improved_points(rows)
        latest_origin = max(
            (parse_date(point["forecast_origin"]) for point in current_points),
            default=None,
        )
        if latest_origin is None:
            raise ValueError("No state has four recent consecutive admission weeks")
        target_values = {}
        for row in rows:
            state = row.get("location_name", "").strip()
            if state in JURISDICTIONS:
                target_values[(state, parse_date(row["date"]))] = parse_admissions(
                    row.get("value", "")
                )
        historical_points = all_calibration_points(rows)
        current_forecasts = []
        current_origins = {
            parse_date(point["forecast_origin"]) for point in current_points
        }
        for origin in sorted(current_origins):
            points_for_origin = [
                point
                for point in current_points
                if point["forecast_origin"] == origin.isoformat()
            ]
            errors = calibration_errors_as_of(
                origin, historical_points, target_values
            )
            current_forecasts.extend(add_prediction_ranges(points_for_origin, errors))
        forecast_path = FORECASTS_DIR / f"improved_{date.today().isoformat()}.csv"
        save_forecasts(current_forecasts, forecast_path)
    except (OSError, ValueError, KeyError) as error:
        print(f"Could not create improved forecasts: {error}")
        return 1

    print(f"Loaded snapshot: {snapshot_path}")
    print(f"Scored improved forecasts: {len(improved_scores)}")
    print(f"Improved scores saved to: {SCORES_PATH}")
    print(f"Current improved forecasts saved to: {forecast_path}")
    print_comparison(improved_scores, baseline_by_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
