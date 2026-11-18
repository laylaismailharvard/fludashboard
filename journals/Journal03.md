# Journal 03: Flu Hospitalization Forecasting With Accuracy Tracking

## Responding to feedback

* Clarifying: What happens when an appointment is cancelled?: Cancellations are outside my project's scope, because my tool doesn't book appointments. Since section, I have also replaced my nearest-clinic search with a statewide call to action, because my clinic data turned out to be last updated in August 2024. The page will now link to the user's state health department and VaccineFinder.org. I will add a line making clear that the tool doesn't book appointments, so users know to book through those sites.

*Valuing: Finding flu shots has been hard, especially for students who missed the HUHS clinic: This question confirmed that the call to action is worth keeping, and it gave me a specific user to design for like a student who missed the campus clinic and needs another option. I will use Massachusetts as my main test state and keep the page short enough to read on a phone like a regular college student would.

*Offering concerns: pandas reads "02138" as the integer 2138 and breaks the lookup: I will read ZIP codes as text (`dtype={"zip": str}`) and pad short ones back to five digits with `.zfill(5)`, then test that 02138 returns Massachusetts. I already applied the same idea to my new flu data pipeline, where state codes like Alabama's "01" also need their leading zero, and my data check confirms they are kept.

*Suggesting: Decide what the page shows in the summer, when FluSight forecasts pause: I plan to have the page check the date of the latest CDC forecast. If it's more than a few weeks old, the page will say forecasts resume in the fall and show last season's hospital admissions along with how accurate last season's forecasts were. That way the page stays useful off-season instead of showing an empty or out-of-date forecast.

## Questions for my mentor

* My data check found missing hospital data for Massachusetts, Minnesota, and West Virginia from May to October 2024, when reporting wasn't required. Should I leave those states out when I score forecasts from the 2024–25 season, or keep them and note the gap?

* My first baseline forecast had ranges so wide they weren't useful (0 to 263 admissions for one week in Massachusetts). After I fix it, how should I decide whether the ranges are right. I have two thoughts so I could do this by checking that 95% ranges contain the real value about 95% of the time, or is there a better test for a project this size?

* With the time left in the semester, should I prioritize improving my forecasting model or making the dashboard clear for non-experts? I don't think I can do both well.

