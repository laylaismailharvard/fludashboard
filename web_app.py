import csv
import io
import statistics
from datetime import date, datetime, timedelta
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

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
SECONDARY_COLOR = "#5B6470"
MUTED_COLOR = SECONDARY_COLOR
GRID_COLOR = "#D3CDC1"

st.set_page_config(page_title="Flu, week by week", layout="wide")


def apply_style():
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=Source+Serif+4:wght@500;600;700&display=swap');
        :root {{
            --paper: {BACKGROUND};
            --surface: #ECE7DD;
            --ink: {OBSERVED_COLOR};
            --accent: {FORECAST_COLOR};
            --muted: {SECONDARY_COLOR};
            --rule: {GRID_COLOR};
        }}
        .stApp, [data-testid="stHeader"] {{
            background: var(--paper);
            color: var(--ink);
            font-family: "Public Sans", sans-serif;
        }}
        .stMainBlockContainer {{
            max-width: 1100px;
            padding-top: 6rem;
            padding-bottom: 5rem;
        }}
        h1, h2, h3, [data-testid="stMetricValue"] {{
            font-family: "Source Serif 4", Georgia, serif !important;
            color: var(--ink);
        }}
        h1 {{ font-size: clamp(2.6rem, 6vw, 4.5rem) !important; letter-spacing: -0.045em; }}
        h2 {{
            font-size: clamp(1.75rem, 3vw, 2.4rem) !important;
            letter-spacing: -0.025em;
            scroll-margin-top: 7rem;
        }}
        p, label, .stCaption, [data-testid="stMarkdownContainer"] {{
            font-family: "Public Sans", sans-serif;
        }}
        .stCaption, [data-testid="stCaptionContainer"] {{ color: var(--muted); }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            border-color: var(--rule);
            border-radius: 12px;
            background: var(--surface);
            box-shadow: 0 3px 14px rgba(27,36,48,0.06);
        }}
        .story-rule {{
            border: 0;
            border-top: 1px solid var(--rule);
            margin: 3.5rem 0 2.75rem;
        }}
        div[data-testid="stElementContainer"]:has(.top-banner) {{
            position: sticky;
            top: 3rem;
            z-index: 999;
            background: var(--surface);
        }}
        .top-banner {{
            position: relative;
            padding: .65rem 1rem;
            margin: 0 0 1.1rem;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 1.25rem;
            background: var(--surface);
            border-bottom: 1px solid var(--rule);
            color: var(--ink);
            font-size: .92rem;
        }}
        .top-banner a, a {{ color: var(--accent) !important; font-weight: 600; }}
        .stat-frame {{
            border: 0;
            width: 100%;
            height: 156px;
            display: block;
        }}
        [data-testid="stPlotlyChart"] {{ margin: .4rem 0 1.2rem; }}
        .stButton button, .stLinkButton a {{ border-radius: 8px; }}
        .progress-track {{
            position: fixed;
            inset: 0 0 auto;
            height: 3px;
            z-index: 1000;
            pointer-events: none;
            background: transparent;
        }}
        .progress-track::after {{
            content: "";
            display: block;
            width: 100%;
            height: 100%;
            background: var(--accent);
            transform-origin: left;
            transform: scaleX(0);
        }}
        @media (prefers-reduced-motion: no-preference) {{
            html {{ scroll-behavior: smooth; }}
            .progress-track::after {{
                animation: reading-progress linear both;
                animation-timeline: scroll(root block);
            }}
            @keyframes reading-progress {{ to {{ transform: scaleX(1); }} }}
            .stButton button, .stLinkButton a {{
                transition: transform .18s ease, box-shadow .18s ease;
            }}
            .stButton button:hover, .stLinkButton a:hover {{
                transform: translateY(-1px);
                box-shadow: 0 4px 12px rgba(27,36,48,.12);
            }}
            h2 {{
                animation: story-arrive .6s ease both;
                animation-timeline: view();
                animation-range: entry 0% entry 30%;
            }}
            [data-testid="stPlotlyChart"], [data-testid="stMarkdownContainer"] {{
                animation: story-stagger .6s ease both;
                animation-timeline: view();
                animation-range: entry 0% entry 18%;
            }}
            [data-testid="stElementContainer"]:nth-child(3n + 1) {{
                animation-delay: .06s;
            }}
            [data-testid="stElementContainer"]:nth-child(3n + 2) {{
                animation-delay: .12s;
            }}
            @keyframes story-arrive {{
                from {{ opacity: 0; transform: translateY(18px); }}
                to {{ opacity: 1; transform: translateY(0); }}
            }}
            @keyframes story-stagger {{
                from {{ opacity: 0; transform: translateY(10px); }}
                to {{ opacity: 1; transform: translateY(0); }}
            }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            html {{ scroll-behavior: auto; }}
        }}
        </style>
        <div class="progress-track" aria-hidden="true"></div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def cached_admissions():
    return load_admissions()


@st.cache_data(show_spinner=False)
def cached_er_visits():
    return latest_er_visits_file()


@st.cache_data(show_spinner=False)
def cached_breakdown():
    return latest_breakdown_file()


@st.cache_data(show_spinner=False)
def cached_model_choice():
    return get_model_choice()


@st.cache_data(show_spinner=False)
def cached_forecast(model):
    return newest_forecast_file(model)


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


def render_hero(admissions, weekly, latest, previous, state):
    current_rows = weekly.get(latest, {}) if latest else {}
    state_row = current_rows.get(state)
    state_value = value_or_none(state_row, "value") if state_row else None
    national_value = national_total(admissions, latest) if latest else None
    previous_row = weekly.get(previous, {}).get(state) if previous else None
    previous_value = (
        value_or_none(previous_row, "value") if previous_row else None
    )
    if state_value is not None and previous_value is not None and previous_value > 0:
        change = (state_value - previous_value) / previous_value * 100
        change_value = abs(change)
        change_prefix = "+" if change > 0 else "−" if change < 0 else ""
        change_suffix = "%"
        change_label = f"{state} change from last week"
    else:
        change_value = None
        change_prefix = ""
        change_suffix = ""
        change_label = f"{state} change from last week"

    def card_value(value, prefix="", suffix=""):
        if value is None:
            return '<span class="stat-missing">Not reported</span>'
        return (
            f'<span class="count-value" data-value="{value}" '
            f'data-prefix="{prefix}" data-suffix="{suffix}">0</span>'
        )

    cards = (
        ("National admissions this week", national_value, "", " admissions"),
        (f"{state} admissions this week", state_value, "", " admissions"),
        (change_label, change_value, change_prefix, change_suffix),
    )
    card_html = "".join(
        f'<article class="stat-card"><div class="stat-label">{label}</div>'
        f'<div class="stat-number">{card_value(value, prefix, suffix)}</div>'
        f'<div class="stat-date">Week ending {latest or "not available"}</div></article>'
        for label, value, prefix, suffix in cards
    )
    html = f"""
    <!doctype html><html><head><meta charset="utf-8">
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600&family=Source+Serif+4:wght@500;600;700&display=swap');
      * {{ box-sizing: border-box; }}
      body {{ margin: 0; background: transparent; color: #1B2430; font-family: "Public Sans",sans-serif; }}
      .cards {{ display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 16px; padding: 3px 2px 14px; }}
      .stat-card {{ min-height: 132px; padding: 19px 21px; border-radius: 12px; background: #ECE7DD; box-shadow: 0 4px 16px rgba(27,36,48,.08); }}
      .stat-label {{ color: #5B6470; font-size: 13px; line-height: 1.4; }}
      .stat-number {{ margin-top: 9px; font: 600 clamp(25px,3vw,34px)/1.1 "Source Serif 4",Georgia,serif; font-variant-numeric: tabular-nums; }}
      .stat-date {{ margin-top: 8px; color: #5B6470; font-size: 11px; }}
      .stat-missing {{ color: #5B6470; font: 500 18px "Public Sans",sans-serif; }}
      @media(max-width:620px) {{
        .cards {{ grid-template-columns: repeat(3,minmax(0,1fr)); gap: 6px; }}
        .stat-card {{ min-height: 110px; padding: 12px 8px; }}
        .stat-label {{ font-size: 10px; }}
        .stat-number {{ font-size: clamp(15px,4vw,24px); overflow-wrap: anywhere; }}
        .stat-date {{ font-size: 9px; }}
      }}
      @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; transition: none !important; }} }}
    </style></head><body><div class="cards">{card_html}</div>
    <script>
      document.querySelectorAll(".count-value").forEach((el) => {{
        const target = Number(el.dataset.value);
        const prefix = el.dataset.prefix || "";
        const suffix = el.dataset.suffix || "";
        const digits = target < 10 && suffix === "%" ? 1 : 0;
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {{
          el.textContent = prefix + target.toLocaleString(undefined, {{
            maximumFractionDigits: digits,
            minimumFractionDigits: digits
          }}) + suffix;
          return;
        }}
        const started = performance.now();
        const duration = 1200;
        const tick = (now) => {{
          const progress = Math.min((now - started) / duration, 1);
          const eased = 1 - Math.pow(1 - progress, 3);
          const value = target * eased;
          el.textContent = prefix + value.toLocaleString(undefined, {{
            maximumFractionDigits: digits,
            minimumFractionDigits: digits
          }}) + suffix;
          if (progress < 1) requestAnimationFrame(tick);
        }};
        requestAnimationFrame(tick);
      }});
    </script></body></html>
    """
    components.html(html, height=160, scrolling=False, tab_index=-1)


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
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Public Sans, sans-serif", "color": OBSERVED_COLOR},
        margin={"l": 18, "r": 18, "t": 16, "b": 24},
        height=height,
        legend={"bgcolor": "rgba(246,244,239,0.82)", "font": {"color": SECONDARY_COLOR}},
        hoverlabel={
            "bgcolor": "#ECE7DD",
            "bordercolor": GRID_COLOR,
            "font": {"family": "Public Sans, sans-serif", "color": OBSERVED_COLOR},
        },
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor=GRID_COLOR,
        gridwidth=0.6,
        zeroline=False,
        linecolor=GRID_COLOR,
        tickfont={"color": SECONDARY_COLOR},
        title_font={"color": SECONDARY_COLOR},
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=GRID_COLOR,
        gridwidth=0.6,
        zeroline=False,
        linecolor=GRID_COLOR,
        tickfont={"color": SECONDARY_COLOR},
        title_font={"color": SECONDARY_COLOR},
    )
    return fig


