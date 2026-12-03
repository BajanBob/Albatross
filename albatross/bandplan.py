"""Region-selectable band plans. Albatross is built for worldwide use:
pick the ITU region (or a country override) and labels/defaults follow.

Ranges in Hz. Not a legal reference — always check your national regulator.
"""

# Shared allocations (same everywhere or close enough to label)
GLOBAL = [
    ("Marine VHF", 156.0e6, 162.025e6),
    ("Airband (AM)", 118.0e6, 137.0e6),
    ("NOAA/Meteor WX sats", 137.0e6, 138.0e6),
    ("AIS", 161.95e6, 162.05e6),
    ("ADS-B 1090", 1089.0e6, 1091.0e6),
    ("GNSS L1", 1574.0e6, 1577.0e6),
    ("ISM 433", 433.05e6, 434.79e6),
    ("Amateur 6 m", 50.0e6, 54.0e6),
]

REGIONS = {
    # ITU Region 1: Europe, Africa, Middle East, Russia
    "ITU1": [
        ("FM broadcast", 87.5e6, 108.0e6),
        ("Amateur 2 m", 144.0e6, 146.0e6),
        ("APRS 144.800", 144.79e6, 144.81e6),
        ("Amateur 70 cm", 430.0e6, 440.0e6),
        ("PMR446", 446.0e6, 446.2e6),
        ("ISM 868", 863.0e6, 870.0e6),
    ],
    # ITU Region 2: the Americas incl. Caribbean
    "ITU2": [
        ("FM broadcast", 88.0e6, 108.0e6),
        ("Amateur 2 m", 144.0e6, 148.0e6),
        ("APRS 144.390", 144.38e6, 144.40e6),
        ("Amateur 70 cm", 420.0e6, 450.0e6),
        ("FRS/GMRS", 462.55e6, 467.725e6),
        ("ISM 915", 902.0e6, 928.0e6),
    ],
    # ITU Region 3: Asia-Pacific
    "ITU3": [
        ("FM broadcast", 87.5e6, 108.0e6),
        ("Amateur 2 m", 144.0e6, 148.0e6),
        ("APRS 145.175 (AU)", 145.165e6, 145.185e6),
        ("Amateur 70 cm", 430.0e6, 450.0e6),
        ("ISM 915/920", 915.0e6, 928.0e6),
    ],
}

# Country overrides on top of their region
OVERRIDES = {
    "JP": [("FM broadcast (JP)", 76.0e6, 95.0e6), ("APRS 144.640 (JP)", 144.63e6, 144.65e6)],
    "BR": [("APRS 145.570 (BR)", 145.56e6, 145.58e6)],
    "NZ": [("APRS 144.575 (NZ)", 144.565e6, 144.585e6)],
}


def plan(region: str = "ITU2", country: str | None = None):
    bands = list(GLOBAL) + list(REGIONS.get(region.upper(), REGIONS["ITU2"]))
    if country and country.upper() in OVERRIDES:
        names = {n.split(" (")[0] for n, *_ in OVERRIDES[country.upper()]}
        bands = [b for b in bands if b[0].split(" ")[0] not in {n.split(" ")[0] for n in names}] \
            + OVERRIDES[country.upper()]
    return sorted(bands, key=lambda b: b[1])


def label(freq_hz: float, bands) -> str:
    hits = [n for n, lo, hi in bands if lo <= freq_hz <= hi]
    # most specific (narrowest) band wins
    hits.sort(key=lambda n: next(hi - lo for nn, lo, hi in bands if nn == n))
    return hits[0] if hits else ""
