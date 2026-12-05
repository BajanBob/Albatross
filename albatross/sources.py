"""IQ sources. Each yields complex64 numpy blocks of `block` samples.

- HackRF / any SoapySDR device (Phase 1)
- IQ file replay (.cf32 / .cs8 / .cu8)
- Synthetic test signal (no hardware needed)

Phase 2 adds a 25 GbE / Holoscan Sensor Bridge source that writes straight
into GPU memory; it plugs in behind the same interface.
"""
import time
import numpy as np


class Source:
    sample_rate: float
    center_freq: float

    def read(self, block: int) -> np.ndarray:
        raise NotImplementedError

    def tune(self, freq_hz: float):
        self.center_freq = freq_hz

    def close(self):
        pass


class SyntheticSource(Source):
    """A test 'band' with one of every modulation Albatross identifies.

    Each signal is generated at its own rate and placed in the wideband
    spectrum by frequency-domain synthesis, so the scene loops seamlessly.
    """

    SCENE = [  # (kind, offset Hz, native sample rate, relative power dB)
        ("WFM", -3.6e6, 960e3, 0), ("AM", -2.9e6, 48e3, -6), ("NFM", -2.4e6, 48e3, -6),
        ("USB", -1.9e6, 24e3, -10), ("CW", -1.5e6, 24e3, -12), ("2FSK", -1.0e6, 48e3, -8),
        ("4FSK", -0.4e6, 48e3, -8), ("BPSK", 0.3e6, 48e3, -8), ("QPSK", 0.9e6, 48e3, -8),
        ("8PSK", 1.5e6, 48e3, -8), ("16QAM", 2.1e6, 48e3, -8), ("64QAM", 2.7e6, 48e3, -8),
        ("OFDM", 3.6e6, 192e3, -6),
        # digital voice systems (identified by their sync words) and a LoRa chirp signal
        ("DMR", -3.25e6, 48e3, -6), ("P25", -0.7e6, 48e3, -6), ("YSF", 0.6e6, 48e3, -6),
        ("M17", 1.2e6, 48e3, -6), ("NXDN48", 1.8e6, 48e3, -6), ("LORA", 3.15e6, 500e3, -4),
    ]

    def __init__(self, sample_rate=10e6, center_freq=145.0e6, seconds=0.4):
        from .testsignals import make
        self.sample_rate = sample_rate
        self.center_freq = center_freq
        fs = sample_rate
        n = int(seconds * fs)
        rng = np.random.default_rng(3)
        X = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * np.sqrt(n * 1.5e-3)
        for kind, off, fsn, pdb in self.SCENE:
            if abs(off) > 0.45 * fs or fsn > fs:
                continue
            m = int(seconds * fsn)
            x, _ = make(kind, fs=fsn, n=m, snr=40)
            x = x / np.sqrt(np.mean(np.abs(x) ** 2)) * 10 ** (pdb / 20)
            Y = np.fft.fftshift(np.fft.fft(x)) * (n / m)
            k0 = int(round(off / fs * n)) - m // 2
            idx = (np.arange(m) + k0) % n
            X[idx] += Y
        self.scene = np.fft.ifft(X).astype(np.complex64)
        self.pos = 0

    def read(self, block):
        idx = (np.arange(block) + self.pos) % len(self.scene)
        self.pos = (self.pos + block) % len(self.scene)
        time.sleep(block / self.sample_rate)  # pace like real hardware
        return self.scene[idx]


class FileSource(Source):
    def __init__(self, path, sample_rate, center_freq, fmt="cf32", loop=True):
        self.sample_rate = sample_rate
        self.center_freq = center_freq
        self.loop = loop
        dtype = {"cf32": np.complex64, "cs8": np.int8, "cu8": np.uint8}[fmt]
        raw = np.fromfile(path, dtype=dtype)
        if fmt == "cf32":
            self.data = raw
        else:
            f = raw.astype(np.float32)
            if fmt == "cu8":
                f -= 127.5
            self.data = ((f[0::2] + 1j * f[1::2]) / 128.0).astype(np.complex64)
        self.pos = 0

    def read(self, block):
        if self.pos + block > len(self.data):
            if not self.loop:
                raise EOFError
            self.pos = 0
        out = self.data[self.pos:self.pos + block]
        self.pos += block
        time.sleep(block / self.sample_rate)
        return out


