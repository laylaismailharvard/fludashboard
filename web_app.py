import csv
import io
import math
import statistics
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from call_to_action import (
    HELP_211_LABEL,
    HELP_211_URL,
    STATE_LINKS_PATH,
    VACCINE_FINDER_URL,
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
THEME = {
    "background": "#FAF9F7",
    "card": "#FFFFFF",
    "side_panel": "#F3F1EC",
    "border": "#E7E3DC",
    "grid": "#EFECE6",
    "ink": "#141414",
    "body": "#3A3A3A",
    "muted": "#6E6E6E",
    "accent": "#A4243B",
    "accent_soft": "#F6E6E9",
    "range_50": "#E7BAC3",
    "range_95": "#F4E1E5",
    "past_seasons": "#CFCAC2",
    "compare_2": "#3F6FD1",
    "compare_3": "#C98A2E",
    "map_low": "#F6E9EB",
}
PLOTLY_FONT = "Inter"

st.set_page_config(page_title="Flu, week by week", layout="wide")


def inject_css():
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
        :root {{
            --background: {THEME["background"]};
            --card: {THEME["card"]};
            --side-panel: {THEME["side_panel"]};
            --border: {THEME["border"]};
            --grid: {THEME["grid"]};
            --ink: {THEME["ink"]};
            --body: {THEME["body"]};
            --muted: {THEME["muted"]};
            --accent: {THEME["accent"]};
            --accent-soft: {THEME["accent_soft"]};
            --range-50: {THEME["range_50"]};
            --range-95: {THEME["range_95"]};
            --past-seasons: {THEME["past_seasons"]};
            --compare-2: {THEME["compare_2"]};
            --compare-3: {THEME["compare_3"]};
            --map-low: {THEME["map_low"]};
            --font-sans: "Inter", -apple-system, "Segoe UI", sans-serif;
        }}
        html, body, .stApp, .stApp * {{
            font-family: var(--font-sans);
            font-variant-numeric: tabular-nums;
        }}
        [data-testid="stIconMaterial"] {{
            font-family: "Material Symbols Rounded" !important;
            font-feature-settings: "liga";
            font-weight: normal;
        }}
        .stApp {{
            background: var(--background);
            color: var(--body);
            font-size: 18px;
            line-height: 1.65;
        }}
        [data-testid="stHeader"], [data-testid="stFooter"],
        [data-testid="stToolbar"], [data-testid="stHeaderActionElements"],
        #MainMenu {{
            display: none !important;
        }}
        .block-container, .stMainBlockContainer {{
            max-width: 1200px !important;
            padding: 0 40px 24px !important;
        }}
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {{
            gap: 0 !important;
            max-width: 1200px;
            width: 100%;
        }}
        [data-testid="stElementContainer"] {{
            margin: 0 !important;
        }}
        h1, h2, h3, p, li, label, button, input, textarea, select {{
            font-family: var(--font-sans) !important;
            font-variant-numeric: tabular-nums;
        }}
        .st-key-hero {{
            box-sizing: border-box;
            justify-content: center;
            min-height: calc(100dvh - 56px);
            padding: 40px 0;
        }}
        .hero-heading {{
            margin: 0 0 28px;
        }}
        .hero-eyebrow, .story-eyebrow, .closing-eyebrow {{
            color: var(--accent);
            font-size: 13px;
            font-weight: 600;
            letter-spacing: .1em;
            line-height: 1.4;
            margin: 0;
            text-transform: uppercase;
        }}
        .hero-heading h1 {{
            color: var(--ink);
            font-size: 48px;
            font-weight: 700;
            letter-spacing: -.02em;
            line-height: 1.15;
            margin: 16px 0 20px;
            max-width: 960px;
            padding: 0;
        }}
        .hero-dek, .story-dek {{
            color: var(--body);
            font-size: 18px;
            font-weight: 400;
            line-height: 1.65;
            margin: 0;
            max-width: 720px;
        }}
        .st-key-hero [data-testid="stWidgetLabel"] {{
            display: none;
        }}
        .st-key-hero [data-testid="stTextInputRootElement"] {{
            align-items: center;
            background: var(--card);
            border: 1px solid var(--border) !important;
            border-radius: 12px !important;
            box-shadow: 0 2px 14px rgba(0,0,0,0.04);
            box-sizing: border-box;
            height: 60px !important;
            max-width: 720px;
            transition: border-color .2s ease, box-shadow .2s ease;
        }}
        .st-key-hero [data-testid="stTextInputRootElement"]:focus-within {{
            border-color: var(--accent) !important;
            box-shadow: 0 0 0 4px var(--accent-soft);
        }}
        .st-key-hero [data-baseweb="base-input"] {{
            background: transparent !important;
            height: 100% !important;
        }}
        .st-key-hero input {{
            background: transparent !important;
            color: var(--ink);
            font-size: 18px !important;
            height: 100% !important;
            line-height: 1.4 !important;
            padding: 0 20px !important;
        }}
        .hero-stats {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 16px;
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            grid-template-rows: auto auto auto;
            margin: 36px 0 0;
            padding: 28px 32px;
        }}
        /* Each box shares the card's three rows (label / number / date), so a
           label that wraps to two lines pushes every number down together. */
        .hero-stat {{
            align-content: start;
            border-right: 1px solid var(--border);
            display: grid;
            grid-row: span 3;
            grid-template-rows: subgrid;
            min-width: 0;
            padding: 0 24px;
            row-gap: 0;
        }}
        .hero-stat:first-child {{
            padding-left: 0;
        }}
        .hero-stat:last-child {{
            border-right: 0;
            padding-right: 0;
        }}
        .hero-stat-label {{
            color: var(--muted);
            font-size: 13px;
            font-weight: 600;
            letter-spacing: .08em;
            line-height: 1.4;
            text-transform: uppercase;
        }}
        .hero-stat-value {{
            color: var(--ink);
            font-size: 40px;
            font-weight: 700;
            letter-spacing: -.02em;
            line-height: 1.15;
            margin-top: 10px;
        }}
        .hero-stat-change .hero-stat-value {{
            color: var(--accent);
        }}
        .hero-stat-date {{
            color: var(--muted);
            font-size: 14px;
            font-weight: 400;
            margin-top: 6px;
        }}
        .topbar-inner {{
            align-items: center;
            box-sizing: border-box;
            display: flex;
            height: 56px;
            justify-content: space-between;
            margin: auto;
            max-width: 1200px;
            padding: 0 32px;
            width: 100%;
        }}
        [data-testid="stLayoutWrapper"]:has(> .st-key-topbar),
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] > .st-key-topbar {{
            background: rgba(250,249,247,.92);
            backdrop-filter: blur(8px);
            border-bottom: 1px solid var(--border);
            box-sizing: border-box;
            margin-left: calc(50% - 50vw) !important;
            max-width: none !important;
            position: sticky;
            top: 0;
            width: 100vw !important;
            height: 56px !important;
            z-index: 50;
        }}
        .st-key-topbar {{
            background: transparent;
            border: 0;
            box-sizing: border-box;
            height: 56px !important;
            min-height: 56px !important;
            padding: 0 8px;
            position: static;
        }}
        .topbar-state {{
            color: var(--ink);
            font-size: 16px;
            line-height: 1.4;
        }}
        .topbar-state strong {{
            font-weight: 700;
        }}
        .topbar-change {{
            color: var(--accent);
            font-weight: 600;
        }}
        .topbar-brand {{
            color: var(--ink);
            font-size: 16px;
            font-weight: 700;
        }}
        .topbar-link {{
            background: var(--accent);
            border-radius: 999px;
            color: var(--card) !important;
            font-size: 14px;
            font-weight: 600;
            padding: 9px 18px;
            text-decoration: none !important;
            transition: transform .2s ease, box-shadow .2s ease;
        }}
        .topbar-link:hover {{
            box-shadow: 0 6px 18px rgba(164,36,59,.28);
            transform: translateY(-1px);
        }}
        .st-key-change-summary {{
            margin: 28px 0 0;
        }}
        .change-summary-heading {{
            color: var(--muted);
            font-size: 13px;
            font-weight: 600;
            letter-spacing: .08em;
            line-height: 1.4;
            margin: 0 0 12px;
            padding: 0;
            text-transform: uppercase;
        }}
        .change-summary-list {{
            display: grid;
            gap: 12px;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            list-style: none;
            margin: 0;
            padding: 0;
        }}
        .change-summary-list li {{
            background: rgba(255,255,255,.6);
            border: 1px solid var(--border);
            border-radius: 12px;
            color: var(--body);
            margin: 0;
            padding: 14px 18px;
        }}
        .change-summary-list li strong {{
            color: var(--ink);
            display: block;
            font-weight: 600;
        }}
        [class*="st-key-story-section-"] {{
            box-sizing: border-box;
            justify-content: center;
            margin: 0 auto;
            max-width: 1200px;
            min-height: calc(100dvh - 56px);
            padding: 24px 0;
        }}
        .story-header {{
            margin: 0 0 24px;
        }}
        .story-headline {{
            color: var(--ink);
            font-size: 32px;
            font-weight: 700;
            letter-spacing: -.015em;
            line-height: 1.25;
            margin: 12px 0 0;
            max-width: 1000px;
            padding: 0;
        }}
        .story-dek {{
            margin-top: 10px;
        }}
        [class*="st-key-chart-card-"] {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 16px;
            box-shadow: 0 2px 14px rgba(0,0,0,0.05);
            box-sizing: border-box;
            gap: 14px !important;
            padding: 28px 32px;
            transition: transform .35s ease, box-shadow .35s ease;
        }}
        [class*="st-key-chart-card-"]:hover {{
            box-shadow: 0 14px 40px rgba(20,20,20,0.08);
            transform: translateY(-3px);
        }}
        [class*="st-key-chart-card-"] > [data-testid="stElementContainer"] {{
            margin: 0 !important;
            padding: 0 !important;
        }}
        .chart-card-title {{
            color: var(--ink);
            font-size: 18px;
            font-weight: 600;
            line-height: 1.4;
            margin: 0 0 4px;
            padding: 0;
        }}
        .st-key-map-controls [data-testid="stWidgetLabel"] {{
            display: none;
        }}
        .st-key-map-controls [role="radiogroup"] {{
            gap: 8px;
        }}
        .st-key-map-controls [role="radiogroup"] label {{
            border: 1px solid var(--border);
            border-radius: 999px;
            color: var(--body);
            font-size: 14px;
            min-height: 32px;
            padding: 5px 12px;
        }}
        [data-testid="stPlotlyChart"] {{
            margin: 0;
            width: 100%;
        }}
        .st-key-compare-toggle {{
            margin-top: 16px;
        }}
        .st-key-trust-controls {{
            margin-top: 12px;
        }}
        .st-key-trust-controls label {{
            color: var(--muted);
            font-size: 14px;
        }}
        .stDownloadButton button {{
            background: transparent !important;
            border: 0 !important;
            color: var(--accent) !important;
            font-size: 14px !important;
            font-weight: 600 !important;
            justify-content: flex-start;
            min-height: 28px;
            padding: 0;
            text-decoration: underline;
        }}
        .plain-toggle [data-testid="stExpander"],
        .st-key-compare-toggle [data-testid="stExpander"] {{
            background: transparent !important;
            border: 0 !important;
            margin-top: 12px;
        }}
        .plain-toggle [data-testid="stExpander"] details,
        .st-key-compare-toggle [data-testid="stExpander"] details {{
            border: 0 !important;
            border-top: 1px solid var(--border) !important;
            border-radius: 0 !important;
        }}
        .plain-toggle [data-testid="stExpander"] summary,
        .st-key-compare-toggle [data-testid="stExpander"] summary {{
            border-radius: 0 !important;
            box-shadow: none !important;
            color: var(--body);
            font-size: 16px;
            font-weight: 600;
            min-height: 34px;
        }}
        .plain-toggle [data-testid="stExpander"] summary p,
        .st-key-compare-toggle [data-testid="stExpander"] summary p {{
            color: var(--body);
            font-size: 16px;
            font-weight: 600;
            margin: 0;
        }}
        .st-key-compare-toggle [data-testid="stExpander"] {{
            border-top: 1px solid var(--border) !important;
            border-radius: 0 !important;
        }}
        .st-key-story-section-07 {{
            margin-top: 0;
        }}
        .st-key-story-section-07 .st-key-data-footer {{
            margin: 64px 0 0 !important;
        }}
        .closing-block {{
            margin: 0 auto;
            max-width: 820px;
            text-align: center;
        }}
        .closing-headline {{
            font-size: 36px;
            font-weight: 700;
            letter-spacing: -.02em;
            line-height: 1.25;
            margin: 16px 0 0;
            padding: 0;
        }}
        .closing-headline {{
            color: var(--ink);
        }}
        .closing-message {{
            color: var(--body);
            font-size: 18px;
            line-height: 1.65;
            margin: 24px auto 32px;
            max-width: 760px;
            text-align: center;
        }}
        .closing-actions {{
            margin-top: 32px;
        }}
        .closing-actions a, .closing-actions button {{
            border-radius: 12px;
            font-size: 16px;
            font-weight: 600;
            height: 52px;
            min-height: 52px;
        }}
        .st-key-story-section-07 [data-testid="stLinkButton"] a {{
            background: var(--card);
            border: 1px solid var(--accent);
            color: var(--accent) !important;
        }}
        .st-key-story-section-07 [data-testid="stLinkButton"] a p {{
            color: inherit !important;
            margin: 0;
        }}
        .closing-note, .data-sources {{
            color: var(--muted);
            font-size: 14px;
            line-height: 1.6;
            margin: 20px 0 0;
        }}
        .closing-note {{
            text-align: center;
        }}
        .st-key-data-footer {{
            margin: 96px auto 48px;
            max-width: 1200px;
        }}
        .data-sources {{
            font-weight: 500;
            margin: 0 0 12px;
        }}
        .st-key-data-footer [data-testid="stExpander"] {{
            background: transparent !important;
            border: 0 !important;
            margin: 0;
        }}
        .st-key-data-footer [data-testid="stExpander"] details {{
            border: 0 !important;
            border-top: 1px solid var(--border) !important;
            border-radius: 0 !important;
        }}
        .st-key-data-footer [data-testid="stExpander"] summary {{
            border-radius: 0 !important;
            box-shadow: none !important;
            color: var(--muted);
            font-size: 14px;
            font-weight: 600;
            min-height: 34px;
        }}
        .st-key-data-footer [data-testid="stExpander"] summary p {{
            color: var(--muted);
            font-size: 14px;
            font-weight: 600;
            margin: 0;
        }}
        .st-key-data-footer [data-testid="stMarkdownContainer"] p.data-sources {{
            color: var(--muted);
            font-size: 14px;
            font-weight: 500;
            line-height: 1.6;
            margin: 0 0 12px;
            max-width: 1200px;
        }}
        .stAlert {{
            background: var(--side-panel) !important;
            border: 0 !important;
            border-radius: 12px !important;
            color: var(--body);
        }}
        /* ---------- One type scale for the whole page ----------
           48 display · 32 section · 18 titles + body · 16 controls · 14 notes · 13 labels.
           Selectors are strong enough to beat Streamlit's own markdown/widget styles. */
        .stApp [data-testid="stMarkdownContainer"] h1 {{
            color: var(--ink) !important;
            font-size: 48px !important;
            font-weight: 700 !important;
            line-height: 1.15 !important;
        }}
        .stApp [data-testid="stMarkdownContainer"] h2.story-headline,
        .stApp [data-testid="stMarkdownContainer"] h2.closing-headline {{
            color: var(--ink) !important;
            font-size: 32px !important;
            font-weight: 700 !important;
            line-height: 1.25 !important;
        }}
        .stApp [data-testid="stMarkdownContainer"] h2.change-summary-heading {{
            color: var(--muted) !important;
            font-size: 13px !important;
            font-weight: 600 !important;
            line-height: 1.4 !important;
        }}
        .stApp [data-testid="stMarkdownContainer"] .hero-dek,
        .stApp [data-testid="stMarkdownContainer"] .story-dek,
        .stApp [data-testid="stMarkdownContainer"] .closing-message {{
            font-size: 18px !important;
            line-height: 1.65 !important;
        }}
        .stApp [data-testid="stMarkdownContainer"] .change-summary-list li {{
            font-size: 16px !important;
            line-height: 1.5 !important;
        }}
        .hero-eyebrow, .story-eyebrow, .closing-eyebrow,
        .stApp [data-testid="stMarkdownContainer"] p.hero-eyebrow,
        .stApp [data-testid="stMarkdownContainer"] p.story-eyebrow,
        .stApp [data-testid="stMarkdownContainer"] p.closing-eyebrow {{
            font-size: 13px !important;
            font-weight: 600 !important;
            letter-spacing: .1em !important;
        }}
        /* Controls: radio, multiselect, checkbox, expanders, tables, buttons */
        .stApp [data-testid="stWidgetLabel"] p,
        .stApp [data-testid="stRadio"] label p,
        .stApp [data-testid="stCheckbox"] label p,
        .stApp [data-baseweb="select"] *,
        .stApp [data-testid="stExpander"] summary p,
        .stApp [data-testid="stLinkButton"] p,
        .stApp [data-testid="stBaseButton-primary"] p,
        .stApp [data-testid="stBaseButton-secondary"] p,
        .stApp .stDownloadButton button p {{
            color: var(--body);
            font-size: 16px !important;
            font-weight: 500 !important;
            line-height: 1.4 !important;
        }}
        .stApp [data-testid="stWidgetLabel"] p,
        .stApp [data-testid="stCheckbox"] label p {{
            color: var(--muted) !important;
            font-size: 14px !important;
        }}
        .stApp [data-testid="stTable"] th,
        .stApp [data-testid="stTable"] td,
        .stApp .st-key-data-footer [data-testid="stMarkdownContainer"] p,
        .stApp .st-key-data-footer [data-testid="stMarkdownContainer"] li,
        .stApp .stAlert p {{
            color: var(--body) !important;
            font-size: 16px !important;
            line-height: 1.6 !important;
        }}
        .stApp [data-testid="stCaptionContainer"],
        .stApp [data-testid="stCaptionContainer"] p,
        .stApp .st-key-data-footer [data-testid="stMarkdownContainer"] p.data-sources {{
            color: var(--muted) !important;
            font-size: 14px !important;
            line-height: 1.6 !important;
        }}

        /* ---------- Motion ---------- */
        @keyframes rise {{
            from {{ opacity: 0; transform: translateY(28px); }}
            to {{ opacity: 1; transform: none; }}
        }}
        @keyframes drift-a {{
            0%, 100% {{ transform: translate(0, 0) scale(1); }}
            50% {{ transform: translate(6vw, 8vh) scale(1.12); }}
        }}
        @keyframes drift-b {{
            0%, 100% {{ transform: translate(0, 0) scale(1); }}
            50% {{ transform: translate(-7vw, -6vh) scale(.9); }}
        }}
        @keyframes bob {{
            0%, 100% {{ transform: translateY(0); }}
            50% {{ transform: translateY(-10px); }}
        }}
        .ambient {{
            inset: 0;
            overflow: hidden;
            pointer-events: none;
            position: fixed;
            z-index: 0;
        }}
        .ambient span {{
            border-radius: 50%;
            filter: blur(60px);
            opacity: .55;
            position: absolute;
        }}
        .ambient .a1 {{
            animation: drift-a 26s ease-in-out infinite;
            background: var(--range-95);
            height: 46vmax; left: -12vmax; top: -10vmax; width: 46vmax;
        }}
        .ambient .a2 {{
            animation: drift-b 32s ease-in-out infinite;
            background: #E4EAF6;
            bottom: -16vmax; height: 50vmax; right: -14vmax; width: 50vmax;
        }}
        .ambient .a3 {{
            animation: drift-a 38s ease-in-out infinite reverse;
            background: #F3E7D3;
            height: 26vmax; left: 55%; top: 35%; width: 26vmax;
        }}
        /* little floating dots that drift through the page */
        .ambient i {{
            animation: bob 7s ease-in-out infinite;
            background: var(--accent);
            border-radius: 50%;
            opacity: .14;
            position: absolute;
        }}
        .ambient i:nth-of-type(1) {{ height: 10px; left: 8%; top: 22%; width: 10px; }}
        .ambient i:nth-of-type(2) {{ animation-delay: -2s; height: 6px; left: 88%; top: 18%; width: 6px; }}
        .ambient i:nth-of-type(3) {{ animation-delay: -4s; height: 14px; left: 92%; top: 64%; width: 14px; opacity: .1; }}
        .ambient i:nth-of-type(4) {{ animation-delay: -1s; background: var(--compare-2); height: 8px; left: 4%; top: 74%; width: 8px; }}
        .ambient i:nth-of-type(5) {{ animation-delay: -5s; background: var(--compare-3); height: 7px; left: 48%; top: 90%; width: 7px; }}
        .stMain, [data-testid="stMainBlockContainer"] {{
            position: relative;
            z-index: 1;
        }}
        .stApp {{
            background: var(--background);
        }}
        .stMain {{
            background: transparent !important;
            scroll-behavior: smooth;
            scroll-padding-top: 56px;
            scroll-snap-type: y proximity;
        }}
        .st-key-hero, [class*="st-key-story-section-"] {{
            scroll-snap-align: start;
        }}
        /* First screen: pieces float in one after another */
        .hero-eyebrow {{ animation: rise .8s cubic-bezier(.2,.7,.2,1) both; }}
        .hero-heading h1 {{ animation: rise .8s .08s cubic-bezier(.2,.7,.2,1) both; }}
        .hero-dek {{ animation: rise .8s .16s cubic-bezier(.2,.7,.2,1) both; }}
        .st-key-hero [data-testid="stTextInput"] {{ animation: rise .8s .24s cubic-bezier(.2,.7,.2,1) both; }}
        .hero-stat {{ animation: rise .8s cubic-bezier(.2,.7,.2,1) both; }}
        .hero-stat:nth-child(1) {{ animation-delay: .05s; }}
        .hero-stat:nth-child(2) {{ animation-delay: .15s; }}
        .hero-stat:nth-child(3) {{ animation-delay: .25s; }}
        .change-summary-list li {{ animation: rise .8s cubic-bezier(.2,.7,.2,1) both; }}
        .change-summary-list li:nth-child(1) {{ animation-delay: .35s; }}
        .change-summary-list li:nth-child(2) {{ animation-delay: .45s; }}
        .change-summary-list li:nth-child(3) {{ animation-delay: .55s; }}
        .hero-stats, .change-summary-list li {{
            transition: transform .3s ease, box-shadow .3s ease;
        }}
        .hero-stats:hover {{
            box-shadow: 0 14px 40px rgba(20,20,20,0.07);
            transform: translateY(-2px);
        }}
        /* Later screens: header and chart card float up as they scroll in */
        @supports (animation-timeline: view()) {{
            .story-header, [class*="st-key-chart-card-"], .closing-block,
            .st-key-closing-actions {{
                animation: rise linear both;
                animation-range: entry 0% entry 70%;
                animation-timeline: view();
            }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            *, *::before, *::after {{
                animation: none !important;
                scroll-behavior: auto !important;
                transition: none !important;
            }}
        }}
        @media (max-width: 800px) {{
            .block-container, .stMainBlockContainer {{
                padding-left: 20px !important;
                padding-right: 20px !important;
            }}
            .stApp [data-testid="stMarkdownContainer"] h1 {{
                font-size: 36px !important;
            }}
            .stApp [data-testid="stMarkdownContainer"] h2.story-headline,
            .stApp [data-testid="stMarkdownContainer"] h2.closing-headline {{
                font-size: 26px !important;
            }}
            .hero-stat {{
                padding: 0 12px;
            }}
            .hero-stat-value {{
                font-size: 32px;
            }}
        }}
        @media (max-width: 650px) {{
            .change-summary-list {{
                grid-template-columns: 1fr;
            }}
            .hero-stat {{
                display: block;
            }}
            .hero-stats {{
                grid-template-columns: 1fr;
                grid-template-rows: none;
                gap: 16px;
            }}
            .hero-stat, .hero-stat:first-child, .hero-stat:last-child {{
                border-right: 0;
                border-bottom: 1px solid var(--border);
                padding: 0 0 16px;
            }}
            .hero-stat:last-child {{
                border-bottom: 0;
                padding-bottom: 0;
            }}
            .topbar-state {{
                font-size: 12px;
            }}
            .topbar-link {{
                font-size: 12px;
                padding: 8px 10px;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def cached_admissions():
    return load_admissions()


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


def ordinal_rank(rank):
    suffix = "th" if 10 <= rank % 100 <= 20 else {
        1: "st",
        2: "nd",
        3: "rd",
    }.get(rank % 10, "th")
    return f"{rank}{suffix}"


def show_data_error(error):
    st.info(str(error))


def render_story_header(number, question, headline, dek):
    st.markdown(
        f'<header class="story-header" id="section-{number:02d}">'
        f'<p class="story-eyebrow">{number:02d} · {escape(question.upper())}</p>'
        f'<h2 class="story-headline">{escape(headline)}</h2>'
        f'<p class="story-dek">{escape(dek)}</p>'
        "</header>",
        unsafe_allow_html=True,
    )


def render_story_section(
    number,
    question,
    headline,
    dek,
    chart_title,
    draw_chart,
    after_chart=None,
):
    section_key = f"story-section-{number:02d}"
    card_key = f"chart-card-{number:02d}"
    with st.container(key=section_key):
        render_story_header(number, question, headline, dek)
        with st.container(key=card_key):
            st.markdown(
                f'<div class="chart-card-title">{escape(chart_title)}</div>',
                unsafe_allow_html=True,
            )
            draw_chart()
        if after_chart is not None:
            after_chart()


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


SMALL_COUNT = 20


def place_name(state):
    return "Washington, D.C." if state == "District of Columbia" else state


def week_label(day):
    return f"the week ending {day:%b} {day.day}"


def describe_change(earlier, current):
    """Week-over-week change as (arrow, text). Small counts get a plain count,
    because a jump like 5 -> 16 reads as a misleading "+220%"."""
    if earlier is None or current is None:
        return "", "Not reported"
    difference = current - earlier
    if difference == 0:
        return "→", "No change"
    arrow = "↑" if difference > 0 else "↓" if difference < 0 else "→"
    sign = "+" if difference > 0 else "−" if difference < 0 else ""
    if earlier < SMALL_COUNT:
        noun = "admission" if abs(difference) == 1 else "admissions"
        return arrow, f"{sign}{abs(difference):,.0f} {noun}"
    return arrow, f"{sign}{abs(difference) / earlier * 100:.0f}%"


def render_hero(admissions, weekly, latest, previous, state):
    current_rows = weekly.get(latest, {}) if latest else {}
    state_row = current_rows.get(state)
    state_value = value_or_none(state_row, "value") if state_row else None
    national_value = national_total(admissions, latest) if latest else None
    previous_row = weekly.get(previous, {}).get(state) if previous else None
    previous_value = (
        value_or_none(previous_row, "value") if previous_row else None
    )
    arrow, change_text = describe_change(previous_value, state_value)
    change_note = None
    if change_text.endswith(("admission", "admissions")):
        change_text, unit = change_text.split(" ", 1)
        change_note = f"{unit} vs. last week"
    change_text = f"{arrow} {change_text}".strip()

    latest_label = latest.strftime("%b %-d") if latest else "not available"
    stats = (
        ("U.S. flu admissions this week", national_value, False),
        (f"{place_name(state)} flu admissions this week", state_value, False),
        (f"{place_name(state)} change from last week", change_text, True),
    )
    stat_html = []
    for label, value, is_change in stats:
        note = (change_note if is_change and change_note else f"Week ending {latest_label}")
        display_value = (
            value if is_change else format_count(value) if value is not None else "Not reported"
        )
        class_name = "hero-stat hero-stat-change" if is_change else "hero-stat"
        stat_html.append(
            f'<article class="{class_name}">'
            f'<div class="hero-stat-label">{escape(label)}</div>'
            f'<div class="hero-stat-value">{escape(str(display_value))}</div>'
            f'<div class="hero-stat-date">{escape(note)}</div>'
            "</article>"
        )

    st.markdown(
        '<div class="hero-stats" aria-label="Weekly flu statistics">'
        + "".join(stat_html)
        + "</div>",
        unsafe_allow_html=True,
    )


def short_change(earlier, current):
    if earlier is None or current is None:
        return "not reported"
    _, change = describe_change(earlier, current)
    return f"{earlier:,.0f} → {current:,.0f} ({change.replace('No change', 'no change')})"


def render_changed_box(state, admissions, weekly, latest, previous):
    with st.container(key="change-summary"):
        heading = '<h2 class="change-summary-heading">Weekly admissions: last week → this week</h2>'
        if latest is None or previous is None:
            st.markdown(
                heading + '<p class="hero-dek">Not enough data to compare weeks.</p>',
                unsafe_allow_html=True,
            )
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

        def state_value(rows, name):
            row = rows.get(name)
            return value_or_none(row, "value") if row else None

        bullets = []
        if increases:
            _, biggest_state, earlier, current = increases[0]
            bullets.append((f"Biggest rise: {biggest_state}", short_change(earlier, current)))
        bullets.append(
            (
                state,
                short_change(state_value(previous_rows, state), state_value(current_rows, state)),
            )
        )
        bullets.append(
            (
                "United States",
                short_change(
                    national_total(admissions, previous), national_total(admissions, latest)
                ),
            )
        )
        list_markup = "".join(
            f"<li><strong>{escape(label)}</strong>{escape(value)}</li>"
            for label, value in bullets
        )
        st.markdown(
            heading + f'<ul class="change-summary-list">{list_markup}</ul>',
            unsafe_allow_html=True,
        )


def color_with_alpha(color, alpha):
    channels = [int(color[index : index + 2], 16) for index in (1, 3, 5)]
    return f"rgba({channels[0]},{channels[1]},{channels[2]},{alpha})"


def style_fig(fig, height=340):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
        margin={"l": 48, "r": 16, "t": 16, "b": 40},
        height=height,
        showlegend=False,
        hoverlabel={
            "bgcolor": THEME["card"],
            "bordercolor": THEME["border"],
            "font": {"family": PLOTLY_FONT, "size": 13, "color": THEME["ink"]},
        },
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=THEME["border"],
        linewidth=1,
        showline=True,
        zeroline=False,
        tickfont={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
        title_font={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=THEME["grid"],
        gridwidth=1,
        zeroline=False,
        showline=False,
        tickformat=",",
        tickfont={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
        title_font={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
    )
    if fig.layout.yaxis.type != "log":
        fig.update_yaxes(rangemode="tozero")
    date_axis = any(
        isinstance(value, (date, datetime))
        for trace in fig.data
        for value in (trace.to_plotly_json().get("x") or [])
    )
    if date_axis:
        fig.update_xaxes(tickformat="%b %-d")
    return fig


def map_figure(weekly, dates, metric, chosen_state, selected_date):
    def values_for(day):
        date_index = dates.index(day)
        previous = dates[date_index - 1] if date_index else None
        current_rows = weekly.get(day, {})
        previous_rows = weekly.get(previous, {}) if previous else {}
        changes = changes_between_weeks(weekly, day, previous)
        rows = []
        for state, row in current_rows.items():
            rate = value_or_none(row, "weekly_rate")
            admissions = value_or_none(row, "value")
            earlier_row = previous_rows.get(state)
            earlier = value_or_none(earlier_row, "value") if earlier_row else None
            change = changes.get(state)
            if change is not None:
                # Cap the color so a few tiny-count states (4 -> 16 = +300%)
                # don't wash out everyone else; the hover keeps the real counts.
                change = max(-100, min(100, change))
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
                    "change_text": (
                        "not available"
                        if earlier is None or admissions is None
                        else short_change(earlier, admissions)
                    ),
                    "value": plotted_value,
                }
            )
        return rows

    def make_trace(day):
        map_rows = values_for(day)
        if not map_rows:
            return go.Choropleth(locations=[], z=[])
        colorscale = [
            [0, THEME["map_low"]],
            [1, THEME["accent"]],
        ]
        color_title = "Change vs.<br>last week" if metric == "change" else "Admissions<br>per 100,000"
        customdata = [
            [
                row["state"],
                day.strftime("%b %-d"),
                format_count(row["admissions"]),
                format_rate(row["rate"]),
                row["change_text"],
            ]
            for row in map_rows
        ]
        return go.Choropleth(
            locations=[row["code"] for row in map_rows],
            locationmode="USA-states",
            z=[row["value"] for row in map_rows],
            zmin=scale_min,
            zmax=scale_max,
            zmid=0 if metric == "change" else None,
            colorscale=colorscale,
            colorbar={
                "thickness": 12,
                "len": 0.55,
                "y": 0.5,
                "ticksuffix": "%" if metric == "change" else "",
                "title": {
                    "text": color_title,
                    "font": {
                        "family": PLOTLY_FONT,
                        "size": 13,
                        "color": THEME["muted"],
                    },
                },
                "tickfont": {
                    "family": PLOTLY_FONT,
                    "size": 13,
                    "color": THEME["muted"],
                },
            },
            marker={"line": {"color": THEME["background"], "width": 0.6}},
            customdata=customdata,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>Week ending %{customdata[1]}<br>"
                "Admissions: %{customdata[2]}<br>"
                "Rate: %{customdata[3]} per 100,000<br>"
                "Vs. last week: %{customdata[4]}<extra></extra>"
            ),
            name=color_title,
        )

    if not dates or not values_for(selected_date):
        return None

    all_values = [
        row["value"]
        for day in dates
        for row in values_for(day)
    ]
    if metric == "change":
        scale_max = min(100, max((abs(value) for value in all_values), default=1) or 1)
        scale_min = -scale_max
    else:
        scale_min = 0
        scale_max = max(all_values, default=1) or 1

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
                    [0, "rgba(0,0,0,0)"],
                    [1, "rgba(0,0,0,0)"],
                ],
                showscale=False,
                marker={"line": {"color": THEME["ink"], "width": 2}},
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
                "y": -0.24,
                "bgcolor": "rgba(0,0,0,0)",
                "font": {
                    "family": PLOTLY_FONT,
                    "size": 13,
                    "color": THEME["muted"],
                },
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {"duration": 700, "redraw": True},
                                "transition": {
                                    "duration": 600,
                                    "easing": "cubic-in-out",
                                },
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
                "currentvalue": {
                    "prefix": "Week ending ",
                    "font": {
                        "family": PLOTLY_FONT,
                        "size": 13,
                        "color": THEME["muted"],
                    },
                },
                "x": 0.14,
                "len": 0.84,
                "y": -0.24,
                "bgcolor": THEME["side_panel"],
                "bordercolor": THEME["border"],
                "font": {
                    "family": PLOTLY_FONT,
                    "size": 12,
                    "color": THEME["muted"],
                },
                "steps": [
                    {
                        "label": (
                            date.fromisoformat(name).strftime("%b ")
                            + str(date.fromisoformat(name).day)
                        ),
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
        landcolor=THEME["background"],
        showlakes=True,
        lakecolor=THEME["background"],
    )
    style_fig(fig, height=380)
    fig.update_layout(margin={"l": 24, "r": 24, "t": 8, "b": 96})
    return fig


def render_where_flu(weekly, latest, state):
    current_rows = weekly.get(latest, {}) if latest else {}
    ranked = sorted(
        (
            (name, value_or_none(row, "weekly_rate"))
            for name, row in current_rows.items()
        ),
        key=lambda item: item[1] if item[1] is not None else -1,
        reverse=True,
    )
    ranked = [(name, rate) for name, rate in ranked if rate is not None]
    state_row = current_rows.get(state)
    selected_rate = value_or_none(state_row, "weekly_rate") if state_row else None
    if ranked:
        headline = "Flu is highest in " + ", ".join(name for name, _ in ranked[:3]) + "."
    else:
        headline = "State rates are not available yet."
    dek = (
        f"{state}: {selected_rate:.1f} admissions per 100,000 people."
        if selected_rate is not None
        else f"No current rate for {state}."
    )
    with st.container(key="story-section-01"):
        render_story_header(
            1, "Where is flu right now?", headline, dek
        )
        with st.container(key="chart-card-01"):
            st.markdown('<div class="chart-card-title">Weekly flu rates by state</div>', unsafe_allow_html=True)
            if latest is None:
                st.info("No state data yet. Run `python get_flu_data.py`.")
            else:
                current_year = season_start_year(latest)
                season_dates = [
                    day
                    for day in sorted(weekly)
                    if season_start_year(day) == current_year and day <= latest
                ]
                if not season_dates:
                    season_dates = [latest]
                with st.container(key="map-controls"):
                    metric = st.radio(
                        "Map view",
                        ("Admissions per 100,000", "Change from last week (%)"),
                        horizontal=True,
                        label_visibility="collapsed",
                        key="map_metric",
                    )
                fig = map_figure(
                    weekly,
                    season_dates,
                    "change" if metric.startswith("Change") else "rate",
                    state,
                    latest,
                )
                if fig is None:
                    st.info("No map data yet.")
                else:
                    st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})


def render_compare(admissions, weekly, latest, state):
    latest_rows = weekly.get(latest, {}) if latest else {}
    all_rows = [
        (name, value_or_none(latest_rows.get(name, {}), "weekly_rate"), value_or_none(latest_rows.get(name, {}), "value"))
        for name in STATE_SET
    ]
    ranking = sorted(
        (row for row in all_rows if row[1] is not None),
        key=lambda row: (-row[1], row[0]),
    )
    missing_rows = sorted(
        (row for row in all_rows if row[1] is None),
        key=lambda row: row[0],
    )
    ordered_rows = [*ranking, *missing_rows]
    chosen_position = next(
        (index for index, row in enumerate(ranking, start=1) if row[0] == state),
        None,
    )
    chosen_row = next((row for row in all_rows if row[0] == state), None)
    chosen_rate = chosen_row[1] if chosen_row else None
    if chosen_rate is None or chosen_position is None:
        headline = f"No current rate for {state}."
    else:
        headline = (
            f"{state} ranks {ordinal_rank(chosen_position)} of {len(STATE_SET)}."
        )
    dek = "Admissions per 100,000 people, highest to lowest."
    with st.container(key="story-section-02"):
        render_story_header(
            2, "How does my state compare?", headline, dek
        )
        with st.container(key="chart-card-02"):
            st.markdown('<div class="chart-card-title">State admission rates</div>', unsafe_allow_html=True)
            if latest is None:
                st.info("No state rates yet.")
            else:
                top_three = ", ".join(name for name, _, _ in ranking[:3])
                latest_total = national_total(admissions, latest)
                state_codes = [CODE_BY_STATE[name] for name, _, _ in ordered_rows]
                fig = go.Figure(
                    go.Bar(
                        x=state_codes,
                        y=[rate for _, rate, _ in ordered_rows],
                        marker_color=[
                            THEME["accent"] if name == state else THEME["past_seasons"]
                            for name, _, _ in ordered_rows
                        ],
                        customdata=[
                            [name, format_rate(rate), format_count(count)]
                            for name, rate, count in ordered_rows
                        ],
                        hovertemplate=(
                            "<b>%{customdata[0]}</b><br>Rate: %{customdata[1]} per 100,000"
                            "<br>Admissions: %{customdata[2]}<extra></extra>"
                        ),
                    )
                )
                fig.update_layout(
                    showlegend=False,
                    xaxis={
                        "type": "category",
                        "categoryorder": "array",
                        "categoryarray": state_codes,
                        "tickmode": "array",
                        "tickvals": state_codes,
                        "ticktext": state_codes,
                        "tickfont": {"size": 9},
                        "showgrid": False,
                    },
                )
                max_rate = max((rate for _, rate, _ in ranking), default=1) or 1
                fig.update_xaxes(showgrid=False, zeroline=False, title_text="")
                fig.update_yaxes(
                    title_text="",
                    range=[0, max_rate * 1.1],
                    showgrid=True,
                    zeroline=False,
                )
                style_fig(fig)
                fig.update_xaxes(
                    tickangle=-90,
                    tickfont={
                        "family": PLOTLY_FONT,
                        "size": 9,
                        "color": THEME["muted"],
                    },
                )
                st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
                st.caption(
                    f"Highest: {top_three}. Hover over a bar to see its rate. "
                    f"National total: {format_count(latest_total)} admissions."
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
    place = place_name(state)
    if not current_valid:
        return f"No current-season data for {place}.", "Gray lines are past seasons, labeled by year."
    current_week, current_value = current_valid[-1]
    current_day = date(current_year, 10, 1) + timedelta(days=(current_week - 1) * 7)
    for row in state_rows(rows, state):
        day = parse_date(row["date"])
        if season_start_year(day) == current_year and week_of_season(day, current_year) == current_week:
            current_day = day
    past_values = []
    for start_year in PAST_SEASONS:
        if start_year >= current_year:
            continue
        match = dict(state_season_series(rows, state, start_year)).get(current_week)
        if match is not None:
            past_values.append(match)
    usual = statistics.median(past_values) if past_values else 0
    total = (
        f"{place} had {current_value:,.0f} flu admissions in {week_label(current_day)}"
    )
    if usual >= SMALL_COUNT:
        headline = (
            f"{place} has {current_value / usual:.1f}× its usual weekly flu admissions."
        )
        dek = (
            f"{current_value:,.0f} in {week_label(current_day)} vs. a typical "
            f"{usual:,.0f} that week in past seasons (gray)."
        )
    elif past_values:
        # Ratios of tiny counts (13 vs. 3 = "4.3×") overstate things; say the counts.
        headline = f"{total}, vs. a typical {usual:,.0f}."
        dek = "Typical = the same week in past seasons (gray)."
    else:
        headline = f"{total}."
        dek = "Gray lines are past seasons, labeled by year."
    return headline, dek


def seasonal_figure(rows, latest, state, compare_states):
    current_year = season_start_year(latest)
    latest_week = week_of_season(latest, current_year)
    fig = go.Figure()
    all_values = []

    past_years = [year for year in PAST_SEASONS if year < current_year]
    past_grays = ["#CFCAC2", "#B9B3AA", "#A29C93", "#8A847C"][-len(past_years):] if past_years else []
    label_values = []
    for start_year, gray in zip(past_years, past_grays):
        series = [
            (week, value)
            for week, value in state_season_series(rows, state, start_year)
            if week <= latest_week and value is not None
        ]
        if not series:
            continue
        weeks, values = zip(*series)
        all_values.extend(values)
        label_values.append((season_label(start_year), values[-1], THEME["muted"]))
        fig.add_trace(
            go.Scatter(
                x=weeks,
                y=values,
                mode="lines",
                name=season_label(start_year),
                line={"color": gray, "width": 1.5},
                showlegend=False,
                hovertemplate=(
                    f"{escape(season_label(start_year))}<br>"
                    "Week %{x}<br>Admissions: %{y:,.0f}<extra></extra>"
                ),
            )
        )

    selected_states = [state]
    selected_states.extend(
        name for name in compare_states if name != state and name not in selected_states
    )
    selected_states = selected_states[:3]
    line_colors = [THEME["accent"], THEME["compare_2"], THEME["compare_3"]]
    for selected_state, color in zip(selected_states, line_colors):
        series = [
            (week, value)
            for week, value in state_season_series(rows, selected_state, current_year)
            if week <= latest_week and value is not None
        ]
        if not series:
            continue
        weeks, values = zip(*series)
        all_values.extend(values)
        label_values.append((f"{selected_state} ({season_label(current_year)})", values[-1], color))
        fig.add_trace(
            go.Scatter(
                x=weeks,
                y=values,
                mode="lines",
                name=selected_state,
                line={"color": color, "width": 3},
                showlegend=False,
                hovertemplate=(
                    f"{escape(selected_state)}<br>"
                    "Week %{x}<br>Admissions: %{y:,.0f}<extra></extra>"
                ),
            )
        )

    label_values.sort(key=lambda item: item[1])
    max_data = max(all_values, default=1) or 1
    label_gap = max(max_data * 0.075, 1)
    previous_label_y = None
    max_label_y = max_data
    for label, value, color in label_values:
        label_y = value
        if previous_label_y is not None and label_y - previous_label_y < label_gap:
            label_y = previous_label_y + label_gap
        previous_label_y = label_y
        max_label_y = max(max_label_y, label_y)
        fig.add_trace(
            go.Scatter(
                x=[latest_week + 0.5],
                y=[label_y],
                mode="text",
                text=[label],
                textposition="middle right",
                textfont={"family": PLOTLY_FONT, "size": 13, "color": color},
                showlegend=False,
                hoverinfo="skip",
                cliponaxis=False,
            )
        )

    tick_weeks = list(range(1, latest_week + 1, 4))
    reference_start = date(current_year, 10, 1)
    fig.update_xaxes(
        range=[1, latest_week + 7],
        tickmode="array",
        tickvals=tick_weeks,
        ticktext=[
            (reference_start + timedelta(days=(week - 1) * 7)).strftime("%b %-d")
            for week in tick_weeks
        ],
    )
    fig.update_yaxes(range=[0, max(max_data, max_label_y) * 1.12])
    fig.update_layout(hovermode="closest")
    return style_fig(fig)


def render_change_story(admissions, latest, state):
    current_year = season_start_year(latest) if latest else date.today().year
    headline, dek = seasonal_headline(
        admissions, state, current_year
    )
    with st.container(key="story-section-03"):
        render_story_header(3, "Is this season unusual?", headline, dek)
        with st.container(key="chart-card-03"):
            st.markdown('<div class="chart-card-title">This season vs. past seasons</div>', unsafe_allow_html=True)
            if latest is None:
                st.info("No weekly data yet. Run `python get_flu_data.py`.")
            else:
                with st.container(key="season-controls"):
                    compare_states = st.multiselect(
                        "Compare up to 2 states",
                        options=STATE_OPTIONS,
                        max_selections=2,
                        key="compare_states",
                    )
                fig = seasonal_figure(admissions, latest, state, compare_states)
                st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})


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
        observed_text = [None] * len(observed)
        observed_text[-1] = "Observed admissions"
        fig.add_trace(
            go.Scatter(
                x=[day for day, _ in observed],
                y=[value for _, value in observed],
                mode="lines+markers+text",
                text=observed_text,
                textposition="top left",
                textfont={"family": PLOTLY_FONT, "size": 13, "color": THEME["ink"]},
                name="Observed admissions",
                showlegend=False,
                line={"color": THEME["ink"], "width": 2.5},
                hovertemplate=(
                    "%{x|%b %-d}<br>Observed: %{y:,.0f} admissions<extra></extra>"
                ),
            )
        )

    if anchor_date is not None and anchor_value is not None and sorted_forecasts:
        band_dates = [anchor_date, *forecast_dates]
        upper_ends = {}
        for lower_column, upper_column, label, color in (
            ("lower_95", "upper_95", "95% range", THEME["range_95"]),
            ("lower_50", "upper_50", "50% range", THEME["range_50"]),
        ):
            lower = [anchor_value] + [
                value_or_none(row, lower_column) for row in sorted_forecasts
            ]
            upper = [anchor_value] + [
                value_or_none(row, upper_column) for row in sorted_forecasts
            ]
            if any(value is None for value in lower + upper):
                continue
            upper_ends[label] = upper[-1]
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
                    fillcolor=color,
                    name=label,
                    showlegend=False,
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
        forecast_text = [None] * len(forecast_points)
        forecast_text[-1] = "Forecast"
        fig.add_trace(
            go.Scatter(
                x=band_dates,
                y=forecast_points,
                mode="lines+markers+text",
                text=forecast_text,
                textposition="middle right",
                textfont={"family": PLOTLY_FONT, "size": 13, "color": THEME["accent"]},
                name="Forecast",
                showlegend=False,
                line={"color": THEME["accent"], "width": 2.5, "dash": "dash"},
                connectgaps=False,
                customdata=[["", "", "", "", ""], *forecast_customdata],
                hovertemplate=(
                    "%{x|%b %-d}<br>Forecast: %{customdata[0]} admissions"
                    "<br>95% range: %{customdata[1]} to %{customdata[2]} admissions"
                    "<br>50% range: %{customdata[3]} to %{customdata[4]} admissions"
                    "<extra></extra>"
                ),
            )
        )
        for label, end_value in upper_ends.items():
            fig.add_trace(
                go.Scatter(
                    x=[forecast_dates[-1]],
                    y=[end_value],
                    mode="text",
                    text=[label],
                    textposition="middle right",
                    textfont={
                        "family": PLOTLY_FONT,
                        "size": 13,
                        "color": THEME["muted"],
                    },
                    showlegend=False,
                    hoverinfo="skip",
                    cliponaxis=False,
                )
            )
        if forecast_dates:
            fig.add_vrect(
                x0=anchor_date,
                x1=forecast_dates[-1],
                fillcolor=THEME["side_panel"],
                opacity=0.45,
                line_width=0,
                layer="below",
            )
            fig.add_annotation(
                x=forecast_dates[len(forecast_dates) // 2],
                y=1,
                yref="paper",
                text="Forecast",
                showarrow=False,
                yshift=-8,
                font={"family": PLOTLY_FONT, "size": 13, "color": THEME["muted"]},
            )
    fig.update_layout(hovermode="x unified", showlegend=False)
    if observed and forecast_dates:
        fig.update_xaxes(range=[observed[0][0], forecast_dates[-1] + timedelta(days=14)])
    return style_fig(fig)


def render_forecast(admissions, state, model, forecasts, forecast_error, note=None):
    forecast_rows = []
    if forecast_error or not forecasts:
        headline = f"No forecast for {state} right now."
    else:
        forecast_rows = sorted(
            (
                row
                for row in forecasts
                if row.get("location_name", "").strip() == state
            ),
            key=lambda row: int(row["horizon_week"]),
        )[:4]
        headline = f"No forecast for {state} right now."
    history = state_rows(admissions, state)
    range_note = ""
    if forecast_rows:
        first_forecast = forecast_rows[0]
        first_value = value_or_none(first_forecast, "forecast_value")
        lower = value_or_none(first_forecast, "lower_95")
        upper = value_or_none(first_forecast, "upper_95")
        if first_value is not None and lower is not None and upper is not None:
            forecast_day = parse_date(first_forecast["forecast_date"])
            observed = [
                (parse_date(row["date"]), value_or_none(row, "value"))
                for row in history
            ]
            observed = [(day, value) for day, value in observed if value is not None]
            comparison = ""
            if observed:
                last_day, last_value = observed[-1]
                if round(first_value) == round(last_value):
                    comparison = ", the same as this week"
                else:
                    word = "up" if first_value > last_value else "down"
                    comparison = f", {word} from {last_value:,.0f} this week"
            headline = (
                f"Next week (ending {forecast_day:%b} {forecast_day.day}): about "
                f"{first_value:,.0f} flu admissions{comparison}."
            )
            range_note = (
                f"Total for that week, not added on top of this week. Likely range: {lower:,.0f}–{upper:,.0f}. "
            )
            if comparison == ", the same as this week":
                range_note = (
                    "A weekly total, not added on top. The model's best guess is no change; "
                    f"it could land anywhere from {lower:,.0f} to {upper:,.0f}."
                )
    dek = range_note.strip() or "The dashed line is the forecast."

    def draw_forecast():
        if forecast_error:
            show_data_error(forecast_error)
            return
        if not forecast_rows:
            st.info(f"No forecast for {state}.")
            return
        fig = make_forecast_figure(history, forecast_rows)
        st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})

    def download_forecast():
        if note:
            st.caption(note)
        if not forecast_rows:
            return
        download_rows = [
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
            for row in history
        ]
        download_rows.extend(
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
            for row in forecast_rows
        )
        output = io.StringIO(newline="")
        columns = (
            "date", "location", "location_name", "type", "horizon_week",
            "admissions", "lower_50", "upper_50", "lower_95", "upper_95",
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
            type="tertiary",
        )

    render_story_section(
        4,
        "What happens next?",
        headline,
        dek,
        "Forecast and uncertainty",
        draw_forecast,
        after_chart=download_forecast,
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
            fillcolor=THEME["range_95"],
            name="Forecast 95% range",
            showlegend=True,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=actuals,
            mode="lines+markers",
            name="Actual admissions",
            line={"color": THEME["ink"], "width": 2.5},
            customdata=customdata,
            showlegend=True,
            hovertemplate=(
                "%{x|%b %-d}<br>Actual: %{customdata[0]} admissions"
                "<br>Forecast 95% range: %{customdata[1]} to %{customdata[2]} admissions"
                "<extra></extra>"
            ),
        )
    )
    if outside_dates:
        fig.add_trace(
            go.Scatter(
                x=outside_dates,
                y=outside_values,
                mode="markers",
                name="Outside the range",
                showlegend=True,
                marker={
                    "color": THEME["accent"],
                    "size": 8,
                    "line": {"color": THEME["card"], "width": 1},
                },
                customdata=outside_customdata,
                hovertemplate=(
                    "%{x|%b %-d}<br>Actual: %{customdata[0]} admissions"
                    "<br>Forecast 95% range: %{customdata[1]} to %{customdata[2]} admissions"
                    "<extra></extra>"
                ),
            )
        )
    fig.update_layout(hovermode="x unified")
    if log_scale:
        positive_values = [
            value
            for series in (actuals, lower, upper)
            for value in series
            if value is not None and value > 0
        ]
        y_range = (
            [
                math.log10(min(positive_values)) - 0.05,
                math.log10(max(positive_values) * 2) + 0.05,
            ]
            if positive_values
            else [0, 1]
        )
        tick_values = [
            tick
            for tick in log_ticks
            if positive_values and min(positive_values) <= tick <= max(positive_values)
        ]
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(
            type="log" if positive_values else "linear",
            range=y_range,
            tickmode="array",
            tickvals=tick_values,
            ticktext=[f"{tick:,}" for tick in tick_values],
            showgrid=True,
            minor={"showgrid": False, "ticks": ""},
        )
    else:
        y_max = max(
            (value for values in (actuals, lower, upper) for value in values if value is not None),
            default=1,
        ) or 1
        fig.update_yaxes(type="linear", range=[0, y_max * 1.2])
    fig.update_xaxes(range=[dates[0], dates[-1] + timedelta(days=10)])
    style_fig(fig, height=310)
    fig.update_layout(
        showlegend=True,
        legend={
            "orientation": "h",
            "x": 0,
            "y": 1.02,
            "yanchor": "bottom",
            "font": {"family": PLOTLY_FONT, "size": 13, "color": THEME["body"]},
            "bgcolor": "rgba(0,0,0,0)",
        },
        margin={"l": 48, "r": 16, "t": 40, "b": 40},
    )
    return fig


