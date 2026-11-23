import csv
import difflib
import math
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt

from call_to_action import call_to_action
from check_flu_data import load_latest_snapshot, parse_admissions, parse_date
from get_flu_data import STATE_NAMES
from zip_to_state import zip_to_state


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
FORECASTS_DIR = DATA_DIR / "forecasts"
SCORES_DIR = DATA_DIR / "scores"
CHARTS_DIR = DATA_DIR / "charts"
BREAKDOWN_PATTERN = "flu_hospital_breakdown_*.csv"
ER_VISITS_PATTERN = "flu_er_visits_*.csv"
REPORTING_GAP_NOTE = (
    "Massachusetts, Minnesota, and West Virginia are missing data from "
    "May to October 2024 because hospital reporting was not required. "
    "Forecasts scored on that period may be less accurate."
)
MODEL_INFO = {
    "baseline": {
        "forecast_glob": "baseline_*.csv",
        "scores": SCORES_DIR / "baseline_scores.csv",
        "forecast_script": "baseline_forecast.py",
        "score_script": "score_baseline.py",
    },
    "improved": {
        "forecast_glob": "improved_*.csv",
        "scores": SCORES_DIR / "improved_scores.csv",
        "forecast_script": "improved_forecast.py",
        "score_script": "improved_forecast.py",
    },
    "calibrated": {
        "forecast_glob": "calibrated_*.csv",
        "scores": SCORES_DIR / "calibrated_scores.csv",
        "forecast_script": "calibrated_forecast.py",
        "score_script": "calibrated_forecast.py",
    },
}

NAME_TO_CODE = {name.casefold(): code for code, name in STATE_NAMES.items()}
NAME_TO_CODE["district of columbia"] = "DC"
CODE_TO_NAME = {code: name for code, name in STATE_NAMES.items()}
CODE_TO_NAME["DC"] = "District of Columbia"
STATE_ALIASES = {
    **NAME_TO_CODE,
    **{code.casefold(): code for code in CODE_TO_NAME},
}


def read_csv(path, command):
    if not path.exists():
        raise FileNotFoundError(f"Missing {path.relative_to(ROOT_DIR)}. Run `python {command}`.")
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            raise ValueError(f"{path.relative_to(ROOT_DIR)} has no CSV header.")
        return list(reader)


def choose_state(prompt="Choose a state name or two-letter abbreviation"):
    while True:
        answer = input(
            f"{prompt} (state, abbreviation, or 5-digit ZIP; Enter for Massachusetts): "
        ).strip()
        if not answer:
            return "Massachusetts"
        if len(answer) == 5 and answer.isascii() and answer.isdigit():
            try:
                state = zip_to_state(answer)
            except ValueError as error:
                print(f"Sorry, I could not match that ZIP code to a state: {error}")
                continue
            print(f"ZIP code {answer} is in {state}.")
            return state
        code = STATE_ALIASES.get(answer.casefold())
        if code:
            return CODE_TO_NAME[code]
        candidates = difflib.get_close_matches(
            answer.casefold(), list(STATE_ALIASES), n=4, cutoff=0.45
        )
        suggestions = []
        for candidate in candidates:
            suggestion = CODE_TO_NAME[STATE_ALIASES[candidate]]
            if suggestion not in suggestions:
                suggestions.append(suggestion)
        suffix = (
            " Try: " + ", ".join(suggestions) + "."
            if suggestions
            else " Try a state name such as Massachusetts or an abbreviation such as MA."
        )
        print(f"Sorry, I don't recognize {answer!r}.{suffix}")


def print_menu():
    print(
        "\nMenu\n"
        "  1. This week's forecast\n"
        "  2. Is flu rising or falling?\n"
        "  3. Compare to other states\n"
        "  4. Inside the hospital\n"
        "  5. Hospital departments\n"
        "  6. How much can you trust this?\n"
        "  7. Get a flu shot\n"
        "  8. About the data\n"
        "  9. Choose a different state\n"
        " 10. Quit"
    )