def map_figure(weekly, dates, metric, chosen_state, selected_date):
    def values_for(day):
        date_index = dates.index(day)
        previous = dates[date_index - 1] if date_index else None
        current_rows = weekly.get(day, {})
        changes = changes_between_weeks(weekly, day, previous)
        rows = []
        for state, row in current_rows.items():
            rate = value_or_none(row, "weekly_rate")
            admissions = value_or_none(row, "value")
            change = changes.get(state)
            plotted_value = change if metric == "change" else rate
            code = CODE_BY_STATE.get(state)
            if plotted_value is None or not code:
                continue
            rows.append(
                {
                    "state": state,
                    "code": code,
                    "rate": rate,
                    "admissions": admissions,
                    "change": change,
                    "value": plotted_value,
                }
            )
        return rows

    def make_trace(day):
        map_rows = values_for(day)
        if not map_rows:
            return go.Choropleth(locations=[], z=[])
        if metric == "change":
            maximum = max((abs(row["value"]) for row in map_rows), default=1) or 1
            zmin, zmax = -maximum, maximum
            colorscale = [
                [0, OBSERVED_COLOR],
                [0.5, BACKGROUND],
                [1, FORECAST_COLOR],
            ]
            color_title = "Change (%)"
        else:
            maximum = max(row["value"] for row in map_rows) or 1
            zmin, zmax = 0, maximum
            colorscale = [[0, BACKGROUND], [1, FORECAST_COLOR]]
            color_title = "Admissions per 100,000"
        customdata = [
            [
                row["state"],
                day.isoformat(),
                format_count(row["admissions"]),
                format_rate(row["rate"]),
                "not available" if row["change"] is None else f"{row['change']:.1f}%",
            ]
            for row in map_rows
        ]
        return go.Choropleth(
            locations=[row["code"] for row in map_rows],
            locationmode="USA-states",
            z=[row["value"] for row in map_rows],
            zmin=zmin,
            zmax=zmax,
            zmid=0 if metric == "change" else None,
            colorscale=colorscale,
            colorbar={"title": color_title, "tickfont": {"color": SECONDARY_COLOR}},
            marker={"line": {"color": BACKGROUND, "width": 0.6}},
            customdata=customdata,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>Week ending %{customdata[1]}<br>"
                "Admissions: %{customdata[2]}<br>"
                "Rate: %{customdata[3]} per 100,000<br>"
                "Change: %{customdata[4]}<extra></extra>"
            ),
            name=color_title,
        )

    if not dates or not values_for(selected_date):
        return None

    fig = go.Figure(
        make_trace(selected_date)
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
    fig.frames = [
        go.Frame(name=day.isoformat(), data=[make_trace(day)])
        for day in dates
        if values_for(day)
    ]
    frame_names = [frame.name for frame in fig.frames]
    fig.update_layout(
        updatemenus=[
            {
                "type": "buttons",
                "showactive": False,
                "x": 0,
                "y": -0.08,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 650, "redraw": True},
                                "transition": {"duration": 350},
                                "fromcurrent": False,
                            },
                        ],
                    }
                ],
            }
        ],
        sliders=[
            {
                "active": frame_names.index(selected_date.isoformat()),
                "currentvalue": {"prefix": "Week ending "},
                "steps": [
                    {
                        "label": name,
                        "method": "animate",
                        "args": [
                            [name],
                            {
                                "frame": {"duration": 0, "redraw": True},
                                "transition": {"duration": 0},
                                "mode": "immediate",
                            },
                        ],
                    }
                    for name in frame_names
                ],
            }
        ],
    )
    fig.update_geos(
        scope="usa",
        projection_type="albers usa",
        bgcolor="rgba(0,0,0,0)",
        showland=True,
        landcolor=BACKGROUND,
        showlakes=True,
        lakecolor=BACKGROUND,
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Public Sans, sans-serif", "color": OBSERVED_COLOR},
        margin={"l": 0, "r": 0, "t": 12, "b": 110},
        height=620,
        hoverlabel={
            "bgcolor": "#ECE7DD",
            "bordercolor": GRID_COLOR,
            "font": {"family": "Public Sans, sans-serif", "color": OBSERVED_COLOR},
        },
    )
    return fig


