import csv
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from check_flu_data import load_latest_snapshot, parse_admissions, parse_date


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
FORECASTS_DIR = DATA_DIR / "forecasts"
SCORES_DIR = DATA_DIR / "scores"
CHARTS_DIR = DATA_DIR / "charts"

BACKGROUND = "#F6F4EF"
MAIN_LINE = "#A63D2A"
OBSERVED = "#1B2430"
AXIS_TEXT = "#5B6470"
GRID = "#D3CDC1"


def read_csv(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            raise ValueError(f"{path} has no CSV header")
        return list(reader)


def choose_forecast_model():
    models = ("baseline", "improved", "calibrated")
    score_rows = {
        model: read_csv(SCORES_DIR / f"{model}_scores.csv")
        for model in models
    }
    score_maps = {
        model: {
            (
                row.get("forecast_origin"),
                row.get("forecast_date"),
                row.get("location_name"),
                row.get("horizon_week"),
            ): row
            for row in rows
        }
        for model, rows in score_rows.items()
    }
    keys = set.intersection(*(set(rows) for rows in score_maps.values()))
    matched = []
    for key in keys:
        rows = {model: model_scores[key] for model, model_scores in score_maps.items()}
        if any(row.get("reporting_gap", "").lower() == "true" for row in rows.values()):
            continue
        matched.append(rows)
    if not matched:
        raise ValueError("No matched, non-reporting-gap model scores are available")

    averages = {
        model: sum(float(rows[model]["wis"]) for rows in matched) / len(matched)
        for model in models
    }
    return min(averages, key=averages.get)


def configure_axis(axis):
    axis.set_facecolor(BACKGROUND)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.spines["left"].set_color(AXIS_TEXT)
    axis.spines["bottom"].set_color(AXIS_TEXT)
    axis.tick_params(colors=AXIS_TEXT, labelsize=20)
    axis.yaxis.label.set_fontsize(20)
    axis.yaxis.label.set_color(AXIS_TEXT)
    axis.xaxis.label.set_fontsize(20)
    axis.xaxis.label.set_color(AXIS_TEXT)
    axis.grid(axis="y", color=GRID, linewidth=1, linestyle="-", alpha=1)
    axis.grid(axis="x", visible=False)
    axis.set_axisbelow(True)


def configure_date_axis(axis):
    axis.xaxis.set_major_locator(mdates.MonthLocator())
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    axis.tick_params(axis="x", colors=AXIS_TEXT, labelsize=20)


def build_slide_cover():
    _, snapshot_rows = load_latest_snapshot(SNAPSHOTS_DIR)
    observations = []
    for row in snapshot_rows:
        if row.get("location_name", "").strip() != "Massachusetts":
            continue
        value = parse_admissions(row.get("value", ""))
        if value is not None and value >= 0:
            observations.append((parse_date(row["date"]), value))

    observations = sorted(set(observations))
    start = date(2026, 8, 1)
    observations = [(day, value) for day, value in observations if day >= start]
    if not observations:
        raise ValueError("No Massachusetts admissions are available since August 1, 2026")

    fig, axis = plt.subplots(figsize=(16, 10), dpi=100)
    fig.patch.set_facecolor(BACKGROUND)
    axis.set_facecolor(BACKGROUND)

    dates = [day for day, _ in observations]
    values = [value for _, value in observations]
    axis.plot(dates, values, color=MAIN_LINE, linewidth=4)

    latest_date, latest_value = observations[-1]
    axis.plot(
        [latest_date],
        [latest_value],
        marker="o",
        markersize=11,
        color=MAIN_LINE,
        markeredgecolor=MAIN_LINE,
        linestyle="none",
        zorder=5,
    )
    axis.annotate(
        f"{latest_value:.0f}",
        xy=(latest_date, latest_value),
        xytext=(-12, 12),
        textcoords="offset points",
        ha="right",
        va="bottom",
        fontsize=20,
        color=AXIS_TEXT,
    )

    axis.set_ylabel("Weekly flu admissions")
    axis.set_ylim(bottom=0)
    configure_axis(axis)
    configure_date_axis(axis)
    fig.tight_layout()

    output = CHARTS_DIR / "slide_cover.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=100, facecolor=BACKGROUND)
    plt.close(fig)
    return output


def build_slide_forecast():
    model = choose_forecast_model()
    forecast_matches = sorted(FORECASTS_DIR.glob(f"{model}_*.csv"))
    if not forecast_matches:
        raise FileNotFoundError(f"No {model} forecast files are available")
    forecast_rows = read_csv(forecast_matches[-1])
    mass_forecasts = sorted(
        (
            row for row in forecast_rows
            if row.get("location_name", "").strip() == "Massachusetts"
        ),
        key=lambda row: int(row["horizon_week"]),
    )[:4]
    if len(mass_forecasts) != 4:
        raise ValueError("The Massachusetts forecast does not contain 4 horizon weeks")

    _, snapshot_rows = load_latest_snapshot(SNAPSHOTS_DIR)
    observed = []
    for row in snapshot_rows:
        if row.get("location_name", "").strip() != "Massachusetts":
            continue
        value = parse_admissions(row.get("value", ""))
        if value is not None and value >= 0:
            observed.append((parse_date(row["date"]), value))
    observed = sorted(set(observed))[-6:]
    if not observed:
        raise ValueError("No Massachusetts admissions are available for the forecast chart")

    latest_observed_date, latest_observed_value = observed[-1]
    forecast_dates = [parse_date(row["forecast_date"]) for row in mass_forecasts]
    plot_dates = [latest_observed_date] + forecast_dates
    forecast_values = [latest_observed_value] + [
        max(0.0, float(row["forecast_value"])) for row in mass_forecasts
    ]
    lower_50 = [latest_observed_value] + [
        max(0.0, float(row["lower_50"])) for row in mass_forecasts
    ]
    upper_50 = [latest_observed_value] + [
        max(0.0, float(row["upper_50"])) for row in mass_forecasts
    ]
    lower_95 = [latest_observed_value] + [
        max(0.0, float(row["lower_95"])) for row in mass_forecasts
    ]
    upper_95 = [latest_observed_value] + [
        max(0.0, float(row["upper_95"])) for row in mass_forecasts
    ]

    fig, axis = plt.subplots(figsize=(16, 10), dpi=100)
    fig.patch.set_facecolor(BACKGROUND)
    axis.set_facecolor(BACKGROUND)

    axis.plot(
        [day for day, _ in observed],
        [value for _, value in observed],
        color=OBSERVED,
        linewidth=4,
        linestyle="-",
        label="_nolegend_",
    )
    axis.plot(
        plot_dates,
        forecast_values,
        color=MAIN_LINE,
        linewidth=4,
        linestyle="--",
        label="_nolegend_",
    )

    axis.fill_between(
        plot_dates,
        lower_95,
        upper_95,
        color=MAIN_LINE,
        alpha=0.10,
        label="_nolegend_",
    )
    axis.fill_between(
        plot_dates,
        lower_50,
        upper_50,
        color=MAIN_LINE,
        alpha=0.25,
        label="_nolegend_",
    )

    axis.axvline(
        latest_observed_date,
        color=AXIS_TEXT,
        linestyle="--",
        linewidth=1.5,
        zorder=2,
    )
    axis.annotate(
        "Today",
        xy=(latest_observed_date, 1),
        xycoords=("data", "axes fraction"),
        xytext=(8, -8),
        textcoords="offset points",
        ha="left",
        va="top",
        fontsize=20,
        color=AXIS_TEXT,
    )

    axis.set_ylim(bottom=0)
    axis.set_ylabel("Weekly flu admissions")
    configure_axis(axis)
    configure_date_axis(axis)

    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    legend_handles = [
        Line2D([0], [0], color=OBSERVED, linewidth=4, linestyle="-"),
        Line2D([0], [0], color=MAIN_LINE, linewidth=4, linestyle="--"),
        Patch(facecolor=MAIN_LINE, alpha=0.25),
        Patch(facecolor=MAIN_LINE, alpha=0.10),
    ]
    legend = axis.legend(
        legend_handles,
        ["Observed", "Forecast", "50% range", "95% range"],
        loc="upper left",
        frameon=False,
        fontsize=20,
    )
    for text in legend.get_texts():
        text.set_color(AXIS_TEXT)

    fig.tight_layout()
    output = CHARTS_DIR / "slide_forecast.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=100, facecolor=BACKGROUND)
    plt.close(fig)
    return output


def main():
    cover_path = build_slide_cover()
    forecast_path = build_slide_forecast()
    print(cover_path)
    print(forecast_path)


if __name__ == "__main__":
    main()
