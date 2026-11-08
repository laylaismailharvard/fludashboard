# Layla Ismail 
# CS1066 
# 10/18/2026

# My Project: A Flu Hospitalization Forecaster 

## The problem, why it is unique, and why it excites me

* Each year prior to flu season, hospitals and public health agencies must make plans for staffing, bed availability, and vaccine distribution without knowing how severe the season is going to be. The CDC compiles weekly forecasts of flu admissions in hospitals for all fifty states based on predictions from more than fifty research groups into one “ensemble” forecast. However, these forecasts are useless if planners do not know how much faith to place in them, and there is tremendous variability by state and time of season. My what-if question: *What if hospitals and public health agencies could see next month's forecast for their state alongside a plain-language record of how accurate forecasts like it have been in the past?*

* I will (1) write a pipeline that pulls weekly flu hospitalization data from the CDC's open data portal and the Delphi Epidata API, (2) build my own forecasting model that predicts admissions one to four weeks ahead with uncertainty ranges, (3) back-test it on past seasons using only the data that was available at each point in time, (4) score my model and the CDC ensemble on the same weeks, and (5) present the results in a dashboard that shows each state's forecast and its track record.

* Ensemble forecast plots are available at the CDC website, and all forecasts from each group are available as raw data files at an open-source GitHub repository. Evaluation of these forecasts is available in published papers, but the evaluation resides in the papers themselves, not in a tool usable by the planner. I did not find any resource that tells the planner how good past forecasts were at that particular point in the season for that particular state, which is the question which this project is trying to answer.

* This excites me because it is a impactful forecasting problem with high stakes, and my model will be judged against professional forecasts on the same data. 

## Why this problem is too complex without AI

* Hospital counts are revised for weeks after they are first reported. To test my model fairly, I must reconstruct what the data looked like on each past date, which requires careful data engineering I have never done.

* Predicting a single number is not enough. The model must produce uncertainty ranges (for example, a 50% and 95% interval), which requires statistical methods beyond what I have learned.

* Forecasts must be scored with proper metrics, such as the weighted interval score the CDC uses, and checked for calibration: do 95% intervals actually contain the truth 95% of the time? Getting this wrong would make the whole project misleading.

* Turning forecasts and scores for 50 states into a dashboard that a non-expert can read correctly is its own design challenge, which is something I feel confident I can implement because I'm taking CS1710 right now, which is a design prompting class.

## The expertise I bring

* I have taken introductory statistics and probability, so I understand uncertainty, intervals, and why a forecast can be "right" on average but poorly calibrated. This lets me check whether the AI's methods make sense instead of accepting them.

* I have read the CDC's documentation for its flu forecasting challenge, so I know the exact targets, time horizons, and scoring rules. That gives me a precise specification to build toward.

* Because the CDC ensemble's past forecasts are public, I have a professional standard to compare against. 

* I care about public health and have talked with our campus health office about how they prepare for flu season. I know the dashboard should answer "how much should I trust this?" before anything else.

## Course goals and stepping beyond my comfort zone

* One of my goals is to work with messy data. Revised, incomplete public health data is far messier than what I have been given previously, and handling it correctly is the core part of this project.

* Another goal of mine is to get better at verifying AI-generated work. A forecasting model can run and still be wrong, for example by accidentally using future data. Back-testing forces me to check every step.

* I also want to build something other people could use. The dashboard is designed for planners, not for me, which pushes me to think about my audience.

* This project takes me beyond my comfort zone because I have never built a forecasting model, worked with an API, or compared my work against professionals. I will start with one state and a simple baseline model, and add complexity only after each step is verified.