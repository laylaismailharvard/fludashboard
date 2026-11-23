import csv
import math
from datetime import date
from pathlib import Path

from baseline_forecast import (
    FORECASTS_DIR,
    HORIZONS,
    build_forecasts,
    save_forecasts,
)
from check_flu_data import (
    JURISDICTIONS,
    is_reporting_gap,
    load_latest_snapshot,
    parse_admissions,
    parse_date,
)
from score_baseline import (
    SCORE_COLUMNS,
    SEASON_START_YEARS,
    season_saturdays,
    score_forecasts,
    weighted_interval_score,
)


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
SCORES_DIR = ROOT_DIR / "data" / "scores"
SCORES_PATH = SCORES_DIR / "calibrated_scores.csv"
IMPROVED_SCORES_PATH = SCORES_DIR / "improved_scores.csv"


def quantile(values, probability):
    ordered = sorted(values)
    if not ordered:
        return None
    position = probability * (len(ordered) - 1)
    lower_index = math.floor(position)
    upper_index = math.ceil(position)
    fraction = position - lower_index
    return ordered[lower_index] * (1 - fraction) + ordered[upper_index] * fraction


def historical_log_errors_as_of(origin, baseline_scores):
    errors = {horizon: [] for horizon in HORIZONS}
    for row in baseline_scores:
        forecast_origin = parse_date(row["forecast_origin"])
        target_date = parse_date(row["forecast_date"])
        if forecast_origin >= origin or target_date > origin:
            continue
        actual = parse_admissions(row.get("actual_value", ""))
        point = parse_admissions(row.get("forecast_value", ""))
        horizon = int(row["horizon_week"])
        if actual is None or point is None or actual < 0 or point < 0:
            continue
        errors[horizon].append(math.log(actual + 1) - math.log(point + 1))
    return errors


def build_baseline_error_history(rows):
    dated_rows = [(parse_date(row["date"]), row) for row in rows]
    target_values = {}
    for row_date, row in dated_rows:
        state = row.get("location_name", "").strip()
        if state in JURISDICTIONS:
            target_values[(state, row_date)] = parse_admissions(
                row.get("value", "")
            )

    first_year = min(row_date.year for row_date, _ in dated_rows)
    last_year = max(row_date.year for row_date, _ in dated_rows)
    history = []
    for start_year in range(first_year, last_year + 1):
        for origin in season_saturdays(start_year):
            rows_as_of_origin = [
                row for row_date, row in dated_rows if row_date <= origin
            ]
            forecasts, _ = build_forecasts(rows_as_of_origin)
            for forecast in forecasts:
                if forecast["forecast_origin"] != origin.isoformat():
                    continue
                actual = target_values.get(
                    (
                        forecast["location_name"],
                        parse_date(forecast["forecast_date"]),
                    )
                )
                if actual is None or actual < 0:
                    continue
                history.append({**forecast, "actual_value": actual})
    return history


def add_calibrated_ranges(forecasts, baseline_scores):
    calibrated = []
    errors_by_origin = {}
    for forecast in forecasts:
        origin = parse_date(forecast["forecast_origin"])
        if origin not in errors_by_origin:
            errors_by_origin[origin] = historical_log_errors_as_of(
                origin, baseline_scores
            )
        errors = errors_by_origin[origin][forecast["horizon_week"]]
        if not errors:
            calibrated.append(dict(forecast))
            continue

        log_point = math.log(forecast["forecast_value"] + 1)
        lower_50_error = quantile(errors, 0.25)
        upper_50_error = quantile(errors, 0.75)
        lower_95_error = quantile(errors, 0.025)
        upper_95_error = quantile(errors, 0.975)
        calibrated.append(
            {
                **forecast,
                "lower_50": max(
                    0.0, math.exp(log_point + lower_50_error) - 1
                ),
                "upper_50": max(
                    0.0, math.exp(log_point + upper_50_error) - 1
                ),
                "lower_95": max(
                    0.0, math.exp(log_point + lower_95_error) - 1
                ),
                "upper_95": max(
                    0.0, math.exp(log_point + upper_95_error) - 1
                ),
            }
        )
    return calibrated


