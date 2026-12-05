"""Demodulators for every common analogue voice/broadcast mode.

Modes: AM, SAM (synchronous AM), DSB, USB, LSB, CW, NFM, WFM, RAW (IQ
envelope), DISC (raw FM discriminator, no de-emphasis - feed it to DSD-FME,
OP25 or MMDVM for DMR, P25, NXDN, YSF, D-STAR and M17). Each takes channelised complex baseband (already centred on the
carrier / suppressed carrier) at `fs_in` and returns 48 kHz float32 audio.

Digital modes (FSK, PSK, QAM, OFDM, ...) are identified and measured by
modrec.py; their bit-level decoders plug in as separate decoders.
"""
import math
import numpy as np

from .backend import xp, to_host
from .dsp import lowpass_taps, fft_filter

MODES = {
    # mode: (channel bandwidth Hz, audio low-pass Hz)
    "AM":  (10e3, 5e3),
    "SAM": (10e3, 5e3),
    "DSB": (6e3, 3e3),
    "USB": (6e3, 2.8e3),
    "LSB": (6e3, 2.8e3),
    "CW":  (1e3, 1.2e3),
    "NFM": (16e3, 4e3),
    "WFM": (200e3, 15e3),
    "RAW": (10e3, 5e3),
    "DISC": (16e3, 8e3),
}
CW_PITCH = 700.0


def _resample_to_48k(a, fs):
    if abs(fs - 48000) <= 1:
        return a.astype(np.float32)
    n_out = int(round(len(a) * 48000 / fs))
    t = np.arange(n_out) * (fs / 48000)
    return np.interp(t, np.arange(len(a)), a).astype(np.float32)


class Demodulator:
    def __init__(self, mode, fs_in):
        mode = mode.upper()
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode}; choose from {', '.join(MODES)}")
        self.mode, self.fs = mode, fs_in
        _, audio_bw = MODES[mode]
        self.decim = max(1, int(fs_in // 48000))
        self.fs_audio = fs_in / self.decim
        self.taps = lowpass_taps(min(0.49, audio_bw / fs_in), 129)
        # SSB: shift the wanted sideband to be centred on DC, filter it, shift back (Weaver)
        self.ssb_taps = lowpass_taps(min(0.49, 1.4e3 / fs_in), 257)
        self.n = 0
        self.prev = xp.asarray(0j, dtype=xp.complex64)
        self.pll_phase, self.pll_freq = 0.0, 0.0
        self.agc = 1e-3
        self.de_state = 0.0
        self.de_alpha = 1.0 - math.exp(-1.0 / (self.fs_audio * 75e-6)) if mode == "WFM" else 1.0

    def _osc(self, f, n):
        ph = 2 * math.pi * f / self.fs * (xp.arange(n) + self.n)
        return xp.exp(1j * ph).astype(xp.complex64)

    def __call__(self, x):
        n = len(x)
        m = self.mode
        if m in ("AM", "RAW"):
            a = xp.abs(x)
            a = a - xp.mean(a)
        elif m == "SAM":
            # carrier-tracking: estimate residual carrier phase per block, derotate, take I
            ph = xp.angle(xp.sum(x))
            a = (x * xp.exp(-1j * ph)).real
            a = a - xp.mean(a)
        elif m == "DSB":
            # Costas-style: square removes modulation, half the angle is carrier phase
            ph = 0.5 * xp.angle(xp.sum(x * x))
            a = (x * xp.exp(-1j * ph)).real
        elif m in ("USB", "LSB"):
            f0 = 1.5e3 if m == "USB" else -1.5e3
            y = fft_filter(x * self._osc(-f0, n), self.ssb_taps)
            a = (y * self._osc(f0, n)).real * 2
        elif m == "CW":
            y = fft_filter(x, self.ssb_taps[: 257])
            a = (y * self._osc(CW_PITCH, n)).real
        else:  # NFM / WFM / DISC
            z = xp.concatenate([self.prev[None], x])
            self.prev = z[-1]
            a = xp.angle(z[1:] * xp.conj(z[:-1])).astype(xp.float32)
        self.n += n
        a = fft_filter(a.astype(xp.complex64), self.taps).real[:: self.decim]
        a = to_host(a).astype(np.float32)

        if m == "WFM":  # de-emphasis
            out, s, al = a.copy(), self.de_state, self.de_alpha
            for i in range(len(a)):
                s += al * (a[i] - s)
                out[i] = s
            self.de_state, a = s, out
        if m in ("NFM", "WFM", "DISC"):
            a *= 0.25 if m == "WFM" else 0.5
        else:  # AGC for amplitude modes
            peak = float(np.max(np.abs(a))) if len(a) else 0.0
            self.agc = max(peak, self.agc * 0.9, 1e-6)
            a = a / self.agc * 0.5
        return _resample_to_48k(a, self.fs_audio)