def render_trust(model, score_rows, score_error, state):
    model_metrics = matched_model_metrics(score_rows) if not score_error else {}
    backtest_rows = trust_season_rows(score_rows, model, state) if model_metrics else []
    covered = sum(
        value_or_none(row, "lower_95")
        <= value_or_none(row, "actual_value")
        <= value_or_none(row, "upper_95")
        for row in backtest_rows
    )
    if score_error or not model_metrics:
        headline = "Forecast accuracy data is not available."
    elif backtest_rows:
        headline = (
            f"Last season, {covered} of {len(backtest_rows)} weeks landed "
            "inside the forecast range."
        )
    else:
        headline = "Forecast accuracy varies week to week."
    dek = "Shading is what we predicted a week ahead; the line is what happened."

    def draw_trust():
        if score_error:
            show_data_error(score_error)
            return
        if not model_metrics:
            st.info("No past forecasts to compare.")
            return
        with st.container(key="trust-controls"):
            log_scale = st.checkbox("Log scale", key="trust_log_scale")
        if backtest_rows:
            fig = trust_figure(backtest_rows, log_scale=log_scale)
            st.plotly_chart(fig, config={"displayModeBar": False, "responsive": True})
        else:
            st.info(f"No past forecasts for {state}.")

    def compare_models():
        if not model_metrics:
            return
        with st.container(key="compare-toggle"):
            with st.expander("Compare models", expanded=False):
                st.caption(
                    "WIS (weighted interval score) measures forecast error. Lower is better."
                )
                st.table(
                    [
                        {
                            "Model": name.title(),
                            "Average WIS": f"{metrics['wis']:.2f}",
                            "95% coverage": f"{metrics['coverage_95']:.1f}%",
                        }
                        for name, metrics in model_metrics.items()
                    ]
                )

    render_story_section(
        5,
        "How well do forecasts match reality?",
        headline,
        dek,
        "Forecasts against actual admissions",
        draw_trust,
        after_chart=compare_models,
    )


