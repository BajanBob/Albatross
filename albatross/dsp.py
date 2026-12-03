"""DSP kernels. All run on `xp` (CuPy on Thor, NumPy elsewhere)."""
import math
from .backend import xp


class Spectrum:
    """Windowed FFT power spectrum with exponential averaging."""

    def __init__(self, fft_size=4096, avg=0.6):
        self.n = fft_size
        self.win = xp.blackman(fft_size).astype(xp.float32)
        self.win_gain = float(xp.sum(self.win) ** 2)
        self.avg = avg
        self.state = None

    def __call__(self, iq):
        frames = iq[: (len(iq) // self.n) * self.n].reshape(-1, self.n)
        spec = xp.fft.fftshift(xp.fft.fft(frames * self.win, axis=1), axes=1)
        p = xp.mean(xp.abs(spec) ** 2, axis=0) / self.win_gain
        db = 10.0 * xp.log10(p + 1e-20)
        self.state = db if self.state is None else self.avg * self.state + (1 - self.avg) * db
        return self.state


def lowpass_taps(cutoff_norm, ntaps=129):
    """Windowed-sinc low-pass. cutoff_norm = cutoff / sample_rate."""
    n = xp.arange(ntaps) - (ntaps - 1) / 2
    h = 2 * cutoff_norm * xp.sinc(2 * cutoff_norm * n) * xp.hamming(ntaps)
    return (h / xp.sum(h)).astype(xp.float32)


def fft_filter(x, taps):
    """Linear convolution via FFT — fast on GPU for long blocks."""
    n = len(x) + len(taps) - 1
    nfft = 1 << (n - 1).bit_length()
    y = xp.fft.ifft(xp.fft.fft(x, nfft) * xp.fft.fft(taps, nfft))[: len(x)]
    return y


class Channel:
    """Digital down-converter: shift `offset_hz` to DC, filter, decimate.
    Keeps phase continuous across blocks."""

    def __init__(self, fs_in, offset_hz, bw_hz, fs_out):
        self.fs_in = fs_in
        self.decim = max(1, int(round(fs_in / fs_out)))
        self.fs_out = fs_in / self.decim
        self.offset = offset_hz
        self.taps = lowpass_taps(min(0.49, (bw_hz / 2) / fs_in), 257)
        self.phase = 0.0

    def __call__(self, iq):
        n = len(iq)
        ph = self.phase + 2 * math.pi * (-self.offset / self.fs_in) * xp.arange(n)
        self.phase = float((self.phase + 2 * math.pi * (-self.offset / self.fs_in) * n) % (2 * math.pi))
        mixed = iq * xp.exp(1j * ph).astype(xp.complex64)
        return fft_filter(mixed, self.taps)[:: self.decim]


class FMDemod:
    """Quadrature FM discriminator with de-emphasis, output at audio rate."""

    def __init__(self, fs_in, fs_audio=48000, deemph_us=75e-6, nfm=True):
        self.fs_in = fs_in
        self.decim = max(1, int(round(fs_in / fs_audio)))
        self.fs_audio = fs_in / self.decim
        self.prev = xp.asarray(0j, dtype=xp.complex64)
        self.taps = lowpass_taps(min(0.49, (4e3 if nfm else 15e3) / fs_in), 129)
        self.alpha = 1.0 - math.exp(-1.0 / (self.fs_audio * deemph_us)) if deemph_us else 1.0
        self.de_state = 0.0
        self.gain = 0.5 if nfm else 0.2

    def __call__(self, x):
        x = xp.concatenate([self.prev[None], x])
        self.prev = x[-1]
        d = xp.angle(x[1:] * xp.conj(x[:-1])).astype(xp.float32)
        a = fft_filter(d, self.taps).real[:: self.decim]
        # simple one-pole de-emphasis (on host, audio rate is tiny)
        from .backend import to_host
        a = to_host(a)
        out = a.copy()
        s = self.de_state
        al = self.alpha
        for i in range(len(a)):
            s += al * (a[i] - s)
            out[i] = s
        self.de_state = s
        out = out * self.gain
        # resample to exactly 48 kHz so the browser never drifts
        if abs(self.fs_audio - 48000) > 1:
            import numpy as np
            n_out = int(round(len(out) * 48000 / self.fs_audio))
            t = np.arange(n_out) * (self.fs_audio / 48000)
            out = np.interp(t, np.arange(len(out)), out).astype(np.float32)
        return out


def detect(spec_db, fs, center, threshold_db=10.0, min_bins=2):
    """Find signals above the noise floor. Returns list of dicts (host)."""
    from .backend import to_host
    db = to_host(spec_db)
    floor = float(sorted(db)[len(db) // 2])  # median noise floor
    above = db > floor + threshold_db
    n = len(db)
    bin_hz = fs / n
    out, i = [], 0
    while i < n:
        if above[i]:
            j, gap = i, 0
            while j < n and gap <= 2:  # bridge dips of up to 2 bins (OFDM ripple, FM nulls)
                gap = 0 if above[j] else gap + 1
                j += 1
            j -= gap
            if j - i >= min_bins:
                seg = db[i:j]
                k = i + int(seg.argmax())
                out.append({
                    "freq": center + (k - n / 2) * bin_hz,
                    "bw": (j - i) * bin_hz,
                    "snr": float(seg.max() - floor),
                })
            i = j
        else:
            i += 1
    return out, floor
