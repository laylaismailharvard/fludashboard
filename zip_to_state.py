ZIP3_STATE_RANGES = {
    "Alabama": ((350, 369),),
    "Alaska": ((995, 999),),
    "Arizona": ((850, 865),),
    "Arkansas": ((716, 729),),
    "California": ((900, 961),),
    "Colorado": ((800, 816),),
    "Connecticut": ((60, 69),),
    "Delaware": ((197, 199),),
    "District of Columbia": ((200, 200), (202, 205)),
    "Florida": ((320, 349),),
    "Georgia": ((300, 319), (398, 399)),
    "Hawaii": ((967, 968),),
    "Idaho": ((832, 838),),
    "Illinois": ((600, 629),),
    "Indiana": ((460, 479),),
    "Iowa": ((500, 528),),
    "Kansas": ((660, 679),),
    "Kentucky": ((400, 427),),
    "Louisiana": ((700, 714),),
    "Maine": ((39, 49),),
    "Maryland": ((206, 219),),
    "Massachusetts": ((10, 27), (55, 55)),
    "Michigan": ((480, 499),),
    "Minnesota": ((550, 567),),
    "Mississippi": ((386, 397),),
    "Missouri": ((630, 658),),
    "Montana": ((590, 599),),
    "Nebraska": ((680, 693),),
    "Nevada": ((889, 898),),
    "New Hampshire": ((30, 38),),
    "New Jersey": ((70, 89),),
    "New Mexico": ((870, 884),),
    "New York": ((5, 5), (100, 149)),
    "North Carolina": ((270, 289),),
    "North Dakota": ((580, 588),),
    "Ohio": ((430, 459),),
    "Oklahoma": ((730, 749),),
    "Oregon": ((970, 979),),
    "Pennsylvania": ((150, 196),),
    "Rhode Island": ((28, 29),),
    "South Carolina": ((290, 299),),
    "South Dakota": ((570, 577),),
    "Tennessee": ((370, 385),),
    "Texas": ((750, 799), (885, 885)),
    "Utah": ((840, 847),),
    "Vermont": ((50, 59),),
    "Virginia": ((201, 201), (220, 246)),
    "Washington": ((980, 994),),
    "West Virginia": ((247, 268),),
    "Wisconsin": ((530, 549),),
    "Wyoming": ((820, 831),),
}
ZIP5_STATE_EXCEPTIONS = {"06390": "New York"}


def zip_to_state(zip_code: str) -> str:
    if not isinstance(zip_code, str):
        raise TypeError("zip_code must be a five-digit string")
    if len(zip_code) != 5 or not zip_code.isascii() or not zip_code.isdigit():
        raise ValueError(f"Invalid ZIP code {zip_code!r}: expected five digits")
    if zip_code in ZIP5_STATE_EXCEPTIONS:
        return ZIP5_STATE_EXCEPTIONS[zip_code]

    prefix = int(zip_code[:3])
    matches = [
        state
        for state, ranges in ZIP3_STATE_RANGES.items()
        if any(start <= prefix <= end for start, end in ranges)
    ]
    if len(matches) != 1:
        if not matches:
            raise ValueError(f"ZIP code {zip_code} is outside supported state ranges")
        raise ValueError(
            f"ZIP code {zip_code} has an ambiguous three-digit prefix: "
            + ", ".join(sorted(matches))
        )
    return matches[0]


def run_zip_tests():
    cases = (
        ("02138", "Massachusetts", "MA"),
        ("10001", "New York", "NY"),
        ("94103", "California", "CA"),
        ("60601", "Illinois", "IL"),
        ("33101", "Florida", "FL"),
    )
    abbreviations = {
        "Massachusetts": "MA",
        "New York": "NY",
        "California": "CA",
        "Illinois": "IL",
        "Florida": "FL",
    }
    failed = False
    for zip_code, expected, abbreviation in cases:
        try:
            actual = zip_to_state(zip_code)
        except ValueError as error:
            actual = str(error)
        passed = actual == expected
        print(
            f"{'PASS' if passed else 'FAIL'}: {zip_code} -> {abbreviation} "
            f"({actual}; expected {expected})"
        )
        failed = failed or not passed
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run_zip_tests())
