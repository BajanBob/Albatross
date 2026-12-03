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
    """Noise plus a few carriers: NFM voice-like, narrow CW, a wide 'broadcast' FM."""

    def __init__(self, sample_rate=10e6, center_freq=145.0e6):
        self.sample_rate = sample_rate
        self.center_freq = center_freq
        self._n = 0
        self._rng = np.random.default_rng(1)

    def read(self, block):
        fs = self.sample_rate
        t = (np.arange(block) + self._n) / fs
        self._n += block
        x = (self._rng.standard_normal(block) + 1j * self._rng.standard_normal(block)) * 0.02
        # NFM carrier, 1 kHz tone, 5 kHz deviation
        f1 = 1.2e6
        x += 0.5 * np.exp(1j * (2 * np.pi * f1 * t + (5e3 / 1e3) * np.sin(2 * np.pi * 1e3 * t)))
        # CW carrier keyed on/off
        if int(time.time() * 4) % 2:
            x += 0.2 * np.exp(1j * 2 * np.pi * -2.3e6 * t)
        # Wide FM, 75 kHz deviation
        x += 0.3 * np.exp(1j * (2 * np.pi * -0.6e6 * t + (75e3 / 3e3) * np.sin(2 * np.pi * 3e3 * t)))
        time.sleep(block / fs)  # pace like real hardware
        return x.astype(np.complex64)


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


def open_source(kind, **kw) -> Source:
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
