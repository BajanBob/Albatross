"""The processing engine: source -> GPU -> spectrum / detections / ID / demod.

Three loops:
  * stream loop    - every block: spectrum row, demod audio
  * detect         - twice a second: find signals above the noise floor
  * identify loop  - background: channelise the strongest signals out of a
                     GPU ring buffer and run modulation recognition on each

On Jetson Thor the same stages also run as Holoscan operators
(holoscan_app.py); this loop is the portable path the web UI talks to.
"""
import socket
import threading
import time
import numpy as np

from .backend import xp, to_device, to_host
from .dsp import Spectrum, Channel, detect
from .demod import Demodulator, MODES
from .ident import identify_signal
from .classify import Classifier
from .bandplan import plan
from .analyst import Analyst

AUTO_DEMOD = {
    "AM": "AM", "ASK": "AM", "CW": "CW", "NFM": "NFM", "WFM": "WFM", "DSB-SC": "DSB",
    "2-FSK": "NFM", "4-FSK": "NFM", "8-FSK": "NFM",
}
DIGITAL_VOICE = ("DMR", "P25 Phase 1", "System Fusion (YSF)", "NXDN", "M17", "D-STAR")


def auto_mode(label, freq, system=None):
    if system in DIGITAL_VOICE:
        return "DISC"                       # raw discriminator for DSD-FME / OP25 / MMDVM
    if label.startswith("SSB"):
        return "LSB" if freq < 10e6 else "USB"
    for k, v in AUTO_DEMOD.items():
        if label.startswith(k):
            return v
    return "AM"


