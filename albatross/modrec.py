"""Automatic modulation recognition (AMR) and signal measurement.

Expert-feature classifier that runs on the GPU (all FFTs/moments on `xp`):

  * envelope statistics      - constant-envelope (FM/FSK/PSK) vs amplitude modes
  * power-law spectral lines - x^1 carrier (AM/CW), x^2 (BPSK/DSB-SC),
                               x^4 (QPSK/QAM), x^8 (8PSK)
  * cyclostationary feature  - symbol rate from the |x|^2 spectrum
  * 4th-order cumulants      - C42 separates QPSK / 16QAM / 64QAM
  * instantaneous frequency  - FM deviation, FSK tone count and shift
  * Gaussianity + flatness   - OFDM / spread-spectrum / noise-like

It returns a label, a confidence and measured parameters. When a trained
network is configured (ALBATROSS_MODEL, see classify.py) its answer is
combined with this one; this classifier always runs as the explainable
baseline.
"""
import math
import numpy as np
from .backend import xp, to_host


def _line_frac(z):
    """Share of total power in the strongest spectral line (+-2 bins) of z.
    ~1 for a pure tone, ~0 for anything spread. Scale-free, so it works for
    narrow and wide signals alike."""
    s = xp.abs(xp.fft.fft(z)) ** 2
    k = int(xp.argmax(s))
    n = len(s)
    idx = xp.asarray([(k + i) % n for i in range(-2, 3)])
    return float(xp.sum(s[idx]) / (xp.sum(s) + 1e-30)), k


def _count_peaks(hist, rel=0.25):
    h = hist / (hist.max() + 1e-12)
    peaks = [i for i in range(1, len(h) - 1) if h[i] > rel and h[i] >= h[i - 1] and h[i] > h[i + 1]]
    # merge peaks closer than 3 bins
    merged = []
    for p in peaks:
        if merged and p - merged[-1] < 3:
            if h[p] > h[merged[-1]]:
                merged[-1] = p
        else:
            merged.append(p)
    return merged


def _symbol_rate(x, fs):
    """Cyclic feature: line in the spectrum of |x|^2 (away from DC)."""
    e = xp.abs(x) ** 2
    e = e - xp.mean(e)
    s = xp.abs(xp.fft.rfft(e * xp.hanning(len(e)))) ** 2
    n = len(e)
    lo = max(3, int(50 * n / fs))  # ignore < 50 Bd
    seg = s[lo:]
    k = int(xp.argmax(seg)) + lo
    ratio = float(s[k]) / (float(xp.median(seg)) + 1e-30)
    return k * fs / n, 10 * math.log10(ratio + 1e-12)


