import csv
import math
import statistics
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt

from check_flu_data import (
    JURISDICTIONS,
    load_latest_snapshot,
    parse_admissions,
    parse_date,
)


ROOT_DIR = Path(__file__).resolve().parent
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
FORECASTS_DIR = ROOT_DIR / "data" / "forecasts"
HORIZONS = (1, 2, 3, 4)
FORECAST_COLUMNS = (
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
)
Z_50 = 0.67448975
Z_95 = 1.95996398


def build_forecasts(rows):
    jurisdictions = {}
    for row in rows:
        name = row.get("location_name", "").strip()
        if name in JURISDICTIONS:
            jurisdictions.setdefault(name, []).append(row)

    forecasts = []
    histories = {}
    for state, state_rows in jurisdictions.items():
        state_rows.sort(key=lambda row: parse_date(row["date"]))
        dated_values = [
            (parse_date(row["date"]), parse_admissions(row.get("value", "")), row)
            for row in state_rows
        ]
        observed = [
            (day, value, row)
            for day, value, row in dated_values
            if value is not None and value >= 0
        ]
        if not observed:
            continue

        origin, latest_value, latest_row = observed[-1]
        weekly_log_changes = [
            math.log(current_value + 1) - math.log(previous_value + 1)
            for (previous_date, previous_value, _), (current_date, current_value, _) in zip(
                dated_values, dated_values[1:]
            )
            if current_date - previous_date == timedelta(days=7)
            and previous_value is not None
            and current_value is not None
            and previous_value >= 20
            and current_value >= 20
        ]
        log_change_scale = (
            math.sqrt(
                statistics.fmean(change**2 for change in weekly_log_changes)
            )
            if weekly_log_changes
            else 0.0
        )

        histories[state] = dated_values
        point = max(0.0, latest_value)
        location = latest_row["location"]
        for horizon in HORIZONS:
            uncertainty = log_change_scale * math.sqrt(horizon)
            log_point = math.log(point + 1)
            forecasts.append(
                {
                    "location": location,
                    "location_name": state,
                    "forecast_origin": origin.isoformat(),
                    "forecast_date": (origin + timedelta(weeks=horizon)).isoformat(),
                    "horizon_week": horizon,
                    "forecast_value": point,
                    "lower_50": max(
                        0.0, math.exp(log_point - Z_50 * uncertainty) - 1
                    ),
                    "upper_50": math.exp(log_point + Z_50 * uncertainty) - 1,
                    "lower_95": max(
                        0.0, math.exp(log_point - Z_95 * uncertainty) - 1
                    ),
                    "upper_95": math.exp(log_point + Z_95 * uncertainty) - 1,
                }
            )
    return forecasts, histories


def save_forecasts(forecasts, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(
            destination, fieldnames=FORECAST_COLUMNS, lineterminator="\n"
        )
        writer.writeheader()
        for forecast in forecasts:
            writer.writerow(
                {
                    **forecast,
                    **{
                        column: f"{forecast[column]:.2f}"
                        for column in (
                            "forecast_value",
                            "lower_50",
                            "upper_50",
                            "lower_95",
                            "upper_95",
                        )
                    },
                }
            )


def print_forecast_summary(forecasts):
    rows = sorted(
        (row for row in forecasts if row["horizon_week"] == min(HORIZONS)),
        key=lambda row: row["location_name"],
    )
    if not rows:
        print("No state or DC forecasts are available.")
        return

    print("\nNext-week baseline forecast by jurisdiction")
    headers = ("State or DC", "Date", "Forecast", "50% range", "95% range")
    formatted = [
        (
            row["location_name"],
            row["forecast_date"],
            f"{row['forecast_value']:.0f}",
            f"{row['lower_50']:.1f} to {row['upper_50']:.1f}",
            f"{row['lower_95']:.1f} to {row['upper_95']:.1f}",
        )
        for row in rows
    ]
    widths = [
        max(len(header), *(len(row[index]) for row in formatted))
        for index, header in enumerate(headers)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in formatted:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def save_all_jurisdictions_chart(histories, path):
    fig, axis = plt.subplots(figsize=(10, 6))
    for state, history in sorted(histories.items()):
        observed = [
            (day, value)
            for day, value, _ in history
            if value is not None and value >= 0
        ]
        if not observed:
            continue
        first_date = observed[-1][0] - timedelta(weeks=11)
        recent = [(day, value) for day, value in observed if day >= first_date]
        axis.plot(
            [day for day, _ in recent],
            [value for _, value in recent],
            linewidth=0.8,
            alpha=0.6,
            label=state,
        )
    axis.set_title("Weekly Flu Hospital Admissions by State and DC")
    axis.set_xlabel("Week ending")
    axis.set_ylabel("Admissions")
    axis.set_ylim(bottom=0)
    axis.grid(True, alpha=0.3)
    axis.legend(fontsize="x-small", ncol=3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    try:
        snapshot_path, rows = load_latest_snapshot(SNAPSHOTS_DIR)
        forecasts, histories = build_forecasts(rows)
        if not forecasts:
            raise ValueError("No states have an observed admission value")

        today = date.today().isoformat()
        forecast_path = FORECASTS_DIR / f"baseline_{today}.csv"
        chart_path = FORECASTS_DIR / f"baseline_{today}.png"
        save_forecasts(forecasts, forecast_path)
        print(f"Loaded snapshot: {snapshot_path}")
        print(f"Forecast rows: {len(forecasts)}")
        print_forecast_summary(forecasts)
        save_all_jurisdictions_chart(histories, chart_path)
        print(f"Forecasts saved to: {forecast_path}")
        print(f"All-jurisdiction chart saved to: {chart_path}")
    except (OSError, ValueError, KeyError) as error:
        print(f"Could not create baseline forecast: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
