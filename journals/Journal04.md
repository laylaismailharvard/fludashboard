# Journal 04: Flu Hospitalization Forecasting Reflection

## Responding to peer and mentor feedback

1. Compared to three different states: I realized that the prompt had Copilot remove anything hardcoded to particular states except for 3 (Massachusetts, West Virginia, and Wyoming), so now every script and the dashboard work for all 50 states plus DC. Users can now type a state name, an abbreviation, or a ZIP code. ZIP codes are kept as text so ones starting with 0, like 02138, work. A new “Compare to other states” option ranks the chosen state against all the others, both in total admissions and per 100,000 people, since big states will always have the most raw admissions.
2. Elsie also mentioned including specific hospital departments (ER or walk-in clinics): a new script downloads the share of emergency room visits that are for flu, by state, from the same CDC FluSight repository. The dashboard shows it next to hospital admissions, because ER visits tend to rise first and can act as an early warning. There isn't any public state-level data for walk-in clinics, so I can't publicly release it, but I included it in the ER information, and people can infer what the other hospital departments look like in comparison.
3. The last thing that Elsie mentioned was to combine other diseases: I didn't really want to do this because I feel like it takes away from the scope of my final project. I think focusing on the flu, especially during winter seasons, and forecasting hospital admissions rates is a very unique situation, and by broadening to other diseases, I think some parts of my project wouldn't be as applicable. 

## Questions for my mentor
* How can I make the dashboard's call to action useful while making clear that state-level forecasts do not describe conditions in a specific city or hospital?

* What changes to the dashboard's prompts and explanations would help someone unfamiliar with command-line programs navigate it and understand the results?

* How can I explain the uncertainty ranges so users understand what they mean when current conditions differ from the historical periods used to calculate them?