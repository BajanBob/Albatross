"""Region-selectable band plans. Albatross is built for worldwide use:
pick the ITU region (or a country override) and labels/defaults follow.

Ranges in Hz. Not a legal reference — always check your national regulator.
"""

# Shared allocations (same everywhere or close enough to label)
GLOBAL = [
    # --- VLF / LF / MF / HF ---
    ("VLF (naval MSK, time signals)", 3e3, 30e3),
    ("Time signal 60 kHz (MSF/WWVB/JJY)", 59.9e3, 60.1e3),
    ("Time signal 77.5 kHz (DCF77)", 77.4e3, 77.6e3),
    ("NDB beacons", 190e3, 535e3),
    ("NAVTEX 518 kHz", 517.5e3, 518.5e3),
    ("Amateur 2200 m", 135.7e3, 137.8e3),
    ("Amateur 630 m", 472e3, 479e3),
    ("Amateur 160 m", 1.8e6, 2.0e6),
    ("Maritime MF/HF distress (2182 kHz)", 2.1815e6, 2.1825e6),
    ("SW broadcast 49 m", 5.9e6, 6.2e6),
    ("SW broadcast 41 m", 7.2e6, 7.45e6),
    ("SW broadcast 31 m", 9.4e6, 9.9e6),
    ("SW broadcast 25 m", 11.6e6, 12.1e6),
    ("SW broadcast 19 m", 15.1e6, 15.8e6),
    ("SW broadcast 16 m", 17.48e6, 17.9e6),
    ("SW broadcast 13 m", 21.45e6, 21.85e6),
    ("Amateur 80 m", 3.5e6, 3.8e6),
    ("Amateur 60 m", 5.3515e6, 5.3665e6),
    ("Amateur 40 m", 7.0e6, 7.2e6),
    ("Amateur 30 m", 10.1e6, 10.15e6),
    ("Amateur 20 m", 14.0e6, 14.35e6),
    ("Amateur 17 m", 18.068e6, 18.168e6),
    ("Amateur 15 m", 21.0e6, 21.45e6),
    ("Amateur 12 m", 24.89e6, 24.99e6),
    ("CB 27 MHz", 26.965e6, 27.405e6),
    ("Amateur 10 m", 28.0e6, 29.7e6),
    ("WWV/WWVH/BPM time", 4.99e6, 5.01e6),
    ("Aero HF (MWARA/VOLMET)", 2.85e6, 22.0e6),
    # --- VHF / UHF ---
    ("Marine VHF", 156.0e6, 162.025e6),
    ("Airband (AM)", 118.0e6, 137.0e6),
    ("NOAA/Meteor WX sats", 137.0e6, 138.0e6),
    ("AIS", 161.95e6, 162.05e6),
    ("ADS-B 1090", 1089.0e6, 1091.0e6),
    ("GNSS L1", 1574.0e6, 1577.0e6),
    ("ISM 433", 433.05e6, 434.79e6),
    ("Amateur 6 m", 50.0e6, 54.0e6),
    ("Amateur 23 cm", 1240e6, 1300e6),
    ("Inmarsat L-band down", 1525e6, 1559e6),
    ("GNSS L2", 1215e6, 1240e6),
    ("GNSS L5/E5", 1164e6, 1215e6),
    ("Iridium", 1616e6, 1626.5e6),
    ("Weather sat HRPT/AHRPT", 1690e6, 1710e6),
    ("ISM 2.4 GHz (Wi-Fi/BT)", 2400e6, 2483.5e6),
    ("Amateur 13 cm", 2300e6, 2450e6),
    ("Cellular n78 / C-band 5G", 3300e6, 3800e6),
    ("Amateur 9 cm", 3400e6, 3475e6),
    ("Wi-Fi 5 GHz U-NII", 5150e6, 5895e6),
    ("ISM 5.8 GHz (FPV video)", 5725e6, 5875e6),
    ("Wi-Fi 6E / 6 GHz", 5925e6, 7125e6),
    ("X-band satellite down", 7250e6, 7750e6),
    ("X-band EO downlink", 8025e6, 8400e6),
    ("Amateur 3 cm", 10.0e9, 10.5e9),
    ("QO-100 NB transponder", 10.4895e9, 10.49e9),
]

REGIONS = {
    # ITU Region 1: Europe, Africa, Middle East, Russia
    "ITU1": [
        ("LW broadcast", 148.5e3, 283.5e3),
        ("MW broadcast", 526.5e3, 1606.5e3),
        ("FM broadcast", 87.5e6, 108.0e6),
        ("Amateur 2 m", 144.0e6, 146.0e6),
        ("APRS 144.800", 144.79e6, 144.81e6),
        ("Amateur 70 cm", 430.0e6, 440.0e6),
        ("PMR446", 446.0e6, 446.2e6),
        ("ISM 868", 863.0e6, 870.0e6),
    ],
    # ITU Region 2: the Americas incl. Caribbean
    "ITU2": [
        ("MW broadcast", 530e3, 1700e3),
        ("FM broadcast", 88.0e6, 108.0e6),
        ("Amateur 2 m", 144.0e6, 148.0e6),
        ("APRS 144.390", 144.38e6, 144.40e6),
        ("Amateur 70 cm", 420.0e6, 450.0e6),
        ("FRS/GMRS", 462.55e6, 467.725e6),
        ("ISM 915", 902.0e6, 928.0e6),
    ],
    # ITU Region 3: Asia-Pacific
    "ITU3": [
        ("MW broadcast", 526.5e3, 1606.5e3),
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