def get_model_choice():
    score_rows = {}
    for model, info in MODEL_INFO.items():
        score_rows[model] = read_csv(info["scores"], info["score_script"])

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
    matched_keys = set.intersection(*(set(rows) for rows in score_maps.values()))
    matched = []
    for key in matched_keys:
        rows = {model: scores[key] for model, scores in score_maps.items()}
        if any(row.get("reporting_gap", "").lower() == "true" for row in rows.values()):
            continue
        matched.append(rows)
    if not matched:
        raise ValueError(
            "The model score files have no matched non-reporting-gap forecasts. "
            "Run `python score_baseline.py`, `python improved_forecast.py`, "
            "and `python calibrated_forecast.py`."
        )

    averages = {
        model: sum(float(rows[model]["wis"]) for rows in matched) / len(matched)
        for model in score_rows
    }
    model = min(averages, key=averages.get)
    competitors = ", ".join(
        f"{name.title()} {score:.2f}"
        for name, score in averages.items()
        if name != model
    )
    reason = (
        f"{model.title()} is shown because it had the lowest average WIS "
        f"({averages[model]:.2f}) across {len(matched):,} matched forecasts, "
        f"excluding reporting-gap weeks. The other models scored {competitors}."
    )
    return model, reason, score_rows


def newest_forecast_file(model):
    matches = sorted(FORECASTS_DIR.glob(MODEL_INFO[model]["forecast_glob"]))
    if not matches:
        raise FileNotFoundError(
            f"No {model} forecast file found. "
            f"Run `python {MODEL_INFO[model]['forecast_script']}`."
        )
    path = matches[-1]
    return path, read_csv(path, MODEL_INFO[model]["forecast_script"])


def load_admissions():
    try:
        return load_latest_snapshot(SNAPSHOTS_DIR)
    except FileNotFoundError as error:
        raise FileNotFoundError(
            f"No flu admissions snapshot is available. Run `python get_flu_data.py`. ({error})"
        ) from error


def state_rows(rows, state):
    return sorted(
        (row for row in rows if row.get("location_name", "").strip() == state),
        key=lambda row: parse_date(row["date"]),
    )


def last_completed_season(today=None):
    today = today or date.today()
    start_year = today.year - 1 if today.month >= 6 else today.year - 2
    return date(start_year, 10, 1), date(start_year + 1, 5, 31), start_year


def latest_forecast_origin(rows):
    origins = [
        parse_date(row["forecast_origin"])
        for row in rows
        if row.get("forecast_origin")
    ]
    return max(origins) if origins else None


def newest_saved_forecast_origin():
    origins = []
    for model, info in MODEL_INFO.items():
        for path in FORECASTS_DIR.glob(info["forecast_glob"]):
            origins.extend(
                parse_date(row["forecast_origin"])
                for row in read_csv(path, info["forecast_script"])
                if row.get("forecast_origin")
            )
    return max(origins) if origins else None


def format_number(value):
    numeric = parse_admissions(value)
    if numeric is None or numeric < 0:
        return "N/A"
    return f"{numeric:,.0f}" if numeric.is_integer() else f"{numeric:,.1f}"


def format_interval(lower, upper):
    low = parse_admissions(lower)
    high = parse_admissions(upper)
    if low is None or high is None:
        return "N/A"
    return f"{format_number(max(0, low))} to {format_number(max(0, high))}"


def forecast_season_rows(score_rows, model, state, season_start_year):
    expected_season = f"{season_start_year}-{str(season_start_year + 1)[-2:]}"
    candidates = [
        row
        for row in score_rows[model]
        if row.get("season") == expected_season
        and row.get("location_name") == state
    ]
    if not candidates:
        return []
    latest_origin = max(parse_date(row["forecast_origin"]) for row in candidates)
    return sorted(
        (
            row
            for row in candidates
            if parse_date(row["forecast_origin"]) == latest_origin
        ),
        key=lambda row: int(row["horizon_week"]),
    )


def print_forecast_table(headers, rows):
    widths = [
        max(len(header), *(len(str(row[index])) for row in rows))
        for index, header in enumerate(headers)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(str(value).ljust(widths[index]) for index, value in enumerate(row)))