def hospital_trend_sentence(state, rows):
    """Describe the weekly totals, never an amount added on top."""
    place = place_name(state)
    points = [
        (parse_date(row["date"]), value_or_none(row, "value"))
        for row in rows
    ]
    valid_indices = [
        index for index, (_, value) in enumerate(points) if value is not None
    ]
    if not valid_indices:
        return f"No hospital data for {place}."

    latest_index = valid_indices[-1]
    latest_day, latest_value = points[latest_index]
    when = week_label(latest_day)
    direction = None
    streak = 0
    start_value = latest_value
    for index in range(latest_index, 0, -1):
        earlier_date, earlier_value = points[index - 1]
        current_date, current_value = points[index]
        if (
            earlier_value is None
            or current_value is None
            or current_date - earlier_date != timedelta(days=7)
        ):
            break
        change = (current_value > earlier_value) - (current_value < earlier_value)
        if direction is None:
            direction = change
        elif change != direction:
            break
        streak += 1
        start_value = earlier_value

    if streak and direction == 0:
        return f"{place} had {latest_value:,.0f} flu admissions in {when}, the same as the week before."
    if streak == 1:
        verb = "rose" if direction > 0 else "fell"
        return (
            f"In {place}, weekly flu admissions {verb} from {start_value:,.0f} "
            f"to {latest_value:,.0f} in {when}."
        )
    if streak:
        verb = "risen" if direction > 0 else "fallen"
        return (
            f"In {place}, weekly flu admissions have {verb} {streak} weeks in a row, "
            f"from {start_value:,.0f} to {latest_value:,.0f} in {when}."
        )
    if len(valid_indices) > 1:
        previous_value = points[valid_indices[-2]][1]
        return (
            f"In {place}, weekly flu admissions went from {previous_value:,.0f} "
            f"to {latest_value:,.0f} in {when}."
        )
    return f"{place} had {latest_value:,.0f} flu admissions in {when}."