def _isolate(x, fs):
    """Band-pass to the occupied band and re-centre it on 0 Hz.
    Returns the cleaned signal, occupied bandwidth and in-band SNR (linear)."""
    n = len(x)
    X = xp.fft.fft(x)
    P = to_host(xp.abs(X) ** 2)
    k = max(1, n // 512)
    Ps = np.convolve(P, np.ones(k) / k, mode="same")
    floor = np.percentile(Ps, 10) + 1e-30
    mask = Ps > max(floor * 10 ** 0.8, Ps.max() * 10 ** -3.5)  # >8 dB over floor and within 35 dB of peak
    if mask.sum() < 3:
        return x, fs, 1.0
    # keep the largest contiguous occupied region (in fftshift order) plus margin
    ms = np.fft.fftshift(mask)
    runs, i = [], 0
    while i < n:
        if ms[i]:
            j = i
            gap = 0
            while j < n and gap < max(4, n // 200):
                gap = 0 if ms[j] else gap + 1
                j += 1
            runs.append((i, j - gap))
            i = j
        else:
            i += 1
    Pss = np.fft.fftshift(Ps)
    a, b = max(runs, key=lambda r: Pss[r[0]:r[1]].sum())
    # pull in neighbouring occupied regions (e.g. AM sidebands beside the carrier)
    grow = True
    while grow:
        grow = False
        reach = max(n // 64, 2 * (b - a))
        for r0, r1 in runs:
            if (r0 < a or r1 > b) and r1 >= a - reach and r0 <= b + reach:
                a, b, grow = min(a, r0), max(b, r1), True
    w = b - a
    a, b = max(0, a - w // 10 - 2), min(n, b + w // 10 + 2)
    keep = np.zeros(n, bool)
    keep[a:b] = True
    keep = np.fft.ifftshift(keep)
    sig_p = P[keep].sum() - floor * keep.sum()
    snr = max(sig_p / (floor * keep.sum()), 1e-3)
    Xk = X * xp.asarray(keep)
    centre = ((a + b) / 2 - n / 2)
    shift = int(round(centre))
    y = xp.fft.ifft(xp.roll(Xk, -shift))
    obw = (b - a) * fs / n / 1.2
    return y, obw, snr


def chirp_params(inst_f, fs, obw):
    """LoRa-style chirp spread spectrum: the instantaneous frequency sweeps linearly across the band and
    wraps. Tries several averaging spans (spreading factors from 6 to 12 span 64x in symbol length) and
    returns (fraction of the time the frequency is on one steady sweep, sweep rate Hz/s)."""
    if len(inst_f) < 1024 or obw < 5e3:
        return 0.0, 0.0
    best = (0.0, 0.0)
    lo_f, hi_f = np.percentile(inst_f, [2, 98])
    span = max(hi_f - lo_f, 1.0)                             # the swept band, robust to spectral skirts
    base = max(1.0, fs / span)
    obw = span
    for mult in (2, 4, 8, 16, 32, 64, 128, 256):
        W = int(base * mult)
        if 8 * W > len(inst_f):
            break
        f = np.convolve(inst_f, np.ones(W) / W, mode="valid")
        d = f[W:] - f[:-W]
        pos = np.mean(d > 0) >= 0.5
        side = d[d > 0] if pos else d[d < 0]
        if side.size < 16:
            continue
        med = float(np.median(side))
        if abs(med) < 0.05 * obw:                            # too little sweep in one span to be a chirp
            continue
        on = float(np.mean(np.abs(d - med) < 0.25 * abs(med)))
        if on > best[0]:
            best = (on, med * fs / W)
    return best


def ofdm_symbol(x, fs, obw):
    """Cyclic-prefix OFDM: the signal correlates with itself one useful-symbol time (Tu) later.
    Returns (Tu seconds, correlation strength) or (0, 0)."""
    n = len(x)
    if n < 4096:
        return 0.0, 0.0
    X = xp.fft.fft(x, 2 * n)
    r = to_host(xp.abs(xp.fft.ifft(xp.abs(X) ** 2))[: n // 2])
    r = r / (r[0] + 1e-30)
    kmin = int(8 * fs / max(obw, 1.0))
    if kmin >= len(r) - 8:
        return 0.0, 0.0
    seg = r[kmin:]
    k = int(np.argmax(seg))
    peak = float(seg[k])
    if peak > 0.05 and peak > 4 * float(np.median(seg)):
        return (kmin + k) / fs, peak
    return 0.0, 0.0


def classify_iq(x, fs, bw_hint=None):
    """x: complex baseband (xp array) containing the signal; fs its sample rate."""
    x, obw, snr = _isolate(x, fs)
    p = float(xp.mean(xp.abs(x) ** 2)) + 1e-30
    x = x / math.sqrt(p)
    n = len(x)
    env = xp.abs(x)
    cv = float(xp.std(env) / (xp.mean(env) + 1e-12))
    env_kurt = float(xp.mean((env - xp.mean(env)) ** 4) / (xp.var(env) ** 2 + 1e-12))

    # instantaneous frequency, lightly smoothed against noise
    d = xp.angle(x[1:] * xp.conj(x[:-1])) * fs / (2 * math.pi)
    L = int(max(1, min(64, fs / max(obw, 1) / 2)))
    inst_f = to_host(xp.convolve(d, xp.ones(L) / L, mode="same")) if L > 1 else to_host(d)
    f_std = float(np.std(inst_f))

    l1, _ = _line_frac(x)
    l2, _ = _line_frac(x ** 2)
    l4, _ = _line_frac(x ** 4)
    l8, _ = _line_frac(x ** 8)
    baud, baud_snr = _symbol_rate(x, fs)

    S = to_host(xp.abs(xp.fft.fft(x)) ** 2)
    band = np.fft.fftshift(S)
    c = len(band) // 2
    half = int(obw / 2 / fs * n * 0.8)
    inner = band[c - half:c + half] + 1e-30 if half > 4 else band
    k = max(1, len(inner) // 64)
    inner = np.convolve(inner, np.ones(k) / k, mode="valid")
    flat = float(np.exp(np.mean(np.log(inner))) / np.mean(inner))

    params = {"obw_hz": round(obw), "snr_db": round(10 * math.log10(snr), 1), "env_cv": round(cv, 3),
              "lines": [round(l1, 3), round(l2, 3), round(l4, 3), round(l8, 3)]}
    LINE = 0.04  # share of power in one line that counts as a real line

    def out(label, conf, **extra):
        params.update(extra)
        return {"mod": label, "conf": round(conf, 2), "params": params}

    # expected envelope spread from noise alone at this SNR
    cv_noise = 1 / math.sqrt(2 * snr) if snr > 0 else 1.0
    const_env = cv < 0.06 + 2.5 * cv_noise

    # ---- constant envelope family: CW, chirp, FSK, FM -----------------
    if const_env:
        if l1 > 0.5 and f_std < max(60.0, 0.02 * obw):
            return out("CW / unmodulated carrier", 0.9)
        on, rate = chirp_params(inst_f, fs, obw)
        if on > 0.55 and obw > 5e3:
            lo_f, hi_f = np.percentile(inst_f, [2, 98])
            sweep = (hi_f - lo_f) / 0.96                     # the chirp bandwidth, not the skirts
            t_sym = sweep / abs(rate)                        # one symbol sweeps the whole bandwidth
            sf = int(round(math.log2(max(t_sym * sweep, 2))))
            return out("LoRa / chirp spread spectrum", round(min(0.95, on), 2), sweep_hz_per_s=round(rate),
                       chirp_bw_hz=round(sweep),
                       symbol_ms=round(t_sym * 1e3, 3), sf_est=sf, direction="up" if rate > 0 else "down")
        lo, hi = np.percentile(inst_f, [1, 99])
        hist, edges = np.histogram(inst_f, bins=64, range=(lo - 0.1 * (hi - lo), hi + 0.1 * (hi - lo)))
        hist = np.convolve(hist.astype(float), [0.25, 0.5, 0.25], mode="same")
        peaks = _count_peaks(hist, 0.3)
        if 2 <= len(peaks) <= 8:
            valley = min(hist[a:b + 1].min() for a, b in zip(peaks, peaks[1:])) / hist[peaks].max()
            if valley < 0.2:
                centres = [(edges[p] + edges[p + 1]) / 2 for p in peaks]
                shift = (max(centres) - min(centres)) / (len(peaks) - 1)
                q = np.digitize(inst_f, [(a + b) / 2 for a, b in zip(centres, centres[1:])])
                runs = np.diff(np.flatnonzero(np.diff(q)))
                runs = runs[runs > 2]
                if len(runs):
                    runs = runs[runs > 0.4 * np.median(runs)]
                baud_f = fs / np.percentile(runs, 10) if len(runs) > 10 else 0
                label = {2: "2-FSK", 4: "4-FSK", 8: "8-FSK"}.get(len(peaks), f"{len(peaks)}-FSK")
                return out(label, 0.8, shift_hz=round(shift), baud_est=round(baud_f))
        dev = f_std * math.sqrt(2)
        if obw > 60e3 or dev > 20e3:
            return out("WFM (broadcast FM)", 0.8, deviation_hz=round(dev))
        return out("NFM / analogue FM", 0.75, deviation_hz=round(dev))

    # ---- amplitude-varying family -------------------------------------
    if l1 > 0.25:
        en = to_host(env)
        off_frac = float(np.mean(en < 0.15 * np.median(en[en > np.median(en)])))
        if off_frac > 0.15:
            return out("ASK / OOK", 0.6, baud_est=round(baud))
        return out("AM (DSB with carrier)", 0.8)
    if l2 > 0.15 and l2 > l4:
        if baud_snr > 12:
            return out("BPSK", 0.8, baud_est=round(baud))
        return out("DSB-SC (suppressed carrier)", 0.55)
    if l4 > LINE:
        c42 = _c42_at_symbols(x, fs, baud) * (1 + 1 / snr) ** 2
        params["c42"] = round(c42, 2)
        if c42 < -0.85:
            return out("QPSK", 0.75, baud_est=round(baud))
        if c42 < -0.625:
            return out("16-QAM", 0.6, baud_est=round(baud))
        return out("64-QAM or higher", 0.5, baud_est=round(baud))
    if l8 > LINE:
        return out("8PSK", 0.65, baud_est=round(baud))
    if flat > 0.5 and env_kurt < 3.6 and obw > 10e3:
        tu, strength = ofdm_symbol(x, fs, obw)
        if tu:
            return out("OFDM", round(min(0.9, 0.6 + strength), 2), flatness=round(flat, 2),
                       useful_symbol_us=round(tu * 1e6, 1), subcarrier_spacing_hz=round(1 / tu, 1))
        return out("OFDM / spread-spectrum / noise-like", 0.55, flatness=round(flat, 2))
    if obw < 4.5e3:
        return out("SSB voice (USB/LSB)", 0.6, flatness=round(flat, 2))
    return out("Unknown", 0.2, flatness=round(flat, 2))


def _c42_at_symbols(x, fs, baud):
    """Normalised C42 sampled once per symbol at the timing phase with most energy."""
    sps = fs / max(baud, 1.0)
    if not (2.0 <= sps <= 64.0):
        y = x
    else:
        n_sym = int(len(x) / sps) - 2
        best, y = -1.0, x
        for ph in np.linspace(0, sps, 8, endpoint=False):
            idx = (ph + sps * np.arange(n_sym)).astype(np.int64)
            cand = x[xp.asarray(idx)]
            e = float(xp.mean(xp.abs(cand) ** 2))
            if e > best:
                best, y = e, cand
    # remove residual carrier offset using the 4th-power line
    z4 = xp.fft.fft(y ** 4)
    k = int(xp.argmax(xp.abs(z4)))
    f = (k if k < len(y) / 2 else k - len(y)) / len(y) / 4
    y = y * xp.exp(-2j * math.pi * f * xp.arange(len(y)))
    m2 = float(xp.mean(xp.abs(y) ** 2))
    c20 = complex(to_host(xp.mean(y ** 2)))
    m4 = float(xp.mean(xp.abs(y) ** 4))
    return (m4 - abs(c20) ** 2 - 2 * m2 ** 2) / (m2 ** 2 + 1e-12)