def save_state_chart(state, history, forecasts, path):
    observed = []
    for row in history:
        value = parse_admissions(row.get("value", ""))
        if value is not None:
            observed.append((parse_date(row["date"]), value))

    forecast_rows = sorted(forecasts, key=lambda row: int(row["horizon_week"]))
    fig, axis = plt.subplots(figsize=(10, 5))
    if observed:
        axis.plot(
            [day for day, _ in observed],
            [value for _, value in observed],
            marker="o",
            label="Real admissions",
        )
    if forecast_rows:
        origin = parse_date(forecast_rows[0]["forecast_origin"])
        dates = [origin] + [
            parse_date(row["forecast_date"]) for row in forecast_rows
        ]
        points = [float(forecast_rows[0]["forecast_value"])] + [
            max(0, float(row["forecast_value"])) for row in forecast_rows
        ]
        lower_50 = [points[0]] + [max(0, float(row["lower_50"])) for row in forecast_rows]
        upper_50 = [points[0]] + [max(0, float(row["upper_50"])) for row in forecast_rows]
        lower_95 = [points[0]] + [max(0, float(row["lower_95"])) for row in forecast_rows]
        upper_95 = [points[0]] + [max(0, float(row["upper_95"])) for row in forecast_rows]
        axis.plot(dates, points, marker="o", linestyle="--", label="Forecast")
        axis.fill_between(dates, lower_95, upper_95, alpha=0.15, label="95% range")
        axis.fill_between(dates, lower_50, upper_50, alpha=0.3, label="50% range")
    axis.set_title(f"Weekly Flu Hospital Admissions - {state}")
    axis.set_xlabel("Week ending")
    axis.set_ylabel("Admissions")
    axis.set_ylim(bottom=0)
    axis.grid(True, alpha=0.3)
    axis.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def show_forecast(state):
    model, reason, score_rows = get_model_choice()
    forecast_path, forecast_rows = newest_forecast_file(model)
    snapshot_path, admissions = load_admissions()
    origin = latest_forecast_origin(forecast_rows)
    if origin is None:
        raise ValueError(f"{forecast_path.name} has no forecast origin.")
    stale = date.today() - origin > timedelta(weeks=3)
    history = state_rows(admissions, state)
    state_forecasts = [
        row for row in forecast_rows if row.get("location_name") == state
    ]

    if stale:
        season_start, season_end, season_year = last_completed_season()
        print(
            "\nForecasts pause outside flu season and resume in the fall. "
            f"The newest forecast is from {origin}; showing last season's data "
            f"({season_start.year}-{str(season_start.year + 1)[-2:]}) instead."
        )
        history = [
            row
            for row in history
            if season_start <= parse_date(row["date"]) <= season_end
        ]
        season_forecasts = forecast_season_rows(score_rows, model, state, season_year)
        if season_forecasts:
            state_forecasts = season_forecasts
        else:
            state_forecasts = [
                row
                for row in state_forecasts
                if season_start
                <= parse_date(row["forecast_origin"])
                <= season_end
            ]
            if not state_forecasts:
                print("No saved forecast is available for this state in last season.")

    state_origin = latest_forecast_origin(state_forecasts) or origin
    history = [row for row in history if parse_date(row["date"]) <= state_origin]
    recent_history = history[-6:]
    state_forecasts = sorted(
        state_forecasts, key=lambda row: int(row["horizon_week"])
    )[:4]

    print(f"\nThis week's forecast for {state}")
    print(f"Model: {model.title()}. {reason}")
    rows = []
    for row in recent_history:
        rows.append(
            (
                "Real",
                row["date"][:10],
                format_number(row.get("value", "")),
                "-",
                "-",
            )
        )
    for row in state_forecasts:
        rows.append(
            (
                f"Forecast +{row['horizon_week']}",
                row["forecast_date"][:10],
                format_number(row.get("forecast_value", "")),
                format_interval(row.get("lower_50", ""), row.get("upper_50", "")),
                format_interval(row.get("lower_95", ""), row.get("upper_95", "")),
            )
        )
    if rows:
        print_forecast_table(
            ("Type", "Week ending", "Admissions", "50% range", "95% range"), rows
        )
    else:
        print("No real admissions or forecasts are available for this state.")

    chart_path = CHARTS_DIR / f"{state.lower().replace(' ', '_')}_forecast.png"
    save_state_chart(state, recent_history, state_forecasts, chart_path)
    print(f"Chart saved to: {chart_path.relative_to(ROOT_DIR)}")
    print("How to read this: The ranges show low-to-high estimates, not guarantees.")
    print("Press Enter to return to the menu.")
    input()


def analysis_admissions(state):
    snapshot_path, rows = load_admissions()
    selected = state_rows(rows, state)
    origin = newest_saved_forecast_origin()
    if origin and date.today() - origin > timedelta(weeks=3):
        start, end, _ = last_completed_season()
        selected = [
            row
            for row in selected
            if start <= parse_date(row["date"]) <= end
        ]
    return snapshot_path, selected


