"""Synthetic test signals for every modulation Albatross identifies.

Each generator returns complex64 baseband at `fs`, centred on 0 Hz, with
additive white noise at the requested SNR (in the signal bandwidth).
Used by the test suite and by the synthetic radio source.
"""
import numpy as np

rng = np.random.default_rng(7)


def rrc(beta, sps, span=8):
    t = (np.arange(-span * sps, span * sps + 1)) / sps
    h = np.zeros_like(t)
    for i, ti in enumerate(t):
        if abs(ti) < 1e-9:
            h[i] = 1 - beta + 4 * beta / np.pi
        elif beta and abs(abs(ti) - 1 / (4 * beta)) < 1e-9:
            h[i] = beta / np.sqrt(2) * ((1 + 2 / np.pi) * np.sin(np.pi / (4 * beta)) + (1 - 2 / np.pi) * np.cos(np.pi / (4 * beta)))
        else:
            h[i] = (np.sin(np.pi * ti * (1 - beta)) + 4 * beta * ti * np.cos(np.pi * ti * (1 + beta))) / (np.pi * ti * (1 - (4 * beta * ti) ** 2))
    return h / np.sqrt(np.sum(h ** 2))


def _noise(x, snr_db):
    p = np.mean(np.abs(x) ** 2)
    n = (rng.standard_normal(len(x)) + 1j * rng.standard_normal(len(x))) * np.sqrt(p / 10 ** (snr_db / 10) / 2)
    return (x + n).astype(np.complex64)


def _speech(n, fs, bw=2800):
    """Band-limited noise with a bursty syllable envelope — a stand-in for voice."""
    w = rng.standard_normal(n)
    W = np.fft.rfft(w)
    f = np.fft.rfftfreq(n, 1 / fs)
    W[(f < 300) | (f > bw)] = 0
    a = np.fft.irfft(W, n)
    env = np.abs(np.sin(2 * np.pi * 3.5 * np.arange(n) / fs)) ** 2 + 0.05
    a = a * env
    return a / np.max(np.abs(a))


def linear(const, baud, fs, n, beta=0.35):
    sps = int(round(fs / baud))
    nsym = n // sps + 20
    sym = const[rng.integers(0, len(const), nsym)]
    up = np.zeros(nsym * sps, complex)
    up[::sps] = sym
    y = np.convolve(up, rrc(beta, sps), mode="same")[:n]
    return y


PSK = lambda m: np.exp(1j * (2 * np.pi * np.arange(m) / m + (np.pi / 4 if m == 4 else 0)))


def QAM(m):
    k = int(np.sqrt(m))
    g = np.arange(k) - (k - 1) / 2
    c = (g[:, None] + 1j * g[None, :]).ravel()
    return c / np.sqrt(np.mean(np.abs(c) ** 2))