class SoapySource(Source):
    """HackRF One, RTL-SDR, LimeSDR, USRP (UHD), etc. via SoapySDR."""

    def __init__(self, driver="hackrf", sample_rate=10e6, center_freq=145.0e6, gain=30.0, args=""):
        try:
            import SoapySDR  # type: ignore
        except ImportError:
            raise SystemExit(f"[albatross] '{driver}' needs SoapySDR, which isn't available in this build. "
                             "Use --source hackrf (built-in driver), synthetic or file, or run from source with SoapySDR installed.")
        from SoapySDR import SOAPY_SDR_RX, SOAPY_SDR_CF32  # type: ignore
        self._rx = SOAPY_SDR_RX
        kw = {"driver": driver}
        for kv in filter(None, args.split(",")):
            k, v = kv.split("=", 1)
            kw[k] = v
        self.dev = SoapySDR.Device(kw)
        self.dev.setSampleRate(SOAPY_SDR_RX, 0, sample_rate)
        self.dev.setFrequency(SOAPY_SDR_RX, 0, center_freq)
        self.dev.setGain(SOAPY_SDR_RX, 0, gain)
        self.sample_rate = self.dev.getSampleRate(SOAPY_SDR_RX, 0)
        self.center_freq = center_freq
        self.stream = self.dev.setupStream(SOAPY_SDR_RX, SOAPY_SDR_CF32)
        self.dev.activateStream(self.stream)

    def read(self, block):
        buf = np.empty(block, np.complex64)
        got = 0
        while got < block:
            sr = self.dev.readStream(self.stream, [buf[got:]], block - got, timeoutUs=1_000_000)
            if sr.ret > 0:
                got += sr.ret
            elif sr.ret < 0 and sr.ret != -4:  # -4 = overflow, tolerate
                raise IOError(f"readStream error {sr.ret}")
        return buf

    def tune(self, freq_hz):
        self.dev.setFrequency(self._rx, 0, freq_hz)
        self.center_freq = freq_hz

    def close(self):
        self.dev.deactivateStream(self.stream)
        self.dev.closeStream(self.stream)


class Translated(Source):
    """Wraps a source behind an up/down-converter so the UI shows true RF.

    lo_offset = displayed RF - hardware frequency. Examples:
      Ham-It-Up 125 MHz upconverter (HF -> VHF):  lo_offset = -125e6
      QO-100 / Ku LNB with 9.75 GHz LO:           lo_offset = +9750e6
    """

    def __init__(self, inner, lo_offset):
        self.inner, self.lo = inner, lo_offset
        self.sample_rate = inner.sample_rate

    @property
    def center_freq(self):
        return self.inner.center_freq + self.lo

    def read(self, block):
        return self.inner.read(block)

    def tune(self, freq_hz):
        self.inner.tune(freq_hz - self.lo)

    def close(self):
        self.inner.close()


def open_source(kind, **kw) -> Source:
    lo = kw.pop("lo_offset", 0.0) or 0.0
    if lo:
        kw["center_freq"] = kw.get("center_freq", 145e6) - lo
        return Translated(_open(kind, **kw), lo)
    return _open(kind, **kw)


def _open(kind, **kw) -> Source:
    if kind == "synthetic":
        return SyntheticSource(kw.get("sample_rate", 10e6), kw.get("center_freq", 145e6))
    if kind == "file":
        return FileSource(kw["path"], kw["sample_rate"], kw["center_freq"], kw.get("fmt", "cf32"))
    if kind == "hackrf":
        # prefer the built-in libhackrf driver; fall back to SoapySDR
        try:
            from .hackrf_native import HackRFSource
            return HackRFSource(kw.get("sample_rate", 10e6), kw.get("center_freq", 145e6), kw.get("gain", 30.0))
        except OSError as e:
            try:
                import SoapySDR  # type: ignore  # noqa: F401
            except ImportError:
                raise SystemExit(
                    f"[albatross] HackRF: {e}\n"
                    "  Linux:   sudo apt install libhackrf0   (and check the HackRF is plugged in)\n"
                    "  Windows: put hackrf.dll + libusb-1.0.dll next to Albatross.exe, or install PothosSDR")
            print(f"[albatross] native HackRF unavailable ({e}); trying SoapySDR")
    return SoapySource(kind, kw.get("sample_rate", 10e6), kw.get("center_freq", 145e6),
                       kw.get("gain", 30.0), kw.get("args", ""))