class Engine:
    def __init__(self, source, fft_size=4096, region="ITU2", country=None, audio_udp=None,
                 identify_n=8, disc_tcp=None):
        self.src = source
        self.fs = source.sample_rate
        self.spectrum = Spectrum(fft_size)
        self.bands = plan(region, country)
        self.classifier = Classifier(self.bands)
        self.analyst = Analyst(self.bands)
        self.block = max(fft_size * 16, int(self.fs / 25))  # ~25 updates/s
        # ~0.5 s of IQ kept on the GPU: enough for repeated sync words (D-STAR repeats every 420 ms)
        self.ring_len = max(4, int(0.5 * self.fs / self.block) + 1)
        self.ring = []
        self.lock = threading.Lock()
        self.latest_row = None
        self.detections = []
        self.ids = {}  # rounded freq -> modrec result
        self.floor = -100.0
        self.audio_q = []
        self.demod_cfg = None
        self._chan = self._dem = None
        self.identify_n = identify_n
        self.running = False
        self.stats = {"blocks": 0, "proc_ms": 0.0, "id_ms": 0.0}
        self.udp = None
        if audio_udp:
            host, port = audio_udp.rsplit(":", 1)
            self.udp = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM), (host, int(port)))
        self.tcp_clients = []
        if disc_tcp:
            self._start_tcp(disc_tcp)

    def _start_tcp(self, where):
        """Audio server in the SDR++ style: decoders such as DSD-FME (`-i tcp`) connect and receive the
        demodulated audio as 48 kHz s16le mono. Choose mode DISC for the raw discriminator."""
        host, port = where.rsplit(":", 1) if ":" in where else ("127.0.0.1", where)
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, int(port)))
        srv.listen(4)
        self.tcp_addr = f"{host}:{port}"

        def accept():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                c.settimeout(0.2)
                with self.lock:
                    self.tcp_clients.append(c)
        threading.Thread(target=accept, daemon=True).start()

    # --- control -----------------------------------------------------------
    def tune(self, freq_hz):
        with self.lock:
            self.src.tune(freq_hz)
            self.spectrum.state = None
            self.ring, self.ids = [], {}

    def set_demod(self, freq_hz, mode="NFM"):
        with self.lock:
            if freq_hz is None:
                self.demod_cfg, self._chan, self._dem = None, None, None
                return
            mode = mode.upper()
            if mode == "AUTO":
                near = min(self.detections, key=lambda d: abs(d["freq"] - freq_hz), default=None)
                close = near if near and abs(near["freq"] - freq_hz) < 25e3 else {}
                mode = auto_mode(close.get("mod", ""), freq_hz, close.get("system"))
            bw, _ = MODES[mode]
            fs_ch = 240e3 if mode == "WFM" else 48e3          # DISC: 48 kHz, as DSD-FME expects
            self._chan = Channel(self.fs, freq_hz - self.src.center_freq, bw, fs_ch)
            self._dem = Demodulator(mode, self._chan.fs_out)
            self.demod_cfg = {"freq": freq_hz, "mode": mode}

    # --- loops -------------------------------------------------------------
    def start(self):
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._identify_loop, daemon=True).start()

    def stop(self):
        self.running = False

    def _run(self):
        last_det = 0.0
        while self.running:
            iq_host = self.src.read(self.block)
            t0 = time.perf_counter()
            with self.lock:
                iq = to_device(iq_host)                 # one upload; stays on GPU
                self.ring.append(iq)
                if len(self.ring) > self.ring_len:
                    self.ring.pop(0)
                spec = self.spectrum(iq)
                row = to_host(spec).astype(np.float32)
                if self._chan is not None:
                    audio = self._dem(self._chan(iq))
                    pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
                    self.audio_q.append(pcm)
                    if len(self.audio_q) > 20:
                        self.audio_q = self.audio_q[-20:]
                    if self.udp:
                        for i in range(0, len(pcm), 512):  # small datagrams
                            self.udp[0].sendto(pcm[i:i + 512].tobytes(), self.udp[1])
                    for c in list(self.tcp_clients):
                        try:
                            c.sendall(pcm.tobytes())
                        except OSError:                    # decoder went away
                            self.tcp_clients.remove(c)
                            c.close()
                now = time.time()
                if now - last_det > 0.5:
                    dets, floor = detect(spec, self.fs, self.src.center_freq)
                    dets = [self.classifier(d) for d in sorted(dets, key=lambda d: -d["snr"])[:40]]
                    for d in dets:
                        r = self._lookup_id(d["freq"])
                        if r:
                            d["mod"], d["conf"], d["params"] = r["mod"], r["conf"], r["params"]
                            for k in ("system", "system_detail", "designator", "designator_source"):
                                if k in r:
                                    d[k] = r[k]
                    self.detections, self.floor = dets, floor
                    self.analyst.observe(dets, self.src.center_freq)
                    last_det = now
                self.latest_row = row
            self.stats["blocks"] += 1
            self.stats["proc_ms"] = 0.9 * self.stats["proc_ms"] + 0.1 * (time.perf_counter() - t0) * 1e3

    def _lookup_id(self, f):
        for k, r in self.ids.items():
            if abs(k - f) < max(2e3, r["params"].get("obw_hz", 0) / 2):
                return r
        return None

    def _identify_loop(self):
        """Channelise each strong signal out of the ring buffer and identify it."""
        while self.running:
            time.sleep(1.0)
            with self.lock:
                if len(self.ring) < self.ring_len or not self.detections:
                    continue
                iq = xp.concatenate(self.ring)
                center = self.src.center_freq
                # round-robin: signals never identified (or identified longest ago) first
                now = time.time()
                dets = sorted(self.detections,
                              key=lambda d: (self._lookup_id(d["freq"]) or {}).get("t", 0))[: self.identify_n]
            t0 = time.perf_counter()
            new = {}
            for d in dets:
                bw = max(d["bw"] * 1.6, 3e3)
                fs_ch = min(self.fs, max(24e3, 2.5 * bw))
                try:
                    ch = Channel(self.fs, d["freq"] - center, bw, fs_ch)
                    y = ch(iq)[256:]  # skip filter warm-up
                    if len(y) < 2048:
                        continue
                    r = identify_signal(y, ch.fs_out)
                    r["t"] = time.time()
                    new[round(d["freq"], -2)] = r
                except Exception as e:  # never let one odd signal stop the loop
                    print(f"[albatross] identify {d['freq']/1e6:.4f} MHz: {e}")
            with self.lock:
                if center == self.src.center_freq:
                    for k in [k for k in self.ids if any(abs(k - f) < 2e3 for f in new)]:
                        del self.ids[k]
                    self.ids.update(new)
                    for k in [k for k, r in self.ids.items() if now - r["t"] > 60]:
                        del self.ids[k]
            self.stats["id_ms"] = (time.perf_counter() - t0) * 1e3

    def take_audio(self):
        with self.lock:
            q, self.audio_q = self.audio_q, []
        return np.concatenate(q) if q else None