def render_hospital(admissions, state):
    state_admissions = state_rows(admissions, state)[-12:]
    headline = hospital_trend_sentence(state, state_admissions)
    dek = "Each point is the total number of people admitted with flu that week; last 12 weeks."

    def draw_hospital():
        if not state_admissions:
            st.info(f"No admissions data for {state}.")
            return
        dates = [parse_date(row["date"]) for row in state_admissions]
        values = [value_or_none(row, "value") for row in state_admissions]
        latest_index = next(
            (
                index
                for index in range(len(values) - 1, -1, -1)
                if values[index] is not None
            ),
            None,
        )
        if latest_index is None:
            st.info(f"No admissions data for {state}.")
            return
        labels = [None] * len(values)
        labels[latest_index] = f"{state} {format_count(values[latest_index])}"
        fig = go.Figure(
            go.Scatter(
                x=dates,
                y=values,
                mode="lines+markers+text",
                text=labels,
                textposition="top left",
                textfont={"family": PLOTLY_FONT, "color": THEME["ink"], "size": 13},
                name=f"{state} admissions",
                showlegend=False,
                line={"color": THEME["ink"], "width": 2.5},
                fill="tozeroy",
                fillcolor=THEME["accent_soft"],
                connectgaps=False,
                cliponaxis=False,
                hovertemplate=(
                    "%{x|%b %-d}<br>Hospital admissions: %{y:,.0f}<extra></extra>"
                ),
            )
        )
        fig.update_xaxes(
            title_text="Week ending",
            range=[dates[0], dates[-1]],
            tick0=dates[0],
            dtick=14 * 24 * 60 * 60 * 1000,
            tickformat="%b %-d",
        )
        fig.update_yaxes(title_text="", rangemode="tozero")
        st.plotly_chart(style_fig(fig), config={"displayModeBar": False, "responsive": True})

    render_story_section(
        6,
        "What is happening in hospitals?",
        headline,
        dek,
        "Flu hospital admissions per week",
        draw_hospital,
    )


