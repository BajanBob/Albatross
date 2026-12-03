"""The processing engine: source -> GPU -> spectrum / detections / demod.

Runs in a background thread with a plain loop. On Jetson Thor the same
stages run as Holoscan operators (see holoscan_app.py) — this loop is the
portable fallback and what the web UI talks to.
"""
import threading
import time
import numpy as np

from .backend import to_device, to_host
from .dsp import Spectrum, Channel, FMDemod, detect
from .classify import Classifier
from .bandplan import plan


class Engine:
    def __init__(self, source, fft_size=4096, region="ITU2", country=None):
        self.src = source
        self.fs = source.sample_rate
        self.spectrum = Spectrum(fft_size)
        self.bands = plan(region, country)
        self.classifier = Classifier(self.bands)
        self.block = max(fft_size * 16, int(self.fs / 25))  # ~25 updates/s
        self.lock = threading.Lock()
        self.latest_row = None
        self.detections = []
        self.floor = -100.0
        self.audio_q = []
        self.demod_cfg = None
        self._chan = self._fm = None
        self.running = False
        self.stats = {"blocks": 0, "proc_ms": 0.0}

    # --- control -----------------------------------------------------------
    def tune(self, freq_hz):
        with self.lock:
            self.src.tune(freq_hz)
            self.spectrum.state = None

    def set_demod(self, freq_hz, mode="nfm"):
        with self.lock:
            if freq_hz is None:
                self.demod_cfg, self._chan, self._fm = None, None, None
                return
            off = freq_hz - self.src.center_freq
            nfm = mode == "nfm"
            bw = 16e3 if nfm else 200e3
            mid = 48e3 * (5 if nfm else 5)  # intermediate rate: 240 kHz
            self._chan = Channel(self.fs, off, bw, mid)
            self._fm = FMDemod(self._chan.fs_out, 48000, 75e-6 if not nfm else 0, nfm=nfm)
            self.demod_cfg = {"freq": freq_hz, "mode": mode}

    # --- loop --------------------------------------------------------------
    def start(self):
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.running = False

    def _run(self):
        last_det = 0.0
        while self.running:
            iq_host = self.src.read(self.block)
            t0 = time.perf_counter()
            with self.lock:
                iq = to_device(iq_host)                 # one upload; stays on GPU
                spec = self.spectrum(iq)
                row = to_host(spec).astype(np.float32)
                if self._chan is not None:
                    audio = self._fm(self._chan(iq))
                    self.audio_q.append(np.clip(audio * 32767, -32768, 32767).astype(np.int16))
                    if len(self.audio_q) > 20:
                        self.audio_q = self.audio_q[-20:]
                now = time.time()
                if now - last_det > 0.5:
                    dets, floor = detect(spec, self.fs, self.src.center_freq)
                    self.detections = [self.classifier(d) for d in sorted(dets, key=lambda d: -d["snr"])[:40]]
                    self.floor = floor
                    last_det = now
                self.latest_row = row
            self.stats["blocks"] += 1
            self.stats["proc_ms"] = 0.9 * self.stats["proc_ms"] + 0.1 * (time.perf_counter() - t0) * 1e3

    def take_audio(self):
        with self.lock:
            q, self.audio_q = self.audio_q, []
        return np.concatenate(q) if q else None
