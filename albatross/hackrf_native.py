"""Direct HackRF One source using libhackrf through ctypes.

No SoapySDR needed, so the packaged Windows/Linux builds can talk to a
HackRF out of the box once libhackrf is present:
  Linux:   sudo apt install libhackrf0   (or hackrf)
  Windows: put hackrf.dll (and its libusb-1.0.dll) next to Albatross.exe,
           or install PothosSDR / the HackRF tools so they are on PATH.
"""
import ctypes
import ctypes.util
import os
import queue
import sys
import numpy as np

from .sources import Source


class _Transfer(ctypes.Structure):
    _fields_ = [
        ("device", ctypes.c_void_p),
        ("buffer", ctypes.POINTER(ctypes.c_uint8)),
        ("buffer_length", ctypes.c_int),
        ("valid_length", ctypes.c_int),
        ("rx_ctx", ctypes.c_void_p),
        ("tx_ctx", ctypes.c_void_p),
    ]


_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(_Transfer))


def _load():
    here = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else __file__)
    names = ["hackrf.dll", "libhackrf.dll"] if os.name == "nt" else \
        ["libhackrf.so.0", "libhackrf.so", "libhackrf.dylib"]
    for n in names:
        for p in (os.path.join(here, n), n):
            try:
                return ctypes.CDLL(p)
            except OSError:
                pass
    found = ctypes.util.find_library("hackrf")
    if found:
        return ctypes.CDLL(found)
    raise OSError("libhackrf not found — install it (see albatross/hackrf_native.py)")


class HackRFSource(Source):
    def __init__(self, sample_rate=10e6, center_freq=145e6, gain=30.0, amp=False):
        L = self.L = _load()
        L.hackrf_open.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        L.hackrf_set_sample_rate.argtypes = [ctypes.c_void_p, ctypes.c_double]
        L.hackrf_set_freq.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        for f in ("hackrf_set_lna_gain", "hackrf_set_vga_gain", "hackrf_set_baseband_filter_bandwidth"):
            getattr(L, f).argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        L.hackrf_set_amp_enable.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        L.hackrf_compute_baseband_filter_bw.argtypes = [ctypes.c_uint32]
        L.hackrf_compute_baseband_filter_bw.restype = ctypes.c_uint32
        L.hackrf_start_rx.argtypes = [ctypes.c_void_p, _CB, ctypes.c_void_p]
        for f in ("hackrf_stop_rx", "hackrf_close"):
            getattr(L, f).argtypes = [ctypes.c_void_p]

        self._check(L.hackrf_init(), "init")
        self.dev = ctypes.c_void_p()
        self._check(L.hackrf_open(ctypes.byref(self.dev)), "open (is the HackRF plugged in?)")
        self.sample_rate = float(sample_rate)
        self.center_freq = float(center_freq)
        self._check(L.hackrf_set_sample_rate(self.dev, self.sample_rate), "sample rate")
        bw = L.hackrf_compute_baseband_filter_bw(int(self.sample_rate * 0.75))
        L.hackrf_set_baseband_filter_bandwidth(self.dev, bw)
        self.tune(center_freq)
        # split total gain between LNA (0-40, step 8) and VGA (0-62, step 2)
        lna = int(min(40, max(0, gain * 0.5)) // 8 * 8)
        vga = int(min(62, max(0, gain - lna)) // 2 * 2)
        L.hackrf_set_lna_gain(self.dev, lna)
        L.hackrf_set_vga_gain(self.dev, vga)
        L.hackrf_set_amp_enable(self.dev, 1 if amp else 0)

        self.q = queue.Queue(maxsize=256)
        self.buf = np.empty(0, np.complex64)
        self._cb = _CB(self._on_rx)  # keep a reference so it isn't collected
        self._check(L.hackrf_start_rx(self.dev, self._cb, None), "start rx")

    @staticmethod
    def _check(rc, what):
        if rc != 0:
            raise IOError(f"HackRF {what} failed (code {rc})")

    def _on_rx(self, t):
        tr = t.contents
        raw = np.ctypeslib.as_array(tr.buffer, shape=(tr.valid_length,)).view(np.int8).astype(np.float32)
        iq = ((raw[0::2] + 1j * raw[1::2]) / 128.0).astype(np.complex64)
        try:
            self.q.put_nowait(iq)
        except queue.Full:
            pass  # drop rather than stall the USB thread
        return 0

    def read(self, block):
        parts, have = [self.buf], len(self.buf)
        while have < block:
            c = self.q.get(timeout=5)
            parts.append(c)
            have += len(c)
        allx = np.concatenate(parts)
        self.buf = allx[block:]
        return allx[:block]

    def tune(self, freq_hz):
        self._check(self.L.hackrf_set_freq(self.dev, int(freq_hz)), "set freq")
        self.center_freq = float(freq_hz)

    def close(self):
        self.L.hackrf_stop_rx(self.dev)
        self.L.hackrf_close(self.dev)
        self.L.hackrf_exit()
