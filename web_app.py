import csv
import io
import statistics
from datetime import date, datetime, timedelta
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from call_to_action import (
    HELP_211_URL,
    STATE_LINKS_PATH,
    VACCINE_FINDER_URL,
    call_to_action,
    load_state_links,
)
from check_flu_data import parse_admissions, parse_date
from dashboard import (
    CODE_TO_NAME,
    MODEL_INFO,
    STATE_ALIASES,
    get_model_choice,
    get_trend,
    latest_breakdown_file,
    latest_er_visits_file,
    load_admissions,
    newest_forecast_file,
    state_rows,
)
from get_flu_data import STATE_NAMES
from zip_to_state import zip_to_state


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
STATE_SET = set(STATE_NAMES.values()) | {"District of Columbia"}
STATE_OPTIONS = sorted(STATE_SET)
CODE_BY_STATE = {name: code for code, name in STATE_NAMES.items()}
CODE_BY_STATE["District of Columbia"] = "DC"
PAST_SEASONS = (2022, 2023, 2024, 2025)
BACKGROUND = "#F6F4EF"
FORECAST_COLOR = "#A63D2A"
OBSERVED_COLOR = "#1B2430"
MUTED_COLOR = "#858B92"

st.set_page_config(page_title="Flu, week by week", layout="wide")


