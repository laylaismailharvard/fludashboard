# Layla Ismail 
# CS 1066
# 11/1/2026

Prototype video: https://youtu.be/mhUpZF5U0mo

Test zip codes: 02138, 10001, and 94103
## Reformed problem statement

* Carolyn suggested two additions to my project which were to personalize the site by location, and adding a call to action that points users to nearby flu vaccine clinics. My revised question: What if anyone could enter their ZIP code and see a one- to four-week flu hospitalization forecast for their area, how accurate past forecasts have been there, and the closest places to get a flu shot? My main goal for this is so that someone in Boston, New York, or San Francisco would each see different results.

## Decomposition into tasks

* The data pipeline pulls weekly flu hospital admissions by state from the Delphi Epidata API which is a public dataset. I can specify the states, other details exactly, and also check the output against the CDC's published charts.

* The as-of reconstruction rebuilds what the data looked like on each past date, before later revisions made to the data. I can test it by comparing a few weeks' first-reported values with their final values.

* The scoring module computes the weighted interval score and interval coverage, the CDC's metrics. Their exact definitions make this easy to specify, and I can test the code on hand-worked examples.

* The baseline forecast copies the CDC's simple model, which predicts that next week will look like this week. I personally found it really helpful because it gave me a working forecast quickly.

* The ensemble loader downloads the CDC ensemble's past forecasts from its public GitHub repo so both can be scored on the same weeks. 

* The improved model is my most exploratory task. I will iterate with AI on models that use recent trends and the time of year, where I want to use the AI for scoring each one and telling it to keep only what improves the back-test.

* The location lookup turns a ZIP code into a state and map coordinates using the Census Bureau's public ZIP code file. I plan on testing this with zipcodes that I already know like 02138 for Harvard and 98198 for my house in Seattle!

* The clinic finder uses the public Vaccines.gov dataset of flu vaccine providers to list the five closest locations to a user's ZIP code. I can specify the distance rules and check results against the Vaccines.gov website.

* The dashboard combines everything into a personalized page. I can sketch the layout first and explore designs through iteration with AI.

## Work schedule

1. Location lookup and clinic finder, together with the data pipeline
2. As-of reconstruction and scoring module, together
3. Baseline forecast
4. CDC ensemble loader
5. Improved model
6. Personalized dashboard

* I plan on starting with the location lookup and clinic finder because they are the newest part of my plan after inputting feedback and don't depend on any forecasting work, so I think they are a quick way to test whether personalization is feasible. The data pipeline runs alongside them because I've realized that every forecasting task depends on it. Reconstruction and scoring come next, since both must be correct before any comparison means anything. The baseline comes before the improved model so I have a working system early and a fair standard. I am saving the improved model for later even though I think its the most interesting, because I want to make sure that my data sosurces are valid and make sense to be able to test if the improved model makes sense.The dashboard is last because it will display the final results.

## Questions for my mentor

* The public data I've found lists hospital data as reported by state, so Boston and Cambridge, or even more rural parts of the state will see the same forecast. Do you think I should look for city-level data? 

* The clinic dataset doesn't show appointment availability. Can I link each clinics websites together? And would you recomend doing this through webscraping? Is linking to each clinic's website a sufficient call to action?

* How should I explain uncertainty ranges so that it is intuitively to the average person?