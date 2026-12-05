"""ITU emission designators (Radio Regulations Appendix 1) for identified signals.

A designator is the necessary bandwidth (three significant figures, the unit letter H/K/M/G standing in for
the decimal point) followed by three classification symbols: main-carrier modulation, nature of the
modulating signal, and type of information. E.g. 11K0F3E = 11.0 kHz, frequency modulation, analogue,
telephony.

For a standardised system the published designator is used; otherwise the bandwidth is the measured 99%
occupied bandwidth and the class is inferred from the recognised modulation, and the result is marked
as estimated.
"""
from __future__ import annotations

# Published designators for systems the sync-word identifier confirms.
KNOWN = {
    "DMR": "7K60FXE",
    "P25 Phase 1": "8K10F1E",
    "NXDN48": "4K00F1E",
    "NXDN96": "8K30F1E",
    "D-STAR": "6K00F7W",
}

# Class symbols by recognised modulation (prefix match on modrec labels).
CLASS = [
    ("CW", "A1A"),
    ("AM", "A3E"),
    ("ASK / OOK", "A1D"),
    ("SSB", "J3E"),
    ("DSB-SC", "B8E"),
    ("WFM", "F8E"),
    ("NFM", "F3E"),
    ("2-FSK", "F1D"),
    ("4-FSK", "F1W"),
    ("8-FSK", "F1W"),
    ("LoRa", "F1D"),
    ("BPSK", "G1D"),
    ("QPSK", "G1D"),
    ("8PSK", "G1D"),
    ("16-QAM", "D1D"),
    ("64-QAM", "D1D"),
    ("OFDM", "W7D"),
]


def format_bw(hz: float) -> str:
    """Necessary bandwidth in ITU form: 400H, 2K70, 11K0, 180K, 1M25, 8M00, 1G20."""
    hz = max(float(hz), 0.001)
    for letter, unit in (("G", 1e9), ("M", 1e6), ("K", 1e3), ("H", 1.0)):
        if hz >= unit or letter == "H":
            v = hz / unit
            if v >= 1000:                                   # e.g. 999.9 kHz rounds up to the next unit
                continue
            if v >= 100:
                s = f"{v:.0f}"
                return s + letter if len(s) == 3 else format_bw(hz * 1.0001)
            if v >= 10:
                a, b = f"{v:.1f}".split(".")
                return a + letter + b
            if v >= 1 or letter == "H":
                a, b = f"{v:.2f}".split(".")
                return a + letter + b
    return f"{hz:.0f}H"


def designator(mod_label: str, obw_hz: float, system: str | None = None, variant: str | None = None) -> dict:
    """{designator, source: 'standard' | 'estimated'}"""
    if system == "NXDN" and variant:
        key = "NXDN48" if "48" in variant else "NXDN96"
        return {"designator": KNOWN[key], "source": "standard"}
    if system in KNOWN:
        return {"designator": KNOWN[system], "source": "standard"}
    if system in ("System Fusion (YSF)", "M17"):
        return {"designator": format_bw(obw_hz) + "F1W", "source": "estimated"}
    cls = next((c for k, c in CLASS if mod_label.startswith(k)), "XXX")
    return {"designator": format_bw(obw_hz) + cls, "source": "estimated"}