def render_where_flu(admissions, weekly, latest, previous, state):
    st.header("1. Where is flu right now?")
    metric = st.radio(
        "Map view",
        ("Admissions per 100,000", "Change from last week (%)"),
        horizontal=True,
        key="map_metric",
    )
    if latest is None:
        st.info("Run `python get_flu_data.py` to prepare state flu data.")
    else:
        current_year = season_start_year(latest)
        season_dates = [
            day for day in sorted(weekly)
            if season_start_year(day) == current_year and day <= latest
        ]
        if not season_dates:
            season_dates = [latest]
        selected_date = st.select_slider(
            "Week ending",
            options=season_dates,
            value=season_dates[-1],
            format_func=lambda day: day.isoformat(),
            key="map_week",
        )
        selected_rows = weekly.get(selected_date, {})
        ranked = sorted(
            (
                (name, value_or_none(row, "weekly_rate"))
                for name, row in selected_rows.items()
            ),
            key=lambda item: item[1] if item[1] is not None else -1,
            reverse=True,
        )
        ranked = [(name, rate) for name, rate in ranked if rate is not None]
        if ranked:
            top_three = ", ".join(
                f"{name} ({rate:.1f})" for name, rate in ranked[:3]
            )
            st.subheader(
                f"Highest rates for the week ending {selected_date}: "
                f"{top_three} per 100,000"
            )
        else:
            st.subheader(f"State rates are not available for {selected_date}.")
        fig = map_figure(
            weekly,
            season_dates,
            "change" if metric.startswith("Change") else "rate",
            state,
            selected_date,
        )
        if fig is None:
            st.info("No state values are available to draw this map.")
        else:
            st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
        st.caption(
            f"Showing the week ending {selected_date}. The red outline marks {state}."
        )
    st.write(
        "Darker red means a higher hospitalization rate. In change mode, warmer colors show increases and dark colors show decreases."
        if metric.startswith("Change")
        else "The map shows reported new flu hospital admissions for every 100,000 people; unavailable values are left blank."
    )


