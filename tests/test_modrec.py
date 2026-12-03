"""Modulation-recognition regression tests: python -m pytest tests"""
import pytest
from albatross.testsignals import make, ALL
from albatross.modrec import classify_iq

EXPECT = {
    "CW": "CW", "AM": "AM", "NFM": "NFM", "WFM": "WFM", "USB": "SSB", "LSB": "SSB",
    "2FSK": "2-FSK", "4FSK": "4-FSK", "BPSK": "BPSK", "QPSK": "QPSK", "8PSK": "8PSK",
    "16QAM": "16-QAM", "64QAM": "64-QAM", "OFDM": "OFDM",
}


@pytest.mark.parametrize("snr", [25, 15])
@pytest.mark.parametrize("kind", ALL)
def test_identifies(kind, snr):
    if snr == 15 and kind in ("AM", "64QAM"):
        pytest.xfail("known limit: weak AM sidebands read as a bare carrier; 64-QAM drifts toward 16-QAM")
    x, fs = make(kind, snr=snr)
    assert classify_iq(x, fs)["mod"].startswith(EXPECT[kind])
