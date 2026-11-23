import csv
import math
from datetime import timedelta
from pathlib import Path

from call_to_action import call_to_action
from check_flu_data import parse_admissions, parse_date


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
FORECASTS_DIR = DATA_DIR / "forecasts"
SCORES_DIR = DATA_DIR / "scores"
OUTPUT_PATH = DATA_DIR / "presentation_stats.md"


def read_csv(path, script):
    if not path.exists():
        raise FileNotFoundError(
            f"not available (missing {path.relative_to(ROOT_DIR)}; "
            f"run `python {script}`)"
        )
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            raise ValueError(
                f"not available ({path.relative_to(ROOT_DIR)} has no CSV header)"
            )
        return list(reader)


def fmt(value):
    if value is None or not math.isfinite(float(value)):
        return "not available"
    return f"{float(value):.1f}"


def newest_snapshot():
    paths = sorted(SNAPSHOTS_DIR.glob("flu_admissions_*.csv"))
    if not paths:
        raise FileNotFoundError(
            f"not available (missing flu admissions snapshot; "
            f"run `python get_flu_data.py`)"
        )
    return paths[-1], read_csv(paths[-1], "get_flu_data.py")


def latest_forecast_model(scores):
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
        for model, rows in scores.items()
    }
    keys = set.intersection(*(set(rows) for rows in score_maps.values()))
    matched = []
    for key in keys:
        rows = {model: model_scores[key] for model, model_scores in score_maps.items()}
        if any(row.get("reporting_gap", "").lower() == "true" for row in rows.values()):
            continue
        matched.append(rows)
    if not matched:
        return "not available", "no matched, non-reporting-gap backtests"

    averages = {
        model: sum(float(rows[model]["wis"]) for rows in matched) / len(matched)
        for model in scores
    }
    model = min(averages, key=averages.get)
    alternatives = ", ".join(
        f"{name.title()} {score:.2f}"
        for name, score in averages.items()
        if name != model
    )
    reason = (
        f"lowest overall WIS ({averages[model]:.2f}) across "
        f"{len(matched):,} matched forecasts; other models: {alternatives}"
    )
    return model, reason


def state_trend(rows):
    observed = [
        (parse_date(row["date"]), parse_admissions(row.get("value", "")))
        for row in rows
        if row.get("location_name", "").strip() == "Massachusetts"
    ]
    observed = [(day, value) for day, value in observed if value is not None and value >= 0]
    observed.sort()
    if len(observed) < 2:
        return "steady"
    if observed[-1][1] > observed[-2][1]:
        return "rising"
    if observed[-1][1] < observed[-2][1]:
        return "falling"
    return "steady"