def render_topbar(state, weekly, latest, previous):
    if state is None:
        st.markdown(
            '<div class="topbar-inner">'
            '<div class="topbar-brand">Flu, week by week</div>'
            "</div>",
            unsafe_allow_html=True,
        )
        return
    def week_value(day):
        row = weekly.get(day, {}).get(state) if day else None
        return value_or_none(row, "value") if row else None

    earlier, current = week_value(previous), week_value(latest)
    if earlier is None or current is None:
        status = "Flu trend is not available"
        change_html = ""
    else:
        direction = "rising" if current > earlier else "falling" if current < earlier else "steady"
        arrow, change = describe_change(earlier, current)
        status = f"Flu is {direction}"
        change_html = (
            "" if change == "No change"
            else f' <span class="topbar-change">{arrow} {escape(change)}</span>'
        )
    st.markdown(
        f'<div class="topbar-inner">'
        f'<div class="topbar-state"><strong>{escape(state)}</strong> · '
        f'{escape(status)}{change_html}</div>'
        '<a class="topbar-link" href="#section-07">Find a flu shot</a>'
        "</div>",
        unsafe_allow_html=True,
    )


TREND_LINES = {
    "rising": "Flu is rising in {state} — a flu shot protects you and those around you.",
    "steady": "Flu is holding steady in {state} — a flu shot protects you and those around you.",
    "falling": "Flu is easing in {state}, but a flu shot still protects you and those around you.",
}


def trend_line(state, trend):
    place = "Washington, D.C." if state == "District of Columbia" else state
    return TREND_LINES.get(trend, TREND_LINES["steady"]).format(state=place)


def render_community(state, trend, footer):
    with st.container(key="story-section-07"):
        st.markdown(
            '<div class="closing-block" id="section-07">'
            '<p class="closing-eyebrow">07 · WHAT CAN I DO?</p>'
            '<h2 class="closing-headline">Protect your community with a flu shot.</h2>'
            f'<p class="closing-message">{escape(trend_line(state, trend))}</p>'
            "</div>",
            unsafe_allow_html=True,
        )
        try:
            links = load_state_links()
            with st.container(key="closing-actions"):
                link_columns = st.columns(3, gap="small")
                link_columns[0].link_button(
                    "State health department",
                    links[state],
                    type="secondary",
                    width="stretch",
                )
                link_columns[1].link_button(
                    "VaccineFinder.org",
                    VACCINE_FINDER_URL,
                    type="secondary",
                    width="stretch",
                )
                link_columns[2].link_button(
                    HELP_211_LABEL,
                    HELP_211_URL,
                    type="secondary",
                    width="stretch",
                )
            st.markdown(
                '<p class="closing-note">This site does not book appointments.</p>',
                unsafe_allow_html=True,
            )
        except (OSError, ValueError, KeyError) as error:
            show_data_error(error)
        footer()


