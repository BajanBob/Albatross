"""The analyst: tracks emitters over time and writes spectrum reports.

Without an LLM it produces a deterministic report: active emitters, what
is new, what is outside known allocations, and unidentified signals.

With an LLM it hands the same structured evidence to a local model and asks
for an analyst-style assessment. Any OpenAI-compatible endpoint works; on
Jetson Thor run one on the device itself so nothing leaves the box:

  NVIDIA NIM / TensorRT-LLM, llama.cpp server, vLLM, Ollama ...
  ALBATROSS_LLM_URL=http://localhost:8000/v1  ALBATROSS_LLM_MODEL=<name>
"""
import json
import os
import threading
import time
import urllib.request

from .bandplan import label

SYSTEM = (
    "You are a radio-frequency spectrum analyst. You receive JSON describing emitters a "
    "receive-only SDR has observed: frequency, bandwidth, SNR, estimated modulation and "
    "parameters, band allocation, first/last seen and hit counts. Write a concise report: "
    "1) overall picture, 2) notable or new emitters, 3) signals outside their expected "
    "allocation or unidentified, 4) suggested next steps (what to tune, which mode, which "
    "external decoder). Base every statement on the data; say when confidence is low. "
    "Do not speculate about identities of private individuals."
)


class Analyst:
    def __init__(self, bands):
        self.bands = bands
        self.emitters = {}  # key: freq rounded to 1 kHz
        self.lock = threading.Lock()
        self.last_llm = None

    def observe(self, dets, center):
        now = time.time()
        with self.lock:
            for d in dets:
                # same emitter if within half its bandwidth (wide signals' peaks wander)
                key = next((k for k, e in self.emitters.items()
                            if abs(e["freq"] - d["freq"]) < max(1e3, d["bw"] / 2)), round(d["freq"] / 1e3))
                e = self.emitters.get(key)
                if e is None:
                    e = self.emitters[key] = {"freq": d["freq"], "first": now, "hits": 0,
                                              "band": d.get("band") or label(d["freq"], self.bands)}
                e.update(last=now, bw=d["bw"], snr=round(d["snr"], 1))
                e["hits"] += 1
                if "mod" in d:
                    e["mod"], e["conf"], e["params"] = d["mod"], d["conf"], d.get("params", {})
                    for k in ("system", "designator"):
                        if k in d:
                            e[k] = d[k]
            # forget emitters not seen for 10 minutes
            for k in [k for k, e in self.emitters.items() if now - e["last"] > 600]:
                del self.emitters[k]

    def snapshot(self):
        now = time.time()
        with self.lock:
            out = []
            for e in sorted(self.emitters.values(), key=lambda e: e["freq"]):
                out.append({
                    "freq_mhz": round(e["freq"] / 1e6, 5), "bw_khz": round(e["bw"] / 1e3, 1),
                    "snr_db": e["snr"], "mod": e.get("mod", "not yet identified"),
                    "conf": e.get("conf"), "params": e.get("params", {}),
                    "system": e.get("system"), "designator": e.get("designator"),
                    "band": e["band"] or "outside listed allocations",
                    "age_s": round(now - e["first"]), "last_seen_s": round(now - e["last"]),
                    "hits": e["hits"],
                })
        return out

    def report(self):
        em = self.snapshot()
        active = [e for e in em if e["last_seen_s"] < 10]
        new = [e for e in active if e["age_s"] < 60]
        odd = [e for e in active if e["band"] == "outside listed allocations"]
        unknown = [e for e in active if e["mod"] in ("Unknown", "not yet identified")]

        def line(e):
            sysn = f"  {e['system']}" if e.get("system") else ""
            em = f"  {e['designator']}" if e.get("designator") else ""
            return f"{e['freq_mhz']:.5f} MHz  {e['mod']}{sysn}{em}  {e['bw_khz']} kHz  {e['snr_db']} dB  [{e['band']}]"

        parts = [f"Active emitters: {len(active)} (tracked in last 10 min: {len(em)})"]
        for title, group in (("New in the last minute", new), ("Outside listed allocations", odd),
                             ("Not yet identified", unknown)):
            if group:
                parts.append(f"\n{title}:")
                parts += ["  " + line(e) for e in group[:15]]
        if active:
            parts.append("\nStrongest:")
            parts += ["  " + line(e) for e in sorted(active, key=lambda e: -e["snr_db"])[:10]]
        return {"text": "\n".join(parts), "emitters": em, "llm": self._llm(em)}

    def _llm(self, emitters):
        url = os.environ.get("ALBATROSS_LLM_URL")
        if not url or not emitters:
            return None
        body = {
            "model": os.environ.get("ALBATROSS_LLM_MODEL", "default"),
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": json.dumps(emitters[:80])}],
            "temperature": 0.2, "max_tokens": 700,
        }
        req = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json",
                                      "Authorization": "Bearer " + os.environ.get("ALBATROSS_LLM_KEY", "none")})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except Exception as e:
            return f"(LLM unavailable: {e})"