def render_compare(admissions, weekly, latest, state):
    st.header("2. How does your state compare?")
    latest_rows = weekly.get(latest, {}) if latest else {}
    ranking = sorted(
        (
            (name, value_or_none(row, "weekly_rate"), value_or_none(row, "value"))
            for name, row in latest_rows.items()
            if value_or_none(row, "weekly_rate") is not None
        ),
        key=lambda row: row[1],
        reverse=True,
    )
    if not ranking or latest is None:
        st.info("No state rates are available for the latest week.")
        return
    season_dates = [
        day for day in sorted(weekly)
        if season_start_year(day) == season_start_year(latest) and day <= latest
    ]

    def top_rows(day):
        rows = [
            (name, value_or_none(row, "weekly_rate"), value_or_none(row, "value"))
            for name, row in weekly.get(day, {}).items()
            if value_or_none(row, "weekly_rate") is not None
        ]
        return sorted(rows, key=lambda row: row[1], reverse=True)[:10]

    top_three = ", ".join(f"{name} ({rate:.2f})" for name, rate, _ in ranking[:3])
    st.subheader(f"Latest rates are highest in {top_three} per 100,000.")
    latest_total = national_total(admissions, latest)
    st.caption(
        f"National admissions for the week ending {latest}: {format_count(latest_total)}."
    )
    colors = [
        FORECAST_COLOR if name == state else OBSERVED_COLOR
        for name, _, _ in top_rows(latest)
    ]
    fig = go.Figure(
        go.Bar(
            x=[rate for _, rate, _ in top_rows(latest)],
            y=[name for name, _, _ in top_rows(latest)],
            orientation="h",
            marker_color=colors,
            customdata=[[format_count(count)] for _, _, count in top_rows(latest)],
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
        updatemenus=[
            {
                "type": "buttons",
                "showactive": False,
                "x": 0,
                "y": -0.08,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 700, "redraw": True},
                                "transition": {"duration": 400},
                                "fromcurrent": False,
                            },
                        ],
                    }
                ],
            }
        ],
    )
    for day in season_dates:
        frame_rows = top_rows(day)
        fig.frames += (
            go.Frame(
                name=day.isoformat(),
                data=[
                    go.Bar(
                        x=[rate for _, rate, _ in frame_rows],
                        y=[name for name, _, _ in frame_rows],
                        marker_color=[
                            FORECAST_COLOR if name == state else OBSERVED_COLOR
                            for name, _, _ in frame_rows
                        ],
                        customdata=[
                            [format_count(count)] for _, _, count in frame_rows
                        ],
                    )
                ],
            ),
        )
    update_plot_layout(fig, height=430)
    st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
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
        "The bars race through every reported week in the current season; the selected state is highlighted. Rates adjust for population, and missing state values are not counted as zero."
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
    past_colors = (OBSERVED_COLOR, SECONDARY_COLOR, "#8E99A6", "#B9A99A")
    past_dashes = ("solid", "dash", "dot", "dashdot")
    for past_index, start_year in enumerate(PAST_SEASONS):
        if start_year >= current_year:
            continue
        series = state_season_series(admissions, state, start_year)
        if not series:
            continue
        text = [""] * len(series)
        valid_indices = [
            index for index, (_, value) in enumerate(series) if value is not None
        ]
        if valid_indices:
            text[valid_indices[-1]] = season_label(start_year)
        fig.add_trace(
            go.Scatter(
                x=[week for week, _ in series],
                y=[value for _, value in series],
                text=text,
                mode="lines+text",
                name=season_label(start_year),
                line={
                    "color": past_colors[past_index],
                    "width": 1.5,
                    "dash": past_dashes[past_index],
                },
                textfont={"color": past_colors[past_index], "size": 11},
                textposition="middle right",
                cliponaxis=False,
                connectgaps=False,
                hovertemplate=(
                    f"{season_label(start_year)}<br>Week %{{x}}: %{{y:,.0f}}"
                    " admissions<extra></extra>"
                ),
            )
        )

    visible_states = compare_states or [state]
    line_dashes = ("solid", "dash", "dot")
    compare_colors = (OBSERVED_COLOR, SECONDARY_COLOR)
    current_series = [
        state_season_series(admissions, compare_state, current_year)
        for compare_state in visible_states[:3]
    ]
    past_trace_count = len(fig.data)
    for index, compare_state in enumerate(visible_states[:3]):
        initial_series = [
            (week, value) for week, value in current_series[index] if week <= 1
        ]
        color = (
            FORECAST_COLOR
            if compare_state == state
            else compare_colors[index % len(compare_colors)]
        )
        initial_text = [""] * len(initial_series)
        initial_valid_indices = [
            point_index
            for point_index, (_, value) in enumerate(initial_series)
            if value is not None
        ]
        if initial_valid_indices:
            initial_text[initial_valid_indices[-1]] = compare_state
        fig.add_trace(
            go.Scatter(
                x=[week for week, _ in initial_series],
                y=[value for _, value in initial_series],
                text=initial_text,
                mode="lines+markers+text" if compare_state == state else "lines+text",
                name=f"{compare_state} ({season_label(current_year)})",
                line={
                    "color": color,
                    "width": 4 if compare_state == state else 2,
                    "dash": line_dashes[index],
                },
                textfont={"color": color, "size": 11},
                textposition="middle right",
                cliponaxis=False,
                connectgaps=False,
                hovertemplate=(
                    f"{compare_state}<br>Week %{{x}}: %{{y:,.0f}}"
                    " admissions<extra></extra>"
                ),
            )
        )
    max_week = max(
        (week for series in current_series for week, _ in series),
        default=0,
    )

    def animated_current_trace(series, week, label):
        points = [(x, y) for x, y in series if x <= week]
        text = [""] * len(points)
        valid_indices = [
            point_index for point_index, (_, value) in enumerate(points)
            if value is not None
        ]
        if valid_indices:
            text[valid_indices[-1]] = label
        return go.Scatter(
            x=[x for x, _ in points],
            y=[y for _, y in points],
            text=text,
        )

    fig.frames = [
        go.Frame(
            name=str(week),
            data=[
                animated_current_trace(
                    series, week, visible_states[series_index]
                )
                for series_index, series in enumerate(current_series)
            ],
            traces=list(
                range(past_trace_count, past_trace_count + len(current_series))
            ),
        )
        for week in range(1, max_week + 1)
    ]

    fig.update_layout(
        xaxis_title="Week of flu season (October through May)",
        yaxis_title="Weekly flu hospital admissions",
        xaxis={"range": [0, 36]},
        hovermode="x unified",
        updatemenus=[
            {
                "type": "buttons",
                "showactive": False,
                "x": 0,
                "y": -0.08,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 280, "redraw": False},
                                "transition": {"duration": 180},
                                "fromcurrent": False,
                            },
                        ],
                    }
                ],
            }
        ],
    )
    update_plot_layout(fig, height=460)
    st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
    st.write(
        "Past seasons are aligned by week, with distinct muted colors and line patterns. The current season is red; season labels appear at each line's endpoint. Compare mode adds up to two states."
    )


