# Journal 05

## Responding to peer and mentor feedback

1. More visualizations, like hotspots on a map: Now, my dashboard has a US map colored by flu admissions per 100,000 people, which can switch to show the change from last week, with week controls and the chosen state outlined . It works for the edge cases, but it shows hotspots by the state level rather than local ones, because the data is only available by state. I have a question about this below! 

2. Visualization-heavy, with the user guided along: My project walks the reader from current counts and weekly changes through the map, rankings, seasonal trends, forecast, back-testing and hospital admissions, using the admissions snapshot, forecast files and score files. Every section uses these three inputs. 

3. A natural storyline instead of page by page: My dashboard is now one scrolling page instead of separate pages. It also goes from section to section like a narrative story so that users can come to the same conclusion. 

4. More features to widen the scope: The new features I implemented include a map metric toggle and week selector, an animated ranking, a comparison of up to three states, downloadable forecast data, a log-scale toggle with a model-comparison table, a hospital-week slider and state-specific flu shot resources. ER visit counts aren't publicly available, so the hospital section shows admissions only.

5. More graphs and visuals: The dashboard now has the map, an animated top-ten ranking, this season compared with past seasons, the forecast with 50% and 95% ranges, a one-week-ahead back-test and a hospital admissions timeline. The forecast chart is deliberately not animated so its ranges always show from a week to week basis, and the only remaining gap is the local hotspot map!

## Questions for my mentor
* Does the page’s story flow clearly for someone unfamiliar with flu data? Which section do you think I should change change?

* Do you think the forecast ranges and backtest explanations are easy to understand?

* Which next feature would add the most value without making the project too broad?

* Do you think that not having the local data makes a difference for the project? Majority of the data sources I found for the local level weren't reliable and didn't have a lot fo data. 