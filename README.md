# Flu Hospitalization Forecasting

This project collects weekly U.S. flu hospital admission data, builds state-level forecasts, and checks how accurate those forecasts have been. Its terminal dashboard also explains recent trends and links people to flu-shot information.

## Setup

From the project directory, create and activate a virtual environment, then install the listed dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows Command Prompt, activate the environment with `.venv\Scripts\activate` instead.

## Run it in order

Run each command from the project directory:

```bash
python get_flu_data.py
```
Downloads weekly flu admissions and saves a dated snapshot.

```bash
python check_flu_data.py
```
Checks the newest snapshot for missing data, date coverage, and state-code formatting.

```bash
python get_hospital_breakdown.py
```
Downloads the CDC NHSN hospital breakdown, including flu admissions by age and ICU counts.

```bash
python get_er_visits.py
```
Downloads state-level emergency-department visit proportions due to flu from the CDC FluSight forecast hub.

```bash
python baseline_forecast.py
```
Creates and saves baseline forecasts for all 50 states and DC.

```bash
python score_baseline.py
```
Backtests the baseline model for all states and DC and reports coverage and weighted interval scores.

```bash
python improved_forecast.py
```
Backtests the damped-trend model for all states and DC, compares it with baseline, and saves its forecasts.

```bash
python calibrated_forecast.py
```
Backtests ranges calibrated from the baseline's historical errors, compares all three models, and saves calibrated forecasts.

```bash
python dashboard.py
```
Starts the interactive terminal dashboard; it reads saved files and does not download data.

## Website

Install the requirements as described above, then start the website from the project directory:

```bash
streamlit run web_app.py
```

The Streamlit and Plotly website is one scrolling story, not a set of separate pages. Enter a state name, abbreviation, or five-digit ZIP code (the default is Massachusetts) to update the U.S. hotspot map, state ranking, season-by-season trend, four-week forecast, model accuracy, and 12-week ER/admissions chart. The map can show rates or week-to-week change; season comparison supports up to three states, and a download button exports the selected state's history and forecast as CSV.

The website reads saved files in `data/` and never downloads data. If a required file is missing, it shows the script to run to create it.

To verify ZIP-prefix examples at any time, run `python zip_to_state.py`. To run the complete project validation, run `python run_all_checks.py`.

## Calibrated model

The calibrated model keeps the baseline's forecast value and estimates the 50% and 95% ranges from empirical quantiles of the baseline's past log errors at each horizon, using only errors known by each forecast date. Its backtest is saved to `data/scores/calibrated_scores.csv`, and the dashboards and presentation statistics choose the model with the lowest average WIS across matched forecasts.

## New project files

- `web_app.py` is the Streamlit website.
- `calibrated_forecast.py` backtests and creates calibrated forecast ranges.

## Dashboard example

At the state prompt, type `02138`, `MA`, or `Massachusetts`; the dashboard maps a five-digit ZIP code to a state using its three-digit prefix. The menu shows a forecast, trends, state rankings, hospital counts, ER visits, forecast accuracy, and flu-shot resources. Choose `9` to switch states or `10` to quit.

## Output files

- `data/snapshots/flu_admissions_YYYY-MM-DD.csv` contains the weekly state-level flu admissions used for forecasting.
- `data/snapshots/flu_hospital_breakdown_YYYY-MM-DD.csv` contains total flu admissions, hospitalized and ICU patient counts, pediatric and adult admissions, and the derived ICU share where values are available.
- `data/snapshots/flu_er_visits_YYYY-MM-DD.csv` contains weekly state-level proportions of emergency department visits due to flu.
- `data/forecasts/baseline_YYYY-MM-DD.csv` and `data/forecasts/improved_YYYY-MM-DD.csv` contain state forecasts with 50% and 95% ranges. The baseline script also saves `baseline_YYYY-MM-DD.png`.
- `data/scores/baseline_scores.csv`, `data/scores/improved_scores.csv`, and `data/scores/calibrated_scores.csv` contain backtest forecasts, real outcomes, reporting-gap flags, interval coverage, and WIS.
- `data/forecasts/calibrated_YYYY-MM-DD.csv` contains the current baseline-valued forecasts with error-calibrated ranges.
- `data/charts/<state>_forecast.png` is created when the dashboard displays a forecast.
- `data/flu_admissions.png` is a chart created by `get_flu_data.py`.

The dated filenames use the day the script ran; dates inside the CSVs identify the reported week or forecast origin.

## Troubleshooting

- If the dashboard says a data file is missing, run the Python script named in its message. The normal order is listed above.
- If a download fails, check your internet connection and try the corresponding download script again. `get_hospital_breakdown.py` prints an error and exits without writing a new breakdown snapshot.
- If the dashboard does not recognize a state, try its full name, two-letter abbreviation, or five-digit ZIP code. ZIP codes are kept as text, so leading zeros such as `02138` are preserved; run `python zip_to_state.py` to see the tested examples.
- `NA` and blank data are treated as missing, not as zero. Forecast points and interval bounds are kept nonnegative.
- ER data may be missing for a state in a particular week; the dashboard shows `N/A` rather than converting it to zero.

## Known limitations

- Forecasts are state-level and do not describe individual hospitals or local communities.
- Hospital reporting was not required for Massachusetts, Minnesota, and West Virginia from May 18 through October 5, 2024. Scores flag these weeks, and results that include them may be less reliable.
- ER visit percentages are available at the state level. Walk-in and urgent care clinic visits are not included because there is no public state-level data for them.
- Forecast ranges are estimates based on past errors and are not guarantees.
- The program provides flu-shot links and information but does not book vaccine appointments.
