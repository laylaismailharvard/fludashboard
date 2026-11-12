Demo: Flu Forecasting Prototype

Open your final project codespace. Go to github.com/laylaismailharvard/cs1066final and restart the existing codespace. Then type:
cd /workspaces/cs1066final
ls

Say: My project forecasts weekly flu hospitalizations for each state and shows how accurate past forecasts have been, so people know how much to trust them.

Download the latest flu hospital data:
python get_flu_data.py

Say: This pulls weekly flu hospital admissions from the CDC’s FluSight repository and saves my own backup copy, in case the CDC removes the data later. Massachusetts went from 21 to 82 admissions in five weeks, which is flu season starting.

Check the data for problems:
python check_flu_data.py

Say: My checks found missing data for three states in mid-2024, when hospitals weren’t required to report. I keep those weeks as missing instead of filling them with zeros, which would tell the model no one was hospitalized.

Make the baseline forecast, then open the newest chart in the data/forecasts folder from the file explorer:
python baseline_forecast.py

Say: My baseline predicts next week will look like this week, with uncertainty ranges. My first version had ranges so wide they were useless, so I changed it to measure past changes as percentages instead of raw counts.

Score the baseline on past flu seasons:
python score_baseline.py

Say: This tests how often the real value fell inside my ranges in past seasons. If about 95% of real values land in the 95% range, the ranges are about right. It also gives a score my improved model will need to beat.

Show the call to action. Replace call_to_action.py with the name of the file that has your call_to_action function:
python call_to_action.py

Say: My original clinic data was last updated in 2024, so I switched to a statewide message that changes depending on whether flu is rising, and links to the state health department, VaccineFinder, and 211.

Wrap up and ask for feedback.

Say: Next, I’m improving the forecasting model so it beats this baseline, and then building the dashboard.

Ask: Would this make you more likely to get a flu shot? What would you want to see first?