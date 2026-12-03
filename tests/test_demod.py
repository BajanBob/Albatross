import numpy as np
import pytest
from albatross.demod import Demodulator, MODES

FS = 48e3


@pytest.mark.parametrize("mode", list(MODES))
def test_tone_through_every_mode(mode):
    """A 1 kHz modulating tone (or 1 kHz SSB offset) should come out as ~1 kHz audio."""
    t = np.arange(int(FS)) / FS
    tone = np.sin(2 * np.pi * 1e3 * t)
    if mode in ("AM", "SAM", "RAW"):
        x = (1 + 0.5 * tone) + 0j
    elif mode == "DSB":
        x = tone + 0j
    elif mode == "USB":
        x = np.exp(2j * np.pi * 1e3 * t)
    elif mode == "LSB":
        x = np.exp(-2j * np.pi * 1e3 * t)
    elif mode == "CW":
        x = np.exp(2j * np.pi * 0 * t)  # carrier -> 700 Hz beat
    else:
        x = np.exp(1j * 2 * np.pi * 3e3 * np.cumsum(tone) / FS)
    d = Demodulator(mode, FS)
    a = np.concatenate([d(x[i:i + 4800].astype(np.complex64)) for i in range(0, len(x), 4800)])
    a = a[4800:]
    f = np.fft.rfftfreq(len(a), 1 / 48000)[np.argmax(np.abs(np.fft.rfft(a * np.hanning(len(a)))))]
    want = 700 if mode == "CW" else 1000
    assert abs(f - want) < 30, f"{mode}: got {f:.0f} Hz"