def apply_style():
    st.markdown(
        f"""
        <style>
        .stApp {{ background: {BACKGROUND}; color: {OBSERVED_COLOR}; }}
        [data-testid="stHeader"] {{ background: {BACKGROUND}; }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            border-color: #D8D2C7;
            background: {BACKGROUND};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def value_or_none(row, column):
    value = parse_admissions(row.get(column, ""))
    return value if value is not None and value >= 0 else None


def format_count(value):
    return "not reported" if value is None else f"{value:,.0f}"


def format_rate(value):
    return "not reported" if value is None else f"{value:.2f}"


def show_data_error(error):
    st.info(str(error))


def resolve_state(entry):
    entry = entry.strip()
    if len(entry) == 5 and entry.isascii() and entry.isdigit():
        return zip_to_state(entry)
    code = STATE_ALIASES.get(entry.casefold())
    if code is None:
        raise ValueError(
            "Enter a state name, two-letter abbreviation, or five-digit ZIP code."
        )
    return CODE_TO_NAME[code]


def season_start_year(day):
    return day.year if day.month >= 10 else day.year - 1


def week_of_season(day, start_year):
    return (day - date(start_year, 10, 1)).days // 7 + 1


def season_label(start_year):
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def load_weekly_state_rows(rows):
    weekly = {}
    for row in rows:
        name = row.get("location_name", "").strip()
        if name not in STATE_SET or not row.get("date"):
            continue
        day = parse_date(row["date"])
        weekly.setdefault(day, {})[name] = row
    available_dates = sorted(weekly)
    latest = available_dates[-1] if available_dates else None
    previous = available_dates[-2] if len(available_dates) > 1 else None
    return weekly, latest, previous


def national_total(rows, day):
    national_row = next(
        (
            row
            for row in rows
            if row.get("location_name", "").strip() == "US"
            and row.get("date")
            and parse_date(row["date"]) == day
        ),
        None,
    )
    if national_row is not None:
        total = value_or_none(national_row, "value")
        if total is not None:
            return total

    weekly, _, _ = load_weekly_state_rows(rows)
    state_rows_for_day = weekly.get(day, {})
    values = [
        value_or_none(row, "value") for row in state_rows_for_day.values()
    ]
    if len(state_rows_for_day) == 51 and all(value is not None for value in values):
        return sum(values)
    return None


def changes_between_weeks(weekly, latest, previous):
    changes = {}
    if latest is None or previous is None:
        return changes
    current_rows = weekly.get(latest, {})
    previous_rows = weekly.get(previous, {})
    for state, current_row in current_rows.items():
        current = value_or_none(current_row, "value")
        earlier_row = previous_rows.get(state)
        earlier = value_or_none(earlier_row, "value") if earlier_row else None
        if current is None or earlier is None or earlier <= 0:
            continue
        changes[state] = (current - earlier) / earlier * 100
    return changes


def week_change_text(state, weekly, latest, previous):
    if latest is None or previous is None:
        return f"{state}: a week-to-week change is not available."
    current_row = weekly.get(latest, {}).get(state)
    earlier_row = weekly.get(previous, {}).get(state)
    current = value_or_none(current_row, "value") if current_row else None
    earlier = value_or_none(earlier_row, "value") if earlier_row else None
    if current is None or earlier is None:
        return f"{state}: a week-to-week change is not available; missing data is not zero."
    difference = current - earlier
    direction = "rose" if difference > 0 else "fell" if difference < 0 else "stayed level"
    if earlier > 0:
        return (
            f"{state}: admissions {direction} by {abs(difference):,.0f} "
            f"({abs(difference / earlier * 100):.0f}%) from "
            f"{earlier:,.0f} to {current:,.0f}."
        )
    return (
        f"{state}: admissions {direction} from {earlier:,.0f} "
        f"to {current:,.0f}; a percentage change is not available."
    )


def render_changed_box(state, admissions, weekly, latest, previous):
    st.subheader("What changed this week")
    if latest is None or previous is None:
        st.info("There is not enough recent state data to compare weeks.")
        return

    current_rows = weekly.get(latest, {})
    previous_rows = weekly.get(previous, {})
    increases = []
    for name in STATE_SET:
        current_row = current_rows.get(name)
        earlier_row = previous_rows.get(name)
        current = value_or_none(current_row, "value") if current_row else None
        earlier = value_or_none(earlier_row, "value") if earlier_row else None
        if current is not None and earlier is not None and current > earlier:
            increases.append((current - earlier, name, earlier, current))
    increases.sort(reverse=True)

    current_national = national_total(admissions, latest)
    previous_national = national_total(admissions, previous)
    if increases:
        _, biggest_state, earlier, current = increases[0]
        increase_text = (
            f"{biggest_state} had the biggest increase: "
            f"{current - earlier:,.0f} more admissions"
        )
        if earlier > 0:
            increase_text += f" ({(current - earlier) / earlier * 100:.0f}%)."
        else:
            increase_text += " (percentage unavailable because the earlier value was zero)."
    else:
        increase_text = "No state with two reported weeks showed an increase."

    national_text = "National change: not available; missing state values are not counted as zero."
    if current_national is not None and previous_national is not None:
        difference = current_national - previous_national
        if previous_national > 0:
            national_text = (
                f"National admissions {('rose' if difference > 0 else 'fell' if difference < 0 else 'stayed level')} "
                f"{abs(difference):,.0f} ({abs(difference / previous_national * 100):.0f}%) "
                f"to {current_national:,.0f}."
            )
        else:
            national_text = (
                f"National admissions changed from {previous_national:,.0f} "
                f"to {current_national:,.0f}; percentage change is unavailable."
            )

    with st.container(border=True):
        st.markdown(
            f"- {increase_text}\n"
            f"- {week_change_text(state, weekly, latest, previous)}\n"
            f"- {national_text}"
        )


def update_plot_layout(fig, height=440):
    fig.update_layout(
        paper_bgcolor=BACKGROUND,
        plot_bgcolor=BACKGROUND,
        font={"color": OBSERVED_COLOR},
        margin={"l": 18, "r": 18, "t": 28, "b": 24},
        height=height,
        legend={"bgcolor": "rgba(246,244,239,0.8)"},
    )
    return fig


def map_figure(weekly, latest, previous, metric, chosen_state):
    latest_rows = weekly.get(latest, {}) if latest else {}
    changes = changes_between_weeks(weekly, latest, previous)
    map_rows = []
    for state, row in latest_rows.items():
        rate = value_or_none(row, "weekly_rate")
        admissions = value_or_none(row, "value")
        change = changes.get(state)
        plotted_value = change if metric == "change" else rate
        if plotted_value is None:
            continue
        map_rows.append(
            {
                "state": state,
                "code": CODE_BY_STATE.get(state),
                "rate": rate,
                "admissions": admissions,
                "change": change,
                "value": plotted_value,
            }
        )
    map_rows = [row for row in map_rows if row["code"]]
    if not map_rows:
        return None

    if metric == "change":
        maximum = max((abs(row["value"]) for row in map_rows), default=1) or 1
        zmin, zmax = -maximum, maximum
        colorscale = [
            [0, OBSERVED_COLOR],
            [0.5, BACKGROUND],
            [1, FORECAST_COLOR],
        ]
        color_title = "Change (%)"
        hover_title = "Change from last week"
    else:
        maximum = max(row["value"] for row in map_rows) or 1
        zmin, zmax = 0, maximum
        colorscale = [[0, BACKGROUND], [1, FORECAST_COLOR]]
        color_title = "Admissions per 100,000"
        hover_title = "Admissions per 100,000"

    customdata = [
        [
            row["state"],
            format_count(row["admissions"]),
            format_rate(row["rate"]),
            "not available" if row["change"] is None else f"{row['change']:.1f}%",
        ]
        for row in map_rows
    ]
    fig = go.Figure(
        go.Choropleth(
            locations=[row["code"] for row in map_rows],
            locationmode="USA-states",
            z=[row["value"] for row in map_rows],
            zmin=zmin,
            zmax=zmax,
            zmid=0 if metric == "change" else None,
            colorscale=colorscale,
            colorbar={"title": color_title},
            marker={"line": {"color": BACKGROUND, "width": 0.6}},
            customdata=customdata,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Admissions: %{customdata[1]}<br>"
                "Rate: %{customdata[2]} per 100,000<br>"
                "Change: %{customdata[3]}<extra></extra>"
            ),
            name=hover_title,
        )
    )

    chosen_code = CODE_BY_STATE.get(chosen_state)
    if chosen_code:
        fig.add_trace(
            go.Choropleth(
                locations=[chosen_code],
                locationmode="USA-states",
                z=[1],
                zmin=0,
                zmax=1,
                colorscale=[
                    [0, "rgba(246,244,239,0)"],
                    [1, "rgba(246,244,239,0)"],
                ],
                showscale=False,
                marker={"line": {"color": FORECAST_COLOR, "width": 3}},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    fig.update_geos(
        scope="usa",
        projection_type="albers usa",
        bgcolor=BACKGROUND,
        showland=True,
        landcolor=BACKGROUND,
        showlakes=True,
        lakecolor=BACKGROUND,
    )
    fig.update_layout(
        paper_bgcolor=BACKGROUND,
        font={"color": OBSERVED_COLOR},
        margin={"l": 0, "r": 0, "t": 12, "b": 0},
        height=510,
    )
    return fig


def render_where_flu(admissions, weekly, latest, previous, state):
    st.header("1. Where is flu right now?")
    latest_rows = weekly.get(latest, {}) if latest else {}
    ranked = sorted(
        (
            (name, value_or_none(row, "weekly_rate"))
            for name, row in latest_rows.items()
        ),
        key=lambda item: item[1] if item[1] is not None else -1,
        reverse=True,
    )
    ranked = [(name, rate) for name, rate in ranked if rate is not None]
    if ranked:
        top_three = ", ".join(
            f"{name} ({rate:.1f})" for name, rate in ranked[:3]
        )
        st.subheader(f"Highest rates this week: {top_three} per 100,000")
    else:
        st.subheader("State rates are not available for the latest week.")

    metric = st.radio(
        "Map view",
        ("Admissions per 100,000", "Change from last week (%)"),
        horizontal=True,
        key="map_metric",
    )
    if latest is None:
        st.info("Run `python get_flu_data.py` to prepare state flu data.")
    else:
        fig = map_figure(
            weekly,
            latest,
            previous,
            "change" if metric.startswith("Change") else "rate",
            state,
        )
        if fig is None:
            st.info("No state values are available to draw this map.")
        else:
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.caption(
            f"Latest reported week: {latest}. The red outline marks {state}."
        )
    st.write(
        "Darker red means a higher hospitalization rate. In change mode, warmer colors show increases and dark colors show decreases."
        if metric.startswith("Change")
        else "The map shows reported new flu hospital admissions for every 100,000 people; unavailable values are left blank."
    )


def render_compare(admissions, weekly, latest, state):
    st.header("2. How does your state compare?")
    latest_rows = weekly.get(latest, {}) if latest else {}
    ranking = [
        (name, value_or_none(row, "weekly_rate"), value_or_none(row, "value"))
        for name, row in latest_rows.items()
    ]
    ranking = [row for row in ranking if row[1] is not None]
    ranking.sort(key=lambda row: row[1], reverse=True)

    total = national_total(admissions, latest) if latest else None
    st.metric(
        f"National admissions, week ending {latest}" if latest else "National admissions",
        format_count(total),
    )
    if not ranking:
        st.info("No state rates are available for the latest week.")
        return

    colors = [
        FORECAST_COLOR if name == state else OBSERVED_COLOR
        for name, _, _ in ranking
    ]
    fig = go.Figure(
        go.Bar(
            x=[rate for _, rate, _ in ranking],
            y=[name for name, _, _ in ranking],
            orientation="h",
            marker_color=colors,
            customdata=[[format_count(count)] for _, _, count in ranking],
            hovertemplate=(
                "<b>%{y}</b><br>Rate: %{x:.2f} per 100,000"
                "<br>Admissions: %{customdata[0]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        xaxis_title="Admissions per 100,000 people",
        yaxis_title="",
        yaxis={"autorange": "reversed"},
    )
    update_plot_layout(fig, height=max(430, len(ranking) * 22))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    position = next(
        (index for index, row in enumerate(ranking, start=1) if row[0] == state),
        None,
    )
    if position is None:
        st.write(f"No rate was reported for {state} on {latest}.")
    else:
        _, rate, admissions_value = ranking[position - 1]
        st.write(
            f"{state} ranks {position} of {len(ranking)} reporting states/DC "
            f"at {rate:.2f} admissions per 100,000 ({format_count(admissions_value)} admissions)."
        )
    st.write(
        "A higher bar means a higher reported rate after adjusting for population. Missing state values are not counted as zero."
    )


def state_season_series(rows, state, start_year):
    selected = []
    for row in state_rows(rows, state):
        day = parse_date(row["date"])
        if season_start_year(day) != start_year:
            continue
        selected.append(
            (week_of_season(day, start_year), value_or_none(row, "value"))
        )
    return selected


def seasonal_headline(rows, state, current_year):
    current_series = state_season_series(rows, state, current_year)
    current_valid = [
        (week, value) for week, value in current_series if value is not None
    ]
    if not current_valid:
        return f"No current-season admissions are available for {state}."
    current_week, current_value = current_valid[-1]
    past_values = []
    for start_year in PAST_SEASONS:
        if start_year >= current_year:
            continue
        match = dict(state_season_series(rows, state, start_year)).get(current_week)
        if match is not None:
            past_values.append(match)
    if not past_values:
        return (
            f"{state} reported {current_value:,.0f} admissions in season week "
            f"{current_week}; there are no comparable past-season values."
        )
    usual = statistics.median(past_values)
    comparison = "higher" if current_value > usual else "lower" if current_value < usual else "about the same"
    return (
        f"{state} has {current_value:,.0f} admissions this week, {comparison} "
        f"than the past-season median of {usual:,.0f} at the same point."
    )


def render_change_story(admissions, latest, state):
    st.header("3. How is it changing?")
    if latest is None:
        st.info("Run `python get_flu_data.py` to prepare weekly admissions.")
        return

    if st.session_state.get("compare_main_state") != state:
        st.session_state["compare_states"] = [state]
        st.session_state["compare_main_state"] = state
    compare_states = st.multiselect(
        "Compare up to 3 states on the current-season line",
        options=STATE_OPTIONS,
        max_selections=3,
        key="compare_states",
    )
    current_year = season_start_year(latest)
    st.subheader(seasonal_headline(admissions, state, current_year))

    fig = go.Figure()
    for start_year in PAST_SEASONS:
        if start_year >= current_year:
            continue
        series = state_season_series(admissions, state, start_year)
        if not series:
            continue
        fig.add_trace(
            go.Scatter(
                x=[week for week, _ in series],
                y=[value for _, value in series],
                mode="lines",
                name=season_label(start_year),
                line={"color": MUTED_COLOR, "width": 1.2},
                connectgaps=False,
                hovertemplate=(
                    f"{season_label(start_year)}<br>Week %{{x}}: %{{y:,.0f}}"
                    " admissions<extra></extra>"
                ),
            )
        )

    visible_states = compare_states or [state]
    line_dashes = ("solid", "dash", "dot")
    for index, compare_state in enumerate(visible_states[:3]):
        series = state_season_series(admissions, compare_state, current_year)
        if not series:
            continue
        fig.add_trace(
            go.Scatter(
                x=[week for week, _ in series],
                y=[value for _, value in series],
                mode="lines+markers" if compare_state == state else "lines",
                name=f"{compare_state} ({season_label(current_year)})",
                line={
                    "color": OBSERVED_COLOR if compare_state == state else FORECAST_COLOR,
                    "width": 3 if compare_state == state else 2,
                    "dash": line_dashes[index],
                },
                connectgaps=False,
                hovertemplate=(
                    f"{compare_state}<br>Week %{{x}}: %{{y:,.0f}}"
                    " admissions<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        xaxis_title="Week of flu season (October through May)",
        yaxis_title="Weekly flu hospital admissions",
        xaxis={"range": [0, 36]},
        hovermode="x unified",
    )
    update_plot_layout(fig, height=460)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.write(
        "Thin gray lines show past seasons aligned by week; the dark line is the selected state this season. Use Compare mode to add up to two other states."
    )


def make_forecast_figure(history, forecasts):
    fig = go.Figure()
    observed = [
        (parse_date(row["date"]), value_or_none(row, "value"))
        for row in history
        if row.get("date")
    ][-12:]
    observed = [(day, value) for day, value in observed if value is not None]
    sorted_forecasts = sorted(forecasts, key=lambda row: int(row["horizon_week"]))
    forecast_dates = [parse_date(row["forecast_date"]) for row in sorted_forecasts]
    anchor_date = observed[-1][0] if observed else None
    anchor_value = observed[-1][1] if observed else None

    if observed:
        fig.add_trace(
            go.Scatter(
                x=[day for day, _ in observed],
                y=[value for _, value in observed],
                mode="lines+markers",
                name="Observed admissions",
                line={"color": OBSERVED_COLOR, "width": 2.5},
            )
        )

    if anchor_date is not None and anchor_value is not None and sorted_forecasts:
        band_dates = [anchor_date, *forecast_dates]
        for lower_column, upper_column, label, opacity in (
            ("lower_95", "upper_95", "95% range", 0.12),
            ("lower_50", "upper_50", "50% range", 0.28),
        ):
            lower = [anchor_value] + [
                value_or_none(row, lower_column) for row in sorted_forecasts
            ]
            upper = [anchor_value] + [
                value_or_none(row, upper_column) for row in sorted_forecasts
            ]
            if any(value is None for value in lower + upper):
                continue
            fig.add_trace(
                go.Scatter(
                    x=band_dates,
                    y=upper,
                    mode="lines",
                    line={"width": 0},
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=band_dates,
                    y=lower,
                    mode="lines",
                    line={"width": 0},
                    fill="tonexty",
                    fillcolor=f"rgba(166,61,42,{opacity})",
                    name=label,
                    hoverinfo="skip",
                )
            )
        forecast_points = [anchor_value] + [
            value_or_none(row, "forecast_value") for row in sorted_forecasts
        ]
        fig.add_trace(
            go.Scatter(
                x=band_dates,
                y=forecast_points,
                mode="lines+markers",
                name="Forecast",
                line={"color": FORECAST_COLOR, "width": 3, "dash": "dash"},
                connectgaps=False,
            )
        )
    fig.update_layout(
        xaxis_title="Week ending",
        yaxis_title="Weekly flu hospital admissions",
        hovermode="x unified",
    )
    return update_plot_layout(fig, height=450)


def render_forecast(admissions, state, model, reason, forecast_path, forecasts, forecast_error):
    st.header("4. What happens next?")
    if forecast_error:
        show_data_error(forecast_error)
        return
    if not forecasts:
        st.info("No forecast rows are available.")
        return

    st.write(f"**Model shown: {model.title()}.** {reason}")

    forecast_rows = sorted(
        (
            row
            for row in forecasts
            if row.get("location_name", "").strip() == state
        ),
        key=lambda row: int(row["horizon_week"]),
    )[:4]
    history = state_rows(admissions, state)
    if not forecast_rows:
        st.info(f"No forecast rows are available for {state} in {forecast_path.name}.")
        return

    fig = make_forecast_figure(history, forecast_rows)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    next_week = forecast_rows[0]
    point = value_or_none(next_week, "forecast_value")
    lower = value_or_none(next_week, "lower_95")
    upper = value_or_none(next_week, "upper_95")
    if point is None or lower is None or upper is None:
        st.write(
            f"The next-week forecast or its range is not reported for {state}; missing values are not treated as zero."
        )
    else:
        st.write(
            f"Next week, the model forecasts about {point:,.0f} flu admissions "
            f"in {state}, with a 95% range from {lower:,.0f} to {upper:,.0f}."
        )
    st.caption(f"Forecast file: {forecast_path.name}.")

    download_rows = []
    for row in history:
        download_rows.append(
            {
                "date": row.get("date", ""),
                "location": row.get("location", ""),
                "location_name": state,
                "type": "observed",
                "horizon_week": "",
                "admissions": row.get("value", ""),
                "lower_50": "",
                "upper_50": "",
                "lower_95": "",
                "upper_95": "",
            }
        )
    for row in forecast_rows:
        download_rows.append(
            {
                "date": row.get("forecast_date", ""),
                "location": row.get("location", ""),
                "location_name": state,
                "type": "forecast",
                "horizon_week": row.get("horizon_week", ""),
                "admissions": row.get("forecast_value", ""),
                "lower_50": row.get("lower_50", ""),
                "upper_50": row.get("upper_50", ""),
                "lower_95": row.get("lower_95", ""),
                "upper_95": row.get("upper_95", ""),
            }
        )
    output = io.StringIO(newline="")
    columns = (
        "date",
        "location",
        "location_name",
        "type",
        "horizon_week",
        "admissions",
        "lower_50",
        "upper_50",
        "lower_95",
        "upper_95",
    )
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(download_rows)
    safe_state = state.lower().replace(" ", "_")
    st.download_button(
        "Download this data",
        output.getvalue(),
        file_name=f"{safe_state}_flu_history_and_forecast.csv",
        mime="text/csv",
    )


def matched_model_coverage(score_rows):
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
    if not score_maps or any(not rows for rows in score_maps.values()):
        return {}
    keys = set.intersection(*(set(rows) for rows in score_maps.values()))
    matched = []
    for key in keys:
        rows = {model: model_scores[key] for model, model_scores in score_maps.items()}
        if any(row.get("reporting_gap", "").lower() == "true" for row in rows.values()):
            continue
        matched.append(rows)
    result = {}
    for model in score_rows:
        valid = [
            row[model]
            for row in matched
            if row[model].get("inside_95", "").lower() in {"true", "false"}
        ]
        if valid:
            result[model] = 100 * sum(
                row["inside_95"].lower() == "true" for row in valid
            ) / len(valid)
    return result


def render_trust(model, reason, score_rows, score_error):
    st.header("5. How much can you trust this?")
    if score_error:
        show_data_error(score_error)
        return
    coverage = matched_model_coverage(score_rows)
    if not coverage:
        st.info("No matched backtest coverage results are available.")
        return

    names = list(MODEL_INFO)
    values = [coverage.get(name) for name in names]
    colors = [
        FORECAST_COLOR if name == model else OBSERVED_COLOR for name in names
    ]
    fig = go.Figure(
        go.Bar(
            x=names,
            y=values,
            marker_color=colors,
            text=[f"{value:.1f}%" if value is not None else "N/A" for value in values],
            textposition="outside",
            hovertemplate="%{x}: %{y:.1f}% of real values inside the 95% range<extra></extra>",
        )
    )
    fig.add_hline(
        y=95,
        line={"color": FORECAST_COLOR, "width": 2, "dash": "dash"},
        annotation_text="95% target",
        annotation_position="top left",
    )
    fig.update_layout(
        xaxis_title="Model",
        yaxis_title="Backtest forecasts covered",
        yaxis={"range": [0, 105], "ticksuffix": "%"},
    )
    update_plot_layout(fig, height=390)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.write(
        f"The {model.title()} model is shown because it had the lowest average WIS. {reason}"
    )
    st.write(
        "The bars show how often each model's 95% range contained the real result in past forecasts; the dashed line marks the 95% goal."
    )


def render_hospital(admissions, state, er_rows, er_error):
    st.header("6. What's happening in the hospital?")
    if not admissions:
        st.info("Run `python get_flu_data.py` to prepare weekly admissions.")
        return
    if er_error:
        show_data_error(er_error)
        return

    state_admissions = state_rows(admissions, state)[-12:]
    if not state_admissions:
        st.info(f"No admissions observations are available for {state}.")
        return
    dates = [parse_date(row["date"]) for row in state_admissions]
    admissions_values = [value_or_none(row, "value") for row in state_admissions]
    er_by_date = {}
    for row in state_rows(er_rows, state):
        er_by_date[parse_date(row["date"])] = value_or_none(row, "value")
    er_values = [er_by_date.get(day) for day in dates]
    latest_er = next(
        (value for value in reversed(er_values) if value is not None),
        None,
    )
    latest_admissions = next(
        (value for value in reversed(admissions_values) if value is not None),
        None,
    )
    latest_er_text = (
        f"{latest_er * 100:.2f}%" if latest_er is not None else "not reported"
    )
    st.subheader(
        f"{state}: {latest_er_text} of ER visits due to flu; "
        f"{format_count(latest_admissions)} hospital admissions."
    )

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=[None if value is None else value * 100 for value in er_values],
            mode="lines+markers",
            name="ER visits due to flu",
            line={"color": FORECAST_COLOR, "width": 2.5},
            connectgaps=False,
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=admissions_values,
            mode="lines+markers",
            name="Flu hospital admissions",
            line={"color": OBSERVED_COLOR, "width": 2.5},
            connectgaps=False,
        ),
        secondary_y=True,
    )
    fig.update_xaxes(title_text="Week ending")
    fig.update_yaxes(title_text="ER visits due to flu (%)", ticksuffix="%", secondary_y=False)
    fig.update_yaxes(title_text="New flu hospital admissions", secondary_y=True)
    update_plot_layout(fig, height=440)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.write(
        "ER visits often rise first, so they can be an early signal before hospital admissions increase."
    )


def render_community(state, admissions):
    st.header("7. What can you do?")
    st.write("Would you like to help keep people in your community safe from the flu?")
    yes_column, no_column = st.columns(2)
    if yes_column.button("Yes, show me how", width="stretch"):
        st.session_state["community_choice"] = "yes"
    if no_column.button("Not right now", width="stretch"):
        st.session_state["community_choice"] = "no"

    choice = st.session_state.get("community_choice")
    if choice in {"yes", "links"}:
        try:
            state_history = state_rows(admissions, state)
            valid_history = [
                row for row in state_history if value_or_none(row, "value") is not None
            ]
            if len(valid_history) >= 2:
                trend, _ = get_trend(state, state_history)
                message = call_to_action(state, trend)
                st.write(message.splitlines()[0])
            else:
                st.write(
                    f"The recent flu trend is not available for {state}, but these links can help you find a flu shot."
                )
            links = load_state_links()
            link_columns = st.columns(3)
            link_columns[0].link_button(
                "State health department",
                links[state],
                width="stretch",
            )
            link_columns[1].link_button(
                "VaccineFinder.org",
                VACCINE_FINDER_URL,
                width="stretch",
            )
            link_columns[2].link_button(
                "211",
                HELP_211_URL,
                width="stretch",
            )
            st.write("This site does not book appointments.")
        except (OSError, ValueError, KeyError) as error:
            show_data_error(error)
    elif choice == "no":
        st.write("No problem. You can come back to these flu-shot links anytime.")
        if st.button("See the links anyway"):
            st.session_state["community_choice"] = "links"
            st.rerun()


def last_updated(path):
    if path is None or not path.exists():
        return "not available"
    suffix = path.stem.rsplit("_", 1)[-1]
    if len(suffix) == 10 and suffix[4:5] == "-":
        return suffix
    return f"{datetime.fromtimestamp(path.stat().st_mtime).date()} (local file)"


def render_about(admissions_path, er_path, breakdown_path, forecast_path):
    st.header("8. About the data")
    with st.expander("Sources, update dates, and limitations", expanded=False):
        sources = [
            (
                "CDC FluSight hospital admissions and weekly rates",
                admissions_path,
                "get_flu_data.py",
            ),
            (
                "CDC NHSN hospital, inpatient-bed, and ICU counts",
                breakdown_path,
                "get_hospital_breakdown.py",
            ),
            (
                "CDC FluSight emergency-department visits due to flu",
                er_path,
                "get_er_visits.py",
            ),
            (
                "Project forecast from the lowest-WIS model",
                forecast_path,
                "calibrated_forecast.py",
            ),
            (
                "Baseline ZIP-prefix to state mapping in zip_to_state.py",
                ROOT_DIR / "zip_to_state.py",
                "zip_to_state.py",
            ),
            (
                "State health department links in state_links.csv",
                STATE_LINKS_PATH,
                "state_links.csv is a project reference file; no download script",
            ),
            (
                "VaccineFinder.org and 211.org",
                None,
                "No dated update is recorded for these external references",
            ),
        ]
        for model, info in MODEL_INFO.items():
            path = info["scores"]
            sources.append(
                (
                    f"{model.title()} model backtest scores",
                    path,
                    info["score_script"],
                )
            )

        st.markdown("**Sources and last updated**")
        for label, path, script in sources:
            if path is not None and not path.exists():
                show_data_error(
                    FileNotFoundError(
                        f"Missing {path.relative_to(ROOT_DIR)}. Run `python {script}`."
                    )
                )
                updated = "not available"
            else:
                updated = last_updated(path)
                if path is None:
                    updated = script
            st.write(f"- {label}: {updated}")
        st.info(
            "Massachusetts, Minnesota, and West Virginia are missing data from May to October 2024 because hospital reporting was not required."
        )
        st.caption(
            "Snapshot dates are the local file dates; score and reference dates are local file modification dates where available."
        )


def main():
    apply_style()
    st.title("Flu, week by week")
    st.write(
        "Explore flu hospital admissions, compare seasons, and see what the forecast says for your state."
    )
    entry = st.text_input(
        "Your state, two-letter abbreviation, or 5-digit ZIP code",
        value="Massachusetts",
        key="state_entry",
    )
    try:
        state = resolve_state(entry)
    except (TypeError, ValueError) as error:
        st.error(str(error))
        return

    try:
        admissions_path, admissions = load_admissions()
        admissions_error = None
    except (OSError, ValueError, KeyError) as error:
        admissions_path, admissions = None, []
        admissions_error = error

    try:
        er_path, er_rows = latest_er_visits_file()
        er_error = None
    except (OSError, ValueError, KeyError) as error:
        er_path, er_rows = None, []
        er_error = error

    try:
        breakdown_path, _ = latest_breakdown_file()
    except (OSError, ValueError, KeyError) as error:
        breakdown_path = None
        breakdown_error = error
    else:
        breakdown_error = None

    try:
        model, reason, score_rows = get_model_choice()
        score_error = None
    except (OSError, ValueError, KeyError) as error:
        model, reason, score_rows = "", "", {}
        score_error = error

    forecast_path = None
    forecasts = []
    forecast_error = None
    if model:
        try:
            forecast_path, forecasts = newest_forecast_file(model)
        except (OSError, ValueError, KeyError) as error:
            forecast_error = error

    weekly, latest, previous = load_weekly_state_rows(admissions)
    if latest is None:
        show_data_error(
            admissions_error
            or FileNotFoundError("No state admission dates are available. Run `python get_flu_data.py`.")
        )
    elif admissions_error is None:
        render_changed_box(state, admissions, weekly, latest, previous)

    if forecast_error:
        st.warning(str(forecast_error))
    elif forecasts:
        origins = [
            parse_date(row["forecast_origin"])
            for row in forecasts
            if row.get("forecast_origin")
        ]
        newest_origin = max(origins) if origins else None
        if newest_origin is not None and date.today() - newest_origin > timedelta(weeks=3):
            st.warning(
                "Forecasts pause outside flu season and resume in the fall. "
                f"The newest saved forecast is from {newest_origin}."
            )

    render_where_flu(admissions, weekly, latest, previous, state)
    if admissions_error:
        show_data_error(admissions_error)
    render_compare(admissions, weekly, latest, state)
    render_change_story(admissions, latest, state)
    render_forecast(
        admissions,
        state,
        model,
        reason,
        forecast_path,
        forecasts,
        forecast_error or score_error,
    )
    render_trust(model, reason, score_rows, score_error)
    render_hospital(admissions, state, er_rows, er_error)
    render_community(state, admissions)
    render_about(admissions_path, er_path, breakdown_path, forecast_path)
    if breakdown_error:
        show_data_error(breakdown_error)


if __name__ == "__main__":
    main()