def get_trend(state, selected_rows=None):
    if selected_rows is None:
        _, selected_rows = analysis_admissions(state)
    observed = [
        (parse_date(row["date"]), parse_admissions(row.get("value", "")))
        for row in selected_rows
    ]
    observed = [
        (day, value)
        for day, value in observed
        if value is not None and value >= 0
    ]
    observed.sort(key=lambda item: item[0])
    if len(observed) < 2:
        return "steady", f"There is not enough recent data to tell whether flu is rising or falling in {state}."
    previous_date, previous = observed[-2]
    latest_date, latest = observed[-1]
    if latest > previous:
        if previous > 0:
            change = (latest - previous) / previous * 100
            sentence = (
                f"Flu hospitalizations in {state} rose {change:.0f}% "
                f"this week, from {format_number(previous)} to {format_number(latest)}."
            )
        else:
            sentence = (
                f"Flu hospitalizations in {state} rose from "
                f"{format_number(previous)} to {format_number(latest)} this week."
            )
        return "rising", sentence
    if latest < previous:
        if previous > 0:
            change = (previous - latest) / previous * 100
            sentence = (
                f"Flu hospitalizations in {state} fell {change:.0f}% "
                f"this week, from {format_number(previous)} to {format_number(latest)}."
            )
        else:
            sentence = f"Flu hospitalizations in {state} fell this week."
        return "falling", sentence
    return "steady", f"Flu hospitalizations in {state} stayed steady this week at {format_number(latest)}."


def show_trend(state):
    _, rows = analysis_admissions(state)
    _, sentence = get_trend(state, rows)
    print(f"\n{sentence}")
    print("How to read this: This compares the two latest weeks with real admission data.")
    print("Press Enter to return to the menu.")
    input()


def latest_breakdown_file():
    paths = sorted((DATA_DIR / "snapshots").glob(BREAKDOWN_PATTERN))
    if not paths:
        raise FileNotFoundError(
            "No hospital breakdown snapshot is available. "
            "Run `python get_hospital_breakdown.py`."
        )
    return paths[-1], read_csv(paths[-1], "get_hospital_breakdown.py")


def latest_er_visits_file():
    paths = sorted((DATA_DIR / "snapshots").glob(ER_VISITS_PATTERN))
    if not paths:
        raise FileNotFoundError(
            "No ER-visit snapshot is available. Run `python get_er_visits.py`."
        )
    return paths[-1], read_csv(paths[-1], "get_er_visits.py")


def show_hospital(state):
    path, rows = latest_breakdown_file()
    code = next(
        (abbreviation for abbreviation, name in STATE_NAMES.items() if name == state),
        "DC" if state == "District of Columbia" else "",
    )
    selected = [
        row
        for row in rows
        if row.get("state", "").strip().upper() in {code, state.upper()}
    ]
    origin = newest_saved_forecast_origin()
    if origin and date.today() - origin > timedelta(weeks=3):
        start, end, _ = last_completed_season()
        selected = [
            row
            for row in selected
            if start <= parse_date(row["date"]) <= end
        ]
    selected.sort(key=lambda row: parse_date(row["date"]), reverse=True)

    print(f"\nInside the hospital - {state}")
    if not selected:
        print("No hospital breakdown rows are available for this state.")
    else:
        table_rows = [
            (
                row["date"],
                format_number(row.get("total_flu_admissions", "")),
                format_number(row.get("flu_patients_in_icu", "")),
                (
                    f"{format_number(row['flu_icu_share_percent'])}%"
                    if parse_admissions(row.get("flu_icu_share_percent", "")) is not None
                    else "N/A"
                ),
            )
            for row in selected[:4]
        ]
        print_forecast_table(
            ("Week ending", "New flu admissions", "ICU patients", "ICU share"),
            table_rows,
        )
    print(f"Source file: {path.relative_to(ROOT_DIR)}")
    print("How to read this: ICU share is the fraction of hospitalized flu patients in intensive care.")
    print("Press Enter to return to the menu.")
    input()