def make_forecast_figure(history, forecasts):
    fig = go.Figure()
    observed = sorted(
        (
            (parse_date(row["date"]), value_or_none(row, "value"))
            for row in history
            if row.get("date")
        ),
        key=lambda point: point[0],
    )[-12:]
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
                hovertemplate=(
                    "%{x|%b %-d, %Y}<br>Observed: %{y:,.0f} admissions"
                    "<extra></extra>"
                ),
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
        forecast_customdata = [
            [
                format_count(value_or_none(row, "forecast_value")),
                format_count(value_or_none(row, "lower_95")),
                format_count(value_or_none(row, "upper_95")),
                format_count(value_or_none(row, "lower_50")),
                format_count(value_or_none(row, "upper_50")),
            ]
            for row in sorted_forecasts
        ]
        fig.add_trace(
            go.Scatter(
                x=band_dates,
                y=forecast_points,
                mode="lines+markers",
                name="Forecast",
                line={"color": FORECAST_COLOR, "width": 3, "dash": "dash"},
                connectgaps=False,
                customdata=[["", "", "", "", ""], *forecast_customdata],
                hovertemplate=(
                    "%{x|%b %-d, %Y}<br>Forecast: %{customdata[0]} admissions"
                    "<br>95% range: %{customdata[1]} to %{customdata[2]} admissions"
                    "<br>50% range: %{customdata[3]} to %{customdata[4]} admissions"
                    "<extra></extra>"
                ),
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

    first_forecast = forecast_rows[0]
    first_value = value_or_none(first_forecast, "forecast_value")
    if first_value is not None:
        st.subheader(
            f"The model expects about {first_value:,.0f} admissions in {state} next week."
        )
    fig = make_forecast_figure(history, forecast_rows)
    st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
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


def matched_model_metrics(score_rows):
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
            result[model] = {
                "wis": sum(float(row["wis"]) for row in valid) / len(valid),
                "coverage_95": 100
                * sum(row["inside_95"].lower() == "true" for row in valid)
                / len(valid),
            }
    return result


def trust_season_rows(score_rows, model, state, season="2025-26"):
    return sorted(
        (
            row for row in score_rows.get(model, [])
            if row.get("season") == season
            and row.get("location_name") == state
            and row.get("horizon_week") == "1"
            and row.get("reporting_gap", "").lower() != "true"
            and value_or_none(row, "actual_value") is not None
            and value_or_none(row, "lower_95") is not None
            and value_or_none(row, "upper_95") is not None
        ),
        key=lambda row: parse_date(row["forecast_date"]),
    )


def trust_figure(backtest_rows, log_scale=False):
    fig = go.Figure()
    dates = [parse_date(row["forecast_date"]) for row in backtest_rows]
    actuals = [value_or_none(row, "actual_value") for row in backtest_rows]
    lower = [value_or_none(row, "lower_95") for row in backtest_rows]
    upper = [value_or_none(row, "upper_95") for row in backtest_rows]
    log_ticks = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)
    outside = [
        not low <= actual <= high
        for actual, low, high in zip(actuals, lower, upper)
    ]
    customdata = [
        [format_count(actual), format_count(low), format_count(high)]
        for actual, low, high in zip(actuals, lower, upper)
    ]
    outside_dates = [day for day, is_outside in zip(dates, outside) if is_outside]
    outside_values = [
        value for value, is_outside in zip(actuals, outside) if is_outside
    ]
    outside_customdata = [
        row for row, is_outside in zip(customdata, outside) if is_outside
    ]

    def outside_trace():
        return go.Scatter(
            x=outside_dates or [None],
            y=outside_values or [None],
            mode="markers",
            name="Outside the range",
            marker={
                "color": FORECAST_COLOR,
                "size": 9,
                "line": {"color": BACKGROUND, "width": 1},
            },
            customdata=outside_customdata or [[None, None, None]],
            showlegend=True,
            hovertemplate=(
                "%{x|%b %-d, %Y}<br>Actual: %{customdata[0]} admissions"
                "<br>Forecast 95% range: %{customdata[1]} to %{customdata[2]} admissions"
                "<extra></extra>"
            ),
        )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=upper,
            mode="lines",
            line={"width": 0},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=lower,
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(166,61,42,0.14)",
            name="95% forecast range",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=actuals,
            mode="lines+markers",
            name="Actual admissions",
            line={"color": OBSERVED_COLOR, "width": 2.7},
            customdata=customdata,
            showlegend=True,
            hovertemplate=(
                "%{x|%b %-d, %Y}<br>Actual: %{customdata[0]} admissions"
                "<br>Forecast 95% range: %{customdata[1]} to %{customdata[2]} admissions"
                "<extra></extra>"
            ),
        )
    )
    fig.add_trace(outside_trace())
    frames = []
    for end in range(1, len(backtest_rows) + 1):
        frames.append(
            go.Frame(
                name=str(end),
                data=[
                    go.Scatter(x=dates, y=upper),
                    go.Scatter(x=dates, y=lower),
                    go.Scatter(
                        x=dates[:end],
                        y=actuals[:end],
                        customdata=customdata[:end],
                    ),
                    outside_trace(),
                ],
                traces=[0, 1, 2, 3],
            )
        )
    fig.frames = frames
    fig.update_layout(
        xaxis_title="Week ending",
        yaxis_title="Weekly flu hospital admissions",
        hovermode="x",
        updatemenus=[
            {
                "type": "buttons",
                "showactive": False,
                "x": 0,
                "y": -0.08,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 180, "redraw": False},
                                "transition": {"duration": 120},
                                "fromcurrent": False,
                            },
                        ],
                    }
                ],
            }
        ],
    )
    update_plot_layout(fig, height=430)
    if log_scale:
        positive_values = [
            value
            for series in (actuals, lower, upper)
            for value in series
            if value is not None and value > 0
        ]
        tick_values = [
            tick
            for tick in log_ticks
            if positive_values and min(positive_values) <= tick <= max(positive_values)
        ]
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(
            type="log",
            tickmode="array",
            tickvals=tick_values,
            ticktext=[f"{tick:,}" for tick in tick_values],
            showgrid=True,
            minor={"showgrid": False, "ticks": ""},
        )
    else:
        fig.update_yaxes(type="linear")
    return fig