def build_report():
    sections = []

    try:
        snapshot_path, admissions = newest_snapshot()
        valid_dates = [parse_date(row["date"]) for row in admissions if row.get("date")]
        valid_jurisdictions = {
            row["location_name"].strip()
            for row in admissions
            if row.get("location_name", "").strip()
            and row["location_name"].strip() not in {"US", "Puerto Rico"}
        }
        sections.append(
            "## 1. Data coverage\n"
            f"- Snapshot: `{snapshot_path.name}`\n"
            f"- First date: {min(valid_dates) if valid_dates else 'not available'}\n"
            f"- Last date: {max(valid_dates) if valid_dates else 'not available'}\n"
            f"- Number of weeks: {len(set(valid_dates)) if valid_dates else 'not available'}\n"
            f"- Number of states plus DC: {len(valid_jurisdictions) if valid_jurisdictions else 'not available'}"
        )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 1. Data coverage\n- not available ({error})")
        admissions = []

    try:
        if admissions:
            latest = max(
                parse_date(row["date"])
                for row in admissions
                if row.get("date")
            )
            latest_rows = [row for row in admissions if parse_date(row["date"]) == latest]
            us_rows = [
                row for row in latest_rows
                if row.get("location_name", "").strip() == "US"
            ]
            if us_rows:
                national = parse_admissions(us_rows[0].get("value", ""))
            else:
                state_rows = [
                    row for row in latest_rows
                    if row.get("location_name", "").strip() not in {"", "US"}
                ]
                state_values = [
                    parse_admissions(row.get("value", ""))
                    for row in state_rows
                ]
                names = {row.get("location_name", "").strip() for row in state_rows}
                if len(names) == 51 and all(v is not None and v >= 0 for v in state_values):
                    national = sum(state_values)
                else:
                    national = None

            ranked = []
            for row in latest_rows:
                name = row.get("location_name", "").strip()
                value = parse_admissions(row.get("value", ""))
                if name not in {"", "US"} and value is not None and value >= 0:
                    ranked.append((name, value))
            ranked.sort(key=lambda item: item[1], reverse=True)
            top = "\n".join(
                f"{index}. {name}: {fmt(value)}"
                for index, (name, value) in enumerate(ranked[:5], 1)
            )
            national_text = (
                fmt(national)
                if national is not None
                else "not available (the latest snapshot has no US total and not all 50 states plus DC)"
            )
            sections.append(
                "## 2. This week\n"
                f"- Week ending: {latest.isoformat()}\n"
                f"- National total: {national_text}\n"
                "- 5 states with the most admissions:\n"
                + (top if top else "not available")
            )
        else:
            sections.append(
                "## 2. This week\n"
                "- not available (the flu admissions snapshot is missing)"
            )
    except (KeyError, TypeError, ValueError) as error:
        sections.append(f"## 2. This week\n- not available ({error})")

    try:
        if admissions:
            mass = [
                row for row in admissions
                if row.get("location_name", "").strip() == "Massachusetts"
                and parse_admissions(row.get("value", "")) is not None
            ]
            mass.sort(key=lambda row: parse_date(row["date"]))
            recent = mass[-6:]
            text = "\n".join(
                f"- {row['date'][:10]}: {fmt(parse_admissions(row['value']))}"
                for row in reversed(recent)
            )
            sections.append(
                "## 3. Massachusetts: last 6 weeks\n"
                + (text if text else "- not available")
            )
        else:
            sections.append(
                "## 3. Massachusetts: last 6 weeks\n"
                "- not available (the flu admissions snapshot is missing)"
            )
    except (KeyError, TypeError, ValueError) as error:
        sections.append(f"## 3. Massachusetts: last 6 weeks\n- not available ({error})")

    try:
        score_paths = {
            "baseline": SCORES_DIR / "baseline_scores.csv",
            "improved": SCORES_DIR / "improved_scores.csv",
            "calibrated": SCORES_DIR / "calibrated_scores.csv",
        }
        score_scripts = {
            "baseline": "score_baseline.py",
            "improved": "improved_forecast.py",
            "calibrated": "calibrated_forecast.py",
        }
        scores = {
            model: read_csv(path, score_scripts[model])
            for model, path in score_paths.items()
        }
        model, model_reason = latest_forecast_model(scores)
        if model == "not available":
            sections.append(
                "## 4. Massachusetts forecast\n"
                f"- not available ({model_reason})"
            )
        else:
            paths = sorted(FORECASTS_DIR.glob(f"{model}_*.csv"))
            if not paths:
                sections.append(
                    "## 4. Massachusetts forecast\n"
                    f"- not available (missing {model} forecast file; "
                    f"run `python {score_scripts[model]}`)"
                )
            else:
                forecast_rows = read_csv(paths[-1], score_scripts[model])
                mass_forecasts = [
                    row for row in forecast_rows
                    if row.get("location_name", "").strip() == "Massachusetts"
                ]
                mass_forecasts.sort(key=lambda row: int(row["horizon_week"]))
                lines = []
                for row in mass_forecasts[:4]:
                    lines.append(
                        f"- Horizon {int(row['horizon_week'])}, "
                        f"{row['forecast_date'][:10]}: forecast {fmt(row['forecast_value'])}; "
                        f"50% range {fmt(row['lower_50'])}-{fmt(row['upper_50'])}; "
                        f"95% range {fmt(row['lower_95'])}-{fmt(row['upper_95'])}"
                    )
                sections.append(
                    "## 4. Massachusetts forecast\n"
                    f"- Model: {model}; selected for {model_reason}\n"
                    + ("\n".join(lines) if lines else "- not available (no Massachusetts forecast rows)")
                )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 4. Massachusetts forecast\n- not available ({error})")
        scores = None

    try:
        if scores is None:
            raise FileNotFoundError("score data is unavailable")
        model_rows = {
            model: [
                row for row in scores[model]
                if row.get("reporting_gap", "").lower() != "true"
                and row.get("wis")
            ]
            for model in ("baseline", "improved", "calibrated")
        }
        score_lines = []
        overall = {}
        for model in ("baseline", "improved", "calibrated"):
            rows = model_rows[model]
            by_horizon = []
            valid_wis = [r for r in rows if r.get("wis")]
            overall[model] = sum(float(r["wis"]) for r in valid_wis) / len(valid_wis) if valid_wis else None
            for horizon in range(1, 5):
                horizon_rows = [
                    r for r in rows
                    if r.get("horizon_week") == str(horizon) and r.get("wis")
                ]
                average = (
                    sum(float(r["wis"]) for r in horizon_rows) / len(horizon_rows)
                    if horizon_rows
                    else None
                )
                by_horizon.append(fmt(average))
            score_lines.append(
                f"- {model.title()}: horizons 1-4: "
                + ", ".join(by_horizon)
                + f"; overall: {fmt(overall[model])}"
            )
        available_models = {
            model: wis for model, wis in overall.items() if wis is not None
        }
        if not available_models:
            winner = "not available"
        else:
            winner = min(available_models, key=available_models.get)
        winner_reason = (
            f"; {winner.title()} has the lowest overall WIS "
            f"({available_models[winner]:.2f})"
            if winner != "not available"
            else ""
        )
        sections.append(
            "## 5. Model scores (matched backtests, excluding reporting gaps)\n"
            + "\n".join(score_lines)
            + f"\n- Overall winner: {winner.title()}{winner_reason}"
        )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 5. Model scores\n- not available ({error})")

    try:
        if scores is None:
            raise FileNotFoundError("score data is unavailable")
        coverage_lines = []
        for model in ("baseline", "improved", "calibrated"):
            rows = [
                row for row in scores[model]
                if row.get("reporting_gap", "").lower() != "true"
                and row.get("inside_50") is not None
                and row.get("inside_95") is not None
            ]
            if not rows:
                coverage_lines.append(
                    f"- {model.title()}: 50%: not available; 95%: not available "
                    "(no non-reporting-gap scored forecasts)"
                )
            else:
                pct50 = round(100 * sum(r["inside_50"].lower() == "true" for r in rows) / len(rows))
                pct95 = round(100 * sum(r["inside_95"].lower() == "true" for r in rows) / len(rows))
                coverage_lines.append(
                    f"- {model.title()}: 50%: {pct50}%; 95%: {pct95}%"
                )
        sections.append(
            "## 6. Coverage (excluding reporting-gap forecasts)\n"
            + "\n".join(coverage_lines)
        )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 6. Coverage\n- not available ({error})")

    try:
        if scores is None:
            raise FileNotFoundError("score data is unavailable")
        gap_lines = []
        combined = set()
        for model in ("baseline", "improved", "calibrated"):
            gaps = [row for row in scores[model] if row.get("reporting_gap", "").lower() == "true"]
            keys = {(row["location_name"].strip(), row["forecast_date"][:10]) for row in gaps}
            combined |= keys
            states = sorted({name for name, _ in keys})
            gap_lines.append(
                f"- {model.title()}: {len(keys)} state-weeks"
                + (f" in {', '.join(states)}" if states else "; no states flagged")
            )
        sections.append(
            "## 7. Reporting gap\n"
            + "\n".join(gap_lines)
            + f"\n- Combined unique state-weeks across all score files: {len(combined)}"
        )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 7. Reporting gap\n- not available ({error})")

    try:
        er_paths = sorted((SNAPSHOTS_DIR).glob("flu_er_visits_*.csv"))
        if not er_paths:
            sections.append(
                "## 8. ER visits\n"
                "- not available (missing ER-visit snapshot; run `python get_er_visits.py`)"
            )
        else:
            er_rows = read_csv(er_paths[-1], "get_er_visits.py")
            mass_er = [
                row for row in er_rows
                if row.get("location_name", "").strip() == "Massachusetts"
                and parse_admissions(row.get("value", "")) is not None
            ]
            mass_er.sort(key=lambda row: parse_date(row["date"]))
            if mass_er:
                latest_row = mass_er[-1]
                earlier_date = parse_date(latest_row["date"]) - timedelta(weeks=4)
                earlier_matches = [
                    row for row in mass_er
                    if parse_date(row["date"]) == earlier_date
                ]
                latest_value = 100 * parse_admissions(latest_row["value"])
                earlier_value = (
                    100 * parse_admissions(earlier_matches[-1]["value"])
                    if earlier_matches
                    else None
                )
                sections.append(
                    "## 8. ER visits: Massachusetts\n"
                    f"- Latest ({mass_er[-1]['date'][:10]}): {fmt(latest_value)}%\n"
                    f"- 4 weeks earlier ({earlier_date.isoformat()}): "
                    + (
                        f"{fmt(earlier_value)}%"
                        if earlier_value is not None
                        else "not available (no observation exactly four weeks earlier)"
                    )
                )
            else:
                sections.append(
                    "## 8. ER visits: Massachusetts\n"
                    "- not available (fewer than five Massachusetts ER observations)"
                )
    except (OSError, csv.Error, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 8. ER visits: Massachusetts\n- not available ({error})")

    try:
        if admissions:
            trend = state_trend(admissions)
            sections.append(
                "## 9. Call to action\n"
                "```text\n"
                + call_to_action("Massachusetts", trend)
                + "\n```"
            )
        else:
            sections.append(
                "## 9. Call to action\n"
                "- not available (the flu admissions snapshot is missing, so the current trend cannot be calculated)"
            )
    except (OSError, KeyError, TypeError, ValueError) as error:
        sections.append(f"## 9. Call to action\n- not available ({error})")

    return "# Presentation Statistics\n\n" + "\n\n".join(sections) + "\n"


def main():
    report = build_report()
    OUTPUT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