def show_departments(state):
    er_path, er_rows = latest_er_visits_file()
    admission_path, admission_rows = load_admissions()
    er_state_rows = state_rows(er_rows, state)
    er_state_rows.sort(key=lambda row: parse_date(row["date"]), reverse=True)
    recent_er = er_state_rows[:6]
    admissions_by_date = {
        parse_date(row["date"]): parse_admissions(row.get("value", ""))
        for row in state_rows(admission_rows, state)
    }

    print(f"\nHospital departments - {state}")
    if not recent_er:
        print(f"No ER-visit observations are available for {state}.")
    else:
        table_rows = []
        for row in recent_er:
            try:
                proportion = float(row.get("value", ""))
            except (TypeError, ValueError):
                er_percentage = "N/A"
            else:
                er_percentage = (
                    f"{100 * proportion:.2f}%"
                    if math.isfinite(proportion) and proportion >= 0
                    else "N/A"
                )
            admissions = admissions_by_date.get(parse_date(row["date"]))
            table_rows.append(
                (
                    row["date"],
                    er_percentage,
                    format_number(admissions) if admissions is not None else "N/A",
                )
            )
        print_forecast_table(
            ("Week ending", "ER visits due to flu", "Flu hospital admissions"),
            table_rows,
        )
    print(
        "Walk-in and urgent care clinic visits are not included because there "
        "is no public state-level data for them."
    )
    print(f"ER source file: {er_path.relative_to(ROOT_DIR)}")
    print(f"Admissions source file: {admission_path.relative_to(ROOT_DIR)}")
    print(
        "How to read this: ER visits often rise before hospital admissions, "
        "so they can be an early warning."
    )
    print("Press Enter to return to the menu.")
    input()


def show_trust(state):
    model, _, score_rows = get_model_choice()
    selected = [
        row
        for row in score_rows[model]
        if row.get("location_name") == state
        and row.get("reporting_gap", "").lower() != "true"
    ]
    if not selected:
        print(
            f"\nThere are no saved {model} backtest results for {state}. "
            "Run the matching scoring script after preparing a complete admissions snapshot."
        )
    else:
        count = len(selected)
        inside_50 = sum(row.get("inside_50", "").lower() == "true" for row in selected)
        inside_95 = sum(row.get("inside_95", "").lower() == "true" for row in selected)
        print(
            f"\nIn past seasons, the real number landed inside the 95% range "
            f"{100 * inside_95 / count:.0f} out of 100 times "
            f"({inside_95} of {count} scored forecasts) for {state}."
        )
        print(
            f"It landed inside the 50% range {100 * inside_50 / count:.0f} out of 100 times."
        )
        print(f"These results use the {model} model and exclude reporting-gap weeks.")
    print("How to read this: A 95% range should include the real number most of the time.")
    print("Press Enter to return to the menu.")
    input()


def show_vaccine_info(state):
    print("\nWould you like to help keep people in your community safe from the flu?")
    answer = input("Type yes or no: ").strip().casefold()
    if answer not in {"yes", "y"}:
        print("No problem. You can come back to these flu-shot resources anytime.")
        answer = input("Would you like to see the links anyway? (yes/no): ").strip().casefold()
        if answer not in {"yes", "y"}:
            print("How to read this: These links can help you find local vaccine information and appointments.")
            print("Press Enter to return to the menu.")
            input()
            return

    trend, _ = get_trend(state)
    print(f"\n{call_to_action(state, trend)}")
    print(
        "This site does not book appointments. Use the links above to find and book a flu shot."
    )
    print("How to read this: These links can help you find local vaccine information and appointments.")
    print("Press Enter to return to the menu.")
    input()


def show_about(state):
    snapshot_path, rows = load_admissions()
    selected = state_rows(rows, state)
    latest_dates = [
        parse_date(row["date"])
        for row in selected
        if parse_admissions(row.get("value", "")) is not None
    ]
    latest_date = max(latest_dates) if latest_dates else None
    print("\nAbout the data")
    print("Data sources:")
    print(
        "- CDC FluSight forecast hub target-hospital-admissions.csv for weekly "
        "flu hospital admissions and reported weekly rates."
    )
    print(
        "- CDC NHSN Weekly Hospital Respiratory Data (data.cdc.gov dataset "
        "mpgq-jmmr) for hospital, inpatient-bed, and ICU counts; also used as "
        "the admissions-download fallback."
    )
    print(
        "- CDC FluSight forecast hub target-ed-visits-prop.csv for the share "
        "of emergency department visits due to flu."
    )
    print(
        "- ZIP three-digit prefix ranges in zip_to_state.py to map a ZIP code "
        "to a state."
    )
    print(
        "- state_links.csv, VaccineFinder.org, and 211.org for flu-shot "
        "information and referrals."
    )
    print(
        f"Admission snapshot: {snapshot_path.name}; latest {state} observation: "
        f"{latest_date if latest_date else 'not available'}."
    )
    try:
        er_path, er_rows = latest_er_visits_file()
    except FileNotFoundError as error:
        print(str(error))
    else:
        state_er_dates = [
            parse_date(row["date"])
            for row in state_rows(er_rows, state)
            if parse_admissions(row.get("value", "")) is not None
        ]
        latest_er_date = max(state_er_dates) if state_er_dates else None
        print(
            f"ER snapshot: {er_path.name}; latest {state} observation: "
            f"{latest_er_date if latest_er_date else 'not available'}."
        )
    print(REPORTING_GAP_NOTE)
    print("How to read this: These are state-level reported admissions, not all flu infections.")
    print("Press Enter to return to the menu.")
    input()


