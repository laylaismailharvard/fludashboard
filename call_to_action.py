import csv
from pathlib import Path


STATE_LINKS_PATH = Path(__file__).resolve().parent / "state_links.csv"
VACCINE_FINDER_URL = "https://www.vaccinefinder.org/"
HELP_211_URL = "https://www.211.org/"
HELP_211_LABEL = "National 211 hotline"
HELP_211_NOTE = (
    "A free, confidential national hotline that connects you to local help, "
    "including low-cost flu shots. Call 211 or visit 211.org."
)
TREND_MESSAGES = {
    "rising": (
        "Flu admissions are rising. Getting a flu shot can help protect you "
        "and those around you."
    ),
    "steady": (
        "Flu admissions are steady. It is still a good time to get a flu shot "
        "and protect yourself and others."
    ),
    "falling": (
        "Flu admissions are falling, but flu can still spread. Stay protected "
        "by getting a flu shot."
    ),
}


def load_state_links(path=STATE_LINKS_PATH):
    with path.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["state", "flu_page_url"]:
            raise ValueError("state_links.csv must have state and flu_page_url columns")
        links = {
            row["state"].strip(): row["flu_page_url"].strip()
            for row in reader
            if row["state"].strip() and row["flu_page_url"].strip()
        }
    return links


def call_to_action(state, trend):
    trend_key = trend.strip().lower()
    if trend_key not in TREND_MESSAGES:
        raise ValueError("trend must be 'rising', 'steady', or 'falling'")

    links = load_state_links()
    try:
        flu_page_url = links[state.strip()]
    except KeyError as error:
        raise ValueError(f"No flu page link found for state: {state}") from error

    return (
        f"{TREND_MESSAGES[trend_key]}\n"
        f"{state.strip()} flu information: {flu_page_url}\n"
        f"Find a flu shot: {VACCINE_FINDER_URL}\n"
        f"{HELP_211_LABEL}: 211.org"
    )


if __name__ == "__main__":
    state_links = load_state_links()
    print(
        f"Flu-shot information is available for {len(state_links) - 1} states and DC."
    )
