# Flu Hospitalization Forecasting

## Summary

This project downloads public CDC FluSight weekly flu-hospital admission and emergency-department proportion data, plus CDC NHSN hospital data. It checks the source data, generates state-level forecasts, and backtests three models using weighted interval score (WIS) and interval coverage. A Streamlit and Plotly website presents trends, forecasts, uncertainty, and flu-shot resources. The project uses no API key and does not book appointments.

## Repo structure

- `.streamlit/` — Streamlit application configuration.
- `archive/` — Retired `clinic_finder.py`, `location_lookup.py`, their tests, `download_data.py`, `failed_links.csv`, and the unused Census ZIP; not used by the final project.
- `archive/data/` — Archived Census ZIP-code geography data.
- `data/` — Project data and generated outputs, organized into the subfolders below.
- `data/snapshots/` — Dated copies of public admissions, ER-proportion, and hospital-breakdown data.
- `data/forecasts/` — Dated baseline, improved, and calibrated forecast outputs.
- `data/scores/` — Forecast backtests, actual outcomes, interval coverage, and WIS results for each model.
- `data/charts/` — Saved dashboard and presentation charts.
- `journals/` — Course project journals; retained as project records and not used at runtime.
- `data/presentation_stats.md` — Generated summary of data coverage, trends, forecast scores, and limitations.
- `.gitignore` — Excludes local environments, Python bytecode, and macOS metadata.
- `baseline_forecast.py` — Builds persistence forecasts from the latest observed admissions.
- `calibrated_forecast.py` — Backtests calibrated intervals and produces current calibrated forecasts.
- `call_to_action.py` — Builds state-specific flu-shot guidance, including National 211 hotline information.
- `check_flu_data.py` — Validates admission snapshots and reports data-quality checks.
- `dashboard.py` — Runs the interactive terminal dashboard and shares data-loading helpers with the website.
- `get_er_visits.py` — Downloads CDC FluSight state-level ER visit proportions.
- `get_flu_data.py` — Downloads public weekly admissions and creates the admissions chart.
- `get_hospital_breakdown.py` — Downloads CDC NHSN hospital, age, and ICU data.
- `improved_forecast.py` — Builds and scores damped-trend forecasts.
- `presentation_charts.py` — Generates presentation cover and forecast charts.
- `presentation_stats.py` — Writes `data/presentation_stats.md` from saved data and scores.
- `requirements.txt` — Lists the project's third-party Python packages.
- `run_all_checks.py` — Runs automated data, forecast, resource-link, and ZIP-mapping checks.
- `run_pipeline.py` — Runs downloads, checks, model/scoring steps, and presentation outputs in order.
- `score_baseline.py` — Backtests and scores baseline forecasts.
- `state_links.csv` — State and DC public-health flu-information URLs.
- `web_app.py` — Streamlit and Plotly scrolling story website.
- `zip_to_state.py` — Maps supported five-digit ZIP codes to states by ZIP prefix.

## Setup and running

Use Python 3.9 or newer (the project environment was tested with Python 3.9.6). From the repository directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_pipeline.py
streamlit run web_app.py
```

On Windows, activate the environment with `.venv\Scripts\activate`. No API key is needed; the pipeline downloads CDC data from public sources.

## Testing

`check_flu_data.py` checks that admissions are recent, all 50 states and DC appear, values are not missing or negative, weekly dates are continuous outside the known reporting gap, and jurisdiction codes are preserved correctly. `run_all_checks.py` also checks forecast coverage and ranges, model outputs, ZIP mappings, and state resource links. The three models are backtested against matched real outcomes and compared using WIS and interval coverage. The website was manually checked with Massachusetts, California, and ZIP `02138` (which resolves to Massachusetts).

## Models

WIS (weighted interval score) measures how far off a forecast was, counting both its best guess and its ranges. Ranges that miss the real number, or are wider than needed, add to the score. Lower is better.

- **Baseline:** Carries the latest observed admission count forward at each horizon. It is the simplest reference and has the lowest matched-backtest average WIS, **69.08**; its 95% ranges covered **81%** of outcomes.
- **Improved:** Fits a damped trend in log admissions using the four latest observations. It tests whether a short-term trend improves on persistence; its average WIS is **98.92**.
- **Calibrated:** Keeps the baseline point forecast and estimates ranges from historical baseline errors. It provides better-calibrated uncertainty, with **95%** 95%-range coverage and average WIS **81.67**.

Scores are averages over 21,150 matched forecasts, excluding the flagged reporting-gap weeks; lower WIS is better.

## Known limitations

- Forecasts and the map are state-level, not local or county-level.
- Public ER data are proportions of visits due to flu, not state-level visit counts.
- Massachusetts, Minnesota, and West Virginia have a 2024 hospital-reporting gap.
- The baseline model's 95% ranges are too narrow: observed coverage is 81%, below the nominal 95%.
- The website links to flu-shot resources but does not book vaccine appointments.

## Next steps

- Add county-level data if a suitable public source becomes available.
- Use the calibrated model's ranges in the website.
- Support automatic weekly data and forecast updates.

## Credits

CDC FluSight Forecast Hub for admissions, ER-proportion data, and forecast targets; CDC National Healthcare Safety Network (NHSN) for hospital data; Streamlit and Plotly for the website and charts; and GitHub Copilot as a coding assistant. Delphi Epidata is not used by this project.