def show_state_comparison(state):
    _, rows = load_admissions()
    latest_date = max(parse_date(row["date"]) for row in rows if row.get("date"))
    rows_by_state = {}
    for row in rows:
        if parse_date(row["date"]) != latest_date:
            continue
        name = row.get("location_name", "").strip()
        if name in set(STATE_NAMES.values()) | {"District of Columbia"}:
            rows_by_state[name] = row

    admission_values = {
        name: parse_admissions(row.get("value", ""))
        for name, row in rows_by_state.items()
    }
    rate_values = {
        name: parse_admissions(row.get("weekly_rate", ""))
        for name, row in rows_by_state.items()
    }
    available_admissions = {
        name: value for name, value in admission_values.items() if value is not None and value >= 0
    }
    available_rates = {
        name: value for name, value in rate_values.items() if value is not None and value >= 0
    }

    def rank_text(values):
        state_value = values.get(state)
        if state_value is None:
            return f"No value reported for {state} on {latest_date}."
        rank = 1 + sum(value > state_value for value in values.values())
        return f"{state} ranks {rank} of {len(values)} with {state_value:,.2f}."

    national_row = next(
        (
            row
            for row in rows
            if parse_date(row["date"]) == latest_date
            and row.get("location_name", "").strip() == "US"
        ),
        None,
    )
    national_total = (
        parse_admissions(national_row.get("value", ""))
        if national_row is not None
        else None
    )
    print(f"\nCompare to other states - week ending {latest_date}")
    print(f"Total flu admissions: {rank_text(available_admissions)}")
    print(f"Admissions per 100,000: {rank_text(available_rates)}")
    if national_total is not None and national_total >= 0:
        print(f"National total reported by CDC: {national_total:,.0f} admissions.")
    elif len(available_admissions) == 51:
        national_total = sum(available_admissions.values())
        print(f"National total across 50 states and DC: {national_total:,.0f} admissions.")
    else:
        partial_total = sum(available_admissions.values())
        print(
            f"Partial total across {len(available_admissions)} reporting states/DC: "
            f"{partial_total:,.0f} admissions; missing values were not counted as zero."
        )
    print("How to read this: A smaller rank number means more reported flu admissions.")
    print("The rate ranking adjusts for population using the reported weekly rate.")
    print("Press Enter to return to the menu.")
    input()


def main():
    print("Flu Hospitalization Forecast Dashboard")
    print(
        "This terminal program summarizes state-level flu hospital admissions and forecasts. "
        "It also shows how past forecasts performed and points you to flu-shot resources."
    )
    print(
        "\nStart here:\n"
        "  1. Pick your state or enter a ZIP code.\n"
        "  2. See this week's forecast.\n"
        "  3. Check how accurate past forecasts were.\n"
        "  4. Find out where to get a flu shot."
    )
    state = choose_state()

    while True:
        print_menu()
        choice = input("Choose an option (1-10): ").strip()
        if not choice.isdigit() or not 1 <= int(choice) <= 10:
            print("Please type a number from 1 to 10")
            continue
        option = int(choice)
        try:
            if option == 1:
                show_forecast(state)
            elif option == 2:
                show_trend(state)
            elif option == 3:
                show_state_comparison(state)
            elif option == 4:
                show_hospital(state)
            elif option == 5:
                show_departments(state)
            elif option == 6:
                show_trust(state)
            elif option == 7:
                show_vaccine_info(state)
            elif option == 8:
                show_about(state)
            elif option == 9:
                state = choose_state("Choose a different state")
                print(f"State changed to {state}.")
                print("How to read this: The menu now uses this state's data.")
                print("Press Enter to return to the menu.")
                input()
            elif option == 10:
                print("How to read this: Choose Quit when you are finished.")
                print("Press Enter to quit.")
                input()
                print("Goodbye. Take care!")
                return 0
        except (FileNotFoundError, OSError, ValueError, KeyError) as error:
            print(f"\nI couldn't show that section: {error}")
            print("How to read this: Run the named Python script to create the missing data.")
            print("Press Enter to return to the menu.")
            input()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