def make(kind, fs=96e3, n=1 << 16, snr=20):
    if kind in DV:
        return digital_voice(kind, fs=fs, seconds=n / fs, snr=snr, seed=11)
    if kind == "LORA":
        return lora(7, 125e3, fs=fs, n=n, snr=snr, seed=11)
    t = np.arange(n) / fs
    if kind == "CW":
        x = np.exp(1j * 2 * np.pi * 50 * t)
    elif kind == "AM":
        x = (1 + 0.7 * _speech(n, fs, 4500)) + 0j
    elif kind == "NFM":
        x = np.exp(1j * 2 * np.pi * 3e3 * np.cumsum(_speech(n, fs)) / fs)
    elif kind == "WFM":
        fs2 = fs if fs >= 500e3 else 960e3
        t2 = np.arange(n) / fs2
        m = 0.6 * np.sin(2 * np.pi * 1e3 * t2) + 0.4 * _speech(n, fs2, 15000)
        return _noise(np.exp(1j * 2 * np.pi * 75e3 * np.cumsum(m) / fs2), snr), fs2
    elif kind == "USB":
        a = _speech(n, fs)
        x = np.fft.ifft(np.fft.fft(a) * (np.fft.fftfreq(n) > 0) * 2)
    elif kind == "LSB":
        a = _speech(n, fs)
        x = np.fft.ifft(np.fft.fft(a) * (np.fft.fftfreq(n) < 0) * 2)
    elif kind in ("2FSK", "4FSK"):
        m = 2 if kind == "2FSK" else 4
        baud, shift = 1200, 1000
        sps = int(fs / baud)
        sym = rng.integers(0, m, n // sps + 1)
        f = (np.repeat(sym, sps)[:n] - (m - 1) / 2) * shift
        x = np.exp(1j * 2 * np.pi * np.cumsum(f) / fs)
    elif kind == "BPSK":
        x = linear(PSK(2), 4800, fs, n)
    elif kind == "QPSK":
        x = linear(PSK(4), 4800, fs, n)
    elif kind == "8PSK":
        x = linear(PSK(8), 4800, fs, n)
    elif kind == "16QAM":
        x = linear(QAM(16), 4800, fs, n)
    elif kind == "64QAM":
        x = linear(QAM(64), 4800, fs, n)
    elif kind == "OFDM":
        nfft, ncp = 256, 32
        used = np.r_[np.arange(-100, 0), np.arange(1, 101)]
        out = []
        while sum(len(o) for o in out) < n:
            X = np.zeros(nfft, complex)
            X[used % nfft] = QAM(16)[rng.integers(0, 16, len(used))]
            s = np.fft.ifft(X)
            out.append(np.r_[s[-ncp:], s])
        x = np.concatenate(out)[:n]
    else:
        raise ValueError(kind)
    return _noise(x, snr), fs


# ---- digital voice systems: real frame sync words at the right spacing, random payload
DV = {  # system: (sync word key in syncid.WORDS (system, variant), deviation Hz for a +3 symbol)
    "DMR": (("DMR", "BS voice"), 1944.0),
    "P25": (("P25 Phase 1", "frame sync"), 1800.0),
    "YSF": (("System Fusion (YSF)", "frame sync"), 2400.0),
    "M17": (("M17", "LSF/stream"), 2400.0),
    "NXDN48": (("NXDN", "NXDN48 FSW"), 1050.0),
    "NXDN96": (("NXDN", "NXDN96 FSW"), 2400.0),
    "DSTAR": (("D-STAR", "frame sync"), 1200.0),
}


def digital_voice(system, fs=48e3, seconds=0.5, snr=20, invert=False, seed=None):
    """FM-modulated 4-FSK (or GMSK for D-STAR) carrying `system`'s real sync word every frame."""
    from .syncid import WORDS
    r = np.random.default_rng(seed)
    key, dev3 = DV[system]
    w = next(x for x in WORDS if (x.system, x.variant) == key)
    nsym = int(seconds * w.baud) + w.period
    levels = np.array([-3.0, -1.0, 1.0, 3.0]) if w.levels == 4 else np.array([-1.0, 1.0])
    sym = levels[r.integers(0, len(levels), nsym)]
    start = int(r.integers(0, w.period))                      # the capture starts mid-frame
    for i in range(start, nsym - len(w.symbols), w.period):
        sym[i:i + len(w.symbols)] = w.symbols
    sps = fs / w.baud
    t_idx = (np.arange(int(nsym * sps)) / sps).astype(int)
    f = sym[t_idx] * (dev3 / (3.0 if w.levels == 4 else 1.0))
    k = max(1, int(sps / 2))
    f = np.convolve(np.convolve(f, np.ones(k) / k, "same"), np.ones(k) / k, "same")   # pulse shaping
    if invert:
        f = -f
    x = np.exp(1j * 2 * np.pi * np.cumsum(f) / fs)
    n = int(seconds * fs)
    return _noise(x[:n], snr), fs


def lora(sf=7, bw=125e3, fs=500e3, n=1 << 16, snr=15, seed=None):
    """LoRa-style chirp spread spectrum: up-chirps with a random cyclic shift per symbol."""
    r = np.random.default_rng(seed)
    N = 2 ** sf
    sps = int(round(fs * N / bw))
    t = np.arange(sps) / fs
    T = sps / fs
    f = np.concatenate([bw * ((t / T + r.integers(0, N) / N) % 1.0) - bw / 2
                        for _ in range(n // sps + 1)])[:n]
    return _noise(np.exp(1j * 2 * np.pi * np.cumsum(f) / fs), snr), fs   # phase continuous, as on air


ALL = ["CW", "AM", "NFM", "WFM", "USB", "LSB", "2FSK", "4FSK", "BPSK", "QPSK", "8PSK", "16QAM", "64QAM", "OFDM"]