def last_updated(path):
    if path is None or not path.exists():
        return "not available"
    suffix = path.stem.rsplit("_", 1)[-1]
    if len(suffix) == 10 and suffix[4:5] == "-":
        return suffix
    return f"{datetime.fromtimestamp(path.stat().st_mtime).date()} (local file)"


def render_data_footer(admissions_path, breakdown_path, forecast_path):
    with st.container(key="data-footer"):
        st.markdown(
            '<p class="data-sources">Sources: CDC FluSight, CDC NHSN, project forecasts, '
            'state health departments, VaccineFinder.org.</p>',
            unsafe_allow_html=True,
        )
        with st.expander("Data notes and limitations", expanded=False):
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
                "Massachusetts, Minnesota, and West Virginia have no data for May–October 2024 (reporting was optional)."
            )


AMBIENT = (
    '<div class="ambient" aria-hidden="true">'
    '<span class="a1"></span><span class="a2"></span><span class="a3"></span>'
    "<i></i><i></i><i></i><i></i><i></i>"
    "</div>"
)


def main():
    inject_css()
    st.markdown(AMBIENT, unsafe_allow_html=True)
    topbar = st.container(key="topbar")
    try:
        admissions_path, admissions = cached_admissions()
        admissions_error = None
    except (OSError, ValueError, KeyError) as error:
        admissions_path, admissions = None, []
        admissions_error = error
    weekly, latest, previous = load_weekly_state_rows(admissions)
    national_value = national_total(admissions, latest) if latest else None
    national_date = latest.strftime("%b %-d") if latest else "the latest reported week"
    season = f"{season_start_year(latest)}–{str(season_start_year(latest) + 1)[-2:]}" if latest else "current"

    with st.container(key="hero"):
        headline = (
            f"In the week ending {national_date}, {national_value:,.0f} people "
            "in the U.S. were hospitalized with flu."
            if national_value is not None
            else "A week-by-week look at flu hospitalizations across the U.S."
        )
        st.markdown(
            '<div class="hero-heading">'
            f'<p class="hero-eyebrow">CS 1066 · CDC FLU HOSPITAL ADMISSIONS, {escape(season)} SEASON</p>'
            f'<h1>{escape(headline)}</h1>'
            '<p class="hero-dek">Enter your state or ZIP code to see where flu is heading.</p>'
            "</div>",
            unsafe_allow_html=True,
        )
        entry = st.text_input(
            "State or ZIP code",
            value="",
            placeholder="Enter a state or 5-digit ZIP code",
            key="state_entry",
            label_visibility="collapsed",
        )
        state = None
        if entry.strip():
            try:
                state = resolve_state(entry)
            except (TypeError, ValueError) as error:
                st.error(str(error))
        if state is not None:
            render_hero(admissions, weekly, latest, previous, state)
            if latest is None:
                show_data_error(
                    admissions_error
                    or FileNotFoundError("No state admission dates are available. Run `python get_flu_data.py`.")
                )
            elif admissions_error is None:
                render_changed_box(state, admissions, weekly, latest, previous)
            if admissions_error:
                show_data_error(admissions_error)

    with topbar:
        render_topbar(state, weekly, latest, previous)
    if state is None:
        return

    try:
        breakdown_path, _ = cached_breakdown()
        breakdown_error = None
    except (OSError, ValueError, KeyError) as error:
        breakdown_path = None
        breakdown_error = error

    try:
        model, _, score_rows = cached_model_choice()
        score_error = None
    except (OSError, ValueError, KeyError) as error:
        model, score_rows = "", {}
        score_error = error

    forecast_path = None
    forecasts = []
    forecast_error = None
    if model:
        try:
            forecast_path, forecasts = cached_forecast(model)
        except (OSError, ValueError, KeyError) as error:
            forecast_error = error

    forecast_note = None
    if forecasts and not forecast_error:
        origins = [
            parse_date(row["forecast_origin"])
            for row in forecasts
            if row.get("forecast_origin")
        ]
        newest_origin = max(origins) if origins else None
        if newest_origin is not None and date.today() - newest_origin > timedelta(weeks=3):
            forecast_note = (
                f"Latest forecast: {newest_origin}. Forecasts pause outside flu season."
            )

    state_history = state_rows(admissions, state)
    trend, _ = get_trend(state, state_history)
    if breakdown_error:
        show_data_error(breakdown_error)

    render_where_flu(weekly, latest, state)
    render_compare(admissions, weekly, latest, state)
    render_change_story(admissions, latest, state)
    render_forecast(
        admissions,
        state,
        model,
        forecasts,
        forecast_error or score_error,
        note=forecast_note,
    )
    render_trust(model, score_rows, score_error, state)
    render_hospital(admissions, state)
    render_community(
        state,
        trend,
        lambda: render_data_footer(admissions_path, breakdown_path, forecast_path),
    )


if __name__ == "__main__":
    main()