def score_calibrated(rows, baseline_scores):
    target_values = {}
    for row in rows:
        state = row.get("location_name", "").strip()
        if state in JURISDICTIONS:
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
            baseline_points, _ = build_forecasts(rows_as_of_origin)
            points = [
                point
                for point in baseline_points
                if point["forecast_origin"] == origin.isoformat()
            ]
            for forecast in add_calibrated_ranges(points, baseline_scores):
                actual = target_values.get(
                    (
                        forecast["location_name"],
                        parse_date(forecast["forecast_date"]),
                    )
                )
                if actual is None or actual < 0:
                    continue
                forecast["reporting_gap"] = is_reporting_gap(
                    forecast["location_name"],
                    forecast["forecast_date"],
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


def read_scores(path, script):
    if not path.exists():
        raise FileNotFoundError(f"Missing {path.name}. Run `python {script}`.")
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not set(SCORE_COLUMNS).issubset(reader.fieldnames):
            raise ValueError(f"{path.name} is missing required score columns")
        return list(reader)


def matched_scores(model_rows):
    score_maps = {
        model: {
            (
                row["forecast_origin"],
                row["forecast_date"],
                row["location_name"],
                int(row["horizon_week"]),
            ): row
            for row in rows
        }
        for model, rows in model_rows.items()
    }
    keys = set.intersection(*(set(rows) for rows in score_maps.values()))
    matched = {model: [] for model in score_maps}
    for key in keys:
        rows = {model: scores[key] for model, scores in score_maps.items()}
        if any(
            row.get("reporting_gap") is True
            or str(row.get("reporting_gap", "")).lower() == "true"
            for row in rows.values()
        ):
            continue
        for model, row in rows.items():
            matched[model].append(
                {
                    **row,
                    "horizon_week": int(row["horizon_week"]),
                    "wis": float(row["wis"]),
                    "inside_50": (
                        row["inside_50"] is True
                        or str(row["inside_50"]).lower() == "true"
                    ),
                    "inside_95": (
                        row["inside_95"] is True
                        or str(row["inside_95"]).lower() == "true"
                    ),
                }
            )
    return matched


def metrics(scores):
    if not scores:
        return None
    return {
        "wis": sum(row["wis"] for row in scores) / len(scores),
        "coverage_50": sum(row["inside_50"] for row in scores) / len(scores),
        "coverage_95": sum(row["inside_95"] for row in scores) / len(scores),
    }


def format_metrics(summary):
    if summary is None:
        return ("N/A", "N/A", "N/A")
    return (
        f"{summary['wis']:.2f}",
        f"{100 * summary['coverage_50']:.1f}%",
        f"{100 * summary['coverage_95']:.1f}%",
    )


def print_comparison(model_rows):
    matched = matched_scores(model_rows)
    models = ("baseline", "improved", "calibrated")
    headers = (
        "Horizon",
        "Baseline WIS",
        "Improved WIS",
        "Calibrated WIS",
        "Baseline 50%",
        "Improved 50%",
        "Calibrated 50%",
        "Baseline 95%",
        "Improved 95%",
        "Calibrated 95%",
    )
    rows = []
    for horizon in (*HORIZONS, None):
        label = f"+{horizon}" if horizon is not None else "Overall"
        summaries = {}
        for model in models:
            subset = [
                row
                for row in matched[model]
                if horizon is None or row["horizon_week"] == horizon
            ]
            summaries[model] = format_metrics(metrics(subset))
        rows.append(
            (
                label,
                summaries["baseline"][0],
                summaries["improved"][0],
                summaries["calibrated"][0],
                summaries["baseline"][1],
                summaries["improved"][1],
                summaries["calibrated"][1],
                summaries["baseline"][2],
                summaries["improved"][2],
                summaries["calibrated"][2],
            )
        )
    widths = [
        max(len(header), *(len(row[index]) for row in rows))
        for index, header in enumerate(headers)
    ]
    print("\nMatched model comparison (excluding reporting-gap weeks)")
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def main():
    try:
        snapshot_path, rows = load_latest_snapshot(SNAPSHOTS_DIR)
        baseline_backtest = score_forecasts(rows)
        if not baseline_backtest:
            raise ValueError("No baseline backtest forecasts are available")
        calibration_history = build_baseline_error_history(rows)

        calibrated_scores = score_calibrated(rows, calibration_history)
        if not calibrated_scores:
            raise ValueError("No calibrated forecasts had available actual values")
        save_scores(calibrated_scores, SCORES_PATH)

        baseline_points, _ = build_forecasts(rows)
        current_forecasts = add_calibrated_ranges(
            baseline_points, calibration_history
        )
        forecast_path = FORECASTS_DIR / f"calibrated_{date.today().isoformat()}.csv"
        save_forecasts(current_forecasts, forecast_path)

        model_rows = {
            "baseline": baseline_backtest,
            "improved": read_scores(IMPROVED_SCORES_PATH, "improved_forecast.py"),
            "calibrated": calibrated_scores,
        }
    except (OSError, ValueError, KeyError) as error:
        print(f"Could not create calibrated forecasts: {error}")
        return 1

    print(f"Loaded snapshot: {snapshot_path}")
    print(f"Scored calibrated forecasts: {len(calibrated_scores)}")
    print(f"Calibrated scores saved to: {SCORES_PATH}")
    print(f"Current calibrated forecasts saved to: {forecast_path}")
    print_comparison(model_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