def render_trust(model, reason, score_rows, score_error, state):
    st.header("5. How much can you trust this?")
    if score_error:
        show_data_error(score_error)
        return
    model_metrics = matched_model_metrics(score_rows)
    if not model_metrics:
        st.info("No matched backtest coverage results are available.")
        return

    backtest_rows = trust_season_rows(score_rows, model, state)
    if not backtest_rows:
        st.info(f"No last-season one-week-ahead backtest is available for {state}.")
        return
    covered = sum(
        value_or_none(row, "lower_95")
        <= value_or_none(row, "actual_value")
        <= value_or_none(row, "upper_95")
        for row in backtest_rows
    )
    st.markdown(
        f"### Last season, the real number landed inside our forecast range "
        f"{covered} of {len(backtest_rows)} weeks."
    )
    log_scale = st.checkbox("Log scale", key="trust_log_scale")
    st.plotly_chart(
        trust_figure(backtest_rows, log_scale=log_scale),
        config={"displayModeBar": False, "responsive": True},
    )
    chosen_metrics = model_metrics.get(model)
    if chosen_metrics is not None:
        st.write(
            f"The {model.title()} model is shown because it had the lowest "
            f"average WIS ({chosen_metrics['wis']:.2f}) across matched backtests."
        )
    st.write(
        "The dark line is the actual weekly count; the shaded band is the 95% range forecast one week ahead, and red dots mark weeks outside it."
    )
    with st.expander("Compare models", expanded=False):
        table_rows = [
            {
                "Model": name.title(),
                "Average WIS": f"{metrics['wis']:.2f}",
                "95% coverage": f"{metrics['coverage_95']:.1f}%",
            }
            for name, metrics in model_metrics.items()
        ]
        st.table(table_rows)


def render_hospital(admissions, state):
    st.header("6. What's happening in the hospital?")
    if not admissions:
        st.info("Run `python get_flu_data.py` to prepare weekly admissions.")
        return

    state_admissions = state_rows(admissions, state)[-12:]
    if not state_admissions:
        st.info(f"No admissions observations are available for {state}.")
        return
    weeks_to_show = st.slider(
        "Weeks to show",
        min_value=1,
        max_value=len(state_admissions),
        value=len(state_admissions),
        key="hospital_weeks",
    )
    state_admissions = state_admissions[-weeks_to_show:]
    dates = [parse_date(row["date"]) for row in state_admissions]
    admissions_values = [value_or_none(row, "value") for row in state_admissions]
    latest_admissions = next(
        (value for value in reversed(admissions_values) if value is not None),
        None,
    )
    st.subheader(
        f"{state}: {format_count(latest_admissions)} hospital admissions in the latest week."
    )

    fig = go.Figure(
        go.Scatter(
            x=dates,
            y=admissions_values,
            mode="lines+markers",
            name="Flu hospital admissions",
            line={"color": OBSERVED_COLOR, "width": 2.5},
            connectgaps=False,
            hovertemplate=(
                "%{x|%b %-d, %Y}<br>Hospital admissions: %{y:,.0f}"
                "<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(title_text="Week ending")
    fig.update_yaxes(title_text="New flu hospital admissions")
    update_plot_layout(fig, height=440)
    st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
    st.write(f"The chart shows hospital admissions across the last {len(dates)} available weeks.")
    st.caption(
        "ER visit counts are not publicly available in the data; the ER snapshot reports percentages only."
    )


def render_banner(state, trend):
    trend_word = {
        "rising": "rising",
        "falling": "falling",
        "steady": "steady",
    }.get(trend)
    if trend_word:
        message = f"Flu is {trend_word} in {state}"
    else:
        message = f"The recent flu trend is not available for {state}"
    st.markdown(
        f'<div class="top-banner"><span>{message}</span>'
        '<a href="#what-can-you-do">Find a flu shot</a></div>',
        unsafe_allow_html=True,
    )


@st.dialog(
    "Would you like to help keep people in your community safe from the flu?",
    dismissible=False,
)
def render_call_to_action_dialog(state, trend, trend_sentence):
    try:
        message = call_to_action(state, trend)
        health_link = load_state_links()[state]
    except (OSError, ValueError, KeyError) as error:
        show_data_error(error)
        message = f"Flu-shot information for {state} is not available right now."
        health_link = None
    st.write(f"{trend_sentence}\n\n{message.splitlines()[0]}")
    link_columns = st.columns(3)
    if health_link:
        link_columns[0].link_button(
            "State health department", health_link, width="stretch"
        )
    else:
        link_columns[0].write("State health department link unavailable")
    link_columns[1].link_button(
        "VaccineFinder.org", VACCINE_FINDER_URL, width="stretch"
    )
    link_columns[2].link_button("211", HELP_211_URL, width="stretch")
    st.caption("This site does not book appointments.")
    if st.button("Continue to the forecast", type="primary", width="stretch"):
        st.session_state["cta_dialog_seen"] = True
        st.rerun()


def render_community(state, trend, trend_sentence):
    st.header("8. What can you do?")
    st.write("Would you like to help keep people in your community safe from the flu?")
    try:
        message = call_to_action(state, trend)
        st.write(f"{trend_sentence}\n\n{message.splitlines()[0]}")
        links = load_state_links()
        link_columns = st.columns(3)
        link_columns[0].link_button(
            "State health department", links[state], width="stretch"
        )
        link_columns[1].link_button(
            "VaccineFinder.org", VACCINE_FINDER_URL, width="stretch"
        )
        link_columns[2].link_button("211", HELP_211_URL, width="stretch")
        st.write("This site does not book appointments.")
    except (OSError, ValueError, KeyError) as error:
        show_data_error(error)


def last_updated(path):
    if path is None or not path.exists():
        return "not available"
    suffix = path.stem.rsplit("_", 1)[-1]
    if len(suffix) == 10 and suffix[4:5] == "-":
        return suffix
    return f"{datetime.fromtimestamp(path.stat().st_mtime).date()} (local file)"


def render_about(admissions_path, er_path, breakdown_path, forecast_path):
    st.header("7. About the data")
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


def render_divider():
    st.markdown('<hr class="story-rule">', unsafe_allow_html=True)


def main():
    apply_style()
    st.title("Flu, week by week")
    st.write(
        "Explore flu hospital admissions, compare seasons, and see what the forecast says for your state."
    )
    entry = st.text_input(
        "Your state, two-letter abbreviation, or 5-digit ZIP code",
        value="",
        key="state_entry",
    )
    if not entry.strip():
        return
    try:
        state = resolve_state(entry)
    except (TypeError, ValueError) as error:
        st.error(str(error))
        return

    try:
        admissions_path, admissions = cached_admissions()
        admissions_error = None
    except (OSError, ValueError, KeyError) as error:
        admissions_path, admissions = None, []
        admissions_error = error

    try:
        er_path, _ = cached_er_visits()
    except (OSError, ValueError, KeyError) as error:
        er_path = None
        er_path_error = error
    else:
        er_path_error = None

    try:
        breakdown_path, _ = cached_breakdown()
    except (OSError, ValueError, KeyError) as error:
        breakdown_path = None
        breakdown_error = error
    else:
        breakdown_error = None

    try:
        model, reason, score_rows = cached_model_choice()
        score_error = None
    except (OSError, ValueError, KeyError) as error:
        model, reason, score_rows = "", "", {}
        score_error = error

    forecast_path = None
    forecasts = []
    forecast_error = None
    if model:
        try:
            forecast_path, forecasts = cached_forecast(model)
        except (OSError, ValueError, KeyError) as error:
            forecast_error = error

    weekly, latest, previous = load_weekly_state_rows(admissions)
    state_history = state_rows(admissions, state)
    trend, trend_sentence = get_trend(state, state_history)
    render_banner(state, trend)
    if not st.session_state.get("cta_dialog_seen", False):
        st.session_state["cta_dialog_seen"] = True
        render_call_to_action_dialog(state, trend, trend_sentence)

    render_hero(admissions, weekly, latest, previous, state)
    st.caption(trend_sentence)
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

    render_divider()
    render_where_flu(admissions, weekly, latest, previous, state)
    if admissions_error:
        show_data_error(admissions_error)
    render_divider()
    render_compare(admissions, weekly, latest, state)
    render_divider()
    render_change_story(admissions, latest, state)
    render_divider()
    render_forecast(
        admissions,
        state,
        model,
        reason,
        forecast_path,
        forecasts,
        forecast_error or score_error,
    )
    render_divider()
    render_trust(model, reason, score_rows, score_error, state)
    render_divider()
    render_hospital(admissions, state)
    render_divider()
    render_about(admissions_path, er_path, breakdown_path, forecast_path)
    if er_path_error:
        show_data_error(er_path_error)
    if breakdown_error:
        show_data_error(breakdown_error)
    render_divider()
    st.markdown(
        '<div id="what-can-you-do" style="scroll-margin-top: 7rem;"></div>',
        unsafe_allow_html=True,
    )
    render_community(state, trend, trend_sentence)


if __name__ == "__main__":
    main()
