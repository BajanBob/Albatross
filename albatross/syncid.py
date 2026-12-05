"""Digital voice system identification by frame sync words.

The modulation recogniser (modrec.py) says *what* a signal is (2-FSK, 4-FSK, ...). Many digital voice
systems share the same modulation - DMR, P25 Phase 1, System Fusion (YSF) and M17 are all 4-FSK at
4800 symbols/s - so they can only be told apart by their frame sync words. This module FM-discriminates the
channel, slices symbols at each candidate rate and timing phase, and correlates against the published sync
words. A system is reported only when its sync word recurs at the right frame spacing, or a long sync
word matches almost perfectly.

Sync words (symbols, '+3/+1/-1/-3', dibit map 01=+3 00=+1 10=-1 11=-3) as published in the system
standards and as used by working open decoders (checked against DSD-FME and MMDVMHost):
  P25 Phase 1     0x5575F5FF77FF                   (TIA-102.BAAA)
  DMR             BS/MS voice/data, direct-mode TS1/TS2 (ETSI TS 102 361-1)
  System Fusion   0xD471C9634D                     (Yaesu C4FM)
  NXDN            FSW 0xCDF59                      (NXDN TS 1-A)
  M17             LSF 0x55F7, stream 0xFF5D, packet 0x75FF  (M17 spec)
  D-STAR          GMSK frame sync (DSD-FME DSTAR_SYNC, binary)
Identification only: nothing here decrypts or decodes voice.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .backend import to_host, xp

_LEVEL = {"01": 3, "00": 1, "10": -1, "11": -3}


def hex_symbols(h: str) -> np.ndarray:
    """Sync word in hex -> 4-FSK symbol levels."""
    bits = bin(int(h, 16))[2:].zfill(len(h) * 4)
    return np.array([_LEVEL[bits[i:i + 2]] for i in range(0, len(bits), 2)], dtype=float)


def dsd_symbols(s: str) -> np.ndarray:
    """DSD-style sync string ('1' = positive deviation, '3' = negative) -> +-3 levels."""
    return np.array([3.0 if c == "1" else -3.0 for c in s])


@dataclass(frozen=True)
class SyncWord:
    system: str
    variant: str
    baud: int
    symbols: np.ndarray
    period: int              # frame spacing in symbols: repeat hits fall on multiples of this
    min_hits: int            # hits needed at the right spacing (short words need more)
    levels: int = 4          # 4-FSK or 2 (binary GMSK/FSK)


def _w(system, variant, baud, sym, period, min_hits=2, levels=4):
    return SyncWord(system, variant, baud, np.asarray(sym, dtype=float), period, min_hits, levels)


WORDS = [
    _w("P25 Phase 1", "frame sync", 4800, hex_symbols("5575F5FF77FF"), 864),
    _w("DMR", "BS voice", 4800, hex_symbols("755FD7DF75F7"), 144),
    _w("DMR", "BS data", 4800, hex_symbols("DFF57D75DF5D"), 144),
    _w("DMR", "MS voice", 4800, hex_symbols("7F7D5DD57DFD"), 144),
    _w("DMR", "MS data", 4800, hex_symbols("D5D7F77FD757"), 144),
    _w("DMR", "direct TS1 voice", 4800, hex_symbols("5D577F7757FF"), 144),
    _w("DMR", "direct TS1 data", 4800, hex_symbols("F7FDD5DDFD55"), 144),
    _w("DMR", "direct TS2 voice", 4800, hex_symbols("7DFFD5F55D5F"), 144),
    _w("DMR", "direct TS2 data", 4800, hex_symbols("D7557F5FF7F5"), 144),
    _w("System Fusion (YSF)", "frame sync", 4800, hex_symbols("D471C9634D"), 480),
    _w("NXDN", "NXDN48 FSW", 2400, hex_symbols("CDF59"), 192, 3),
    _w("NXDN", "NXDN96 FSW", 4800, hex_symbols("CDF59"), 192, 3),
    # LSF (55F7) and stream (FF5D) are exact negatives of each other: one template, polarity unknowable
    _w("M17", "LSF/stream", 4800, hex_symbols("55F7"), 192, 4),
    _w("M17", "packet", 4800, hex_symbols("75FF"), 192, 4),
    _w("D-STAR", "frame sync", 4800, dsd_symbols("313131313133131113313111") / 3, 2016, 2, levels=2),
]
BAUDS = sorted({w.baud for w in WORDS})


def discriminate(y, fs: float) -> np.ndarray:
    """Instantaneous frequency (Hz) of complex baseband."""
    d = xp.angle(y[1:] * xp.conj(y[:-1])) * fs / (2 * math.pi)
    return to_host(d).astype(np.float64)


def symbol_streams(freq: np.ndarray, fs: float, baud: float, phases: int = 8):
    """Integrate-and-dump at `baud` for several timing phases. Yields (phase, symbols)."""
    sps = fs / baud
    if sps < 3:
        return
    k = max(1, int(round(sps * 0.6)))                       # average the middle of each symbol
    sm = np.convolve(freq, np.ones(k) / k, mode="same")
    n_sym = int((len(sm) - sps) / sps)
    for ph in np.linspace(0, sps, phases, endpoint=False):
        idx = (ph + sps / 2 + sps * np.arange(n_sym)).astype(np.int64)
        idx = idx[idx < len(sm)]
        yield ph, sm[idx]


def _norm_corr(s: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Pearson correlation of template t against every window of s."""
    L = len(t)
    if len(s) < L:
        return np.zeros(0)
    w = np.lib.stride_tricks.sliding_window_view(s, L)
    wc = w - w.mean(axis=1, keepdims=True)
    tc = t - t.mean()
    den = np.sqrt((wc ** 2).sum(axis=1) * (tc ** 2).sum()) + 1e-12
    return (wc @ tc) / den


def _peaks(c: np.ndarray, thr: float, sep: int):
    idx = np.flatnonzero(np.abs(c) >= thr)
    out = []
    for i in idx[np.argsort(-np.abs(c[idx]))]:
        if all(abs(i - j) >= sep for j in out):
            out.append(int(i))
    return sorted(out)


def _spaced(hits, period: int, tol: int = 1) -> int:
    """Largest set of hits whose gaps are all multiples of `period` (+-tol)."""
    best = 1 if hits else 0
    for a in hits:
        n = 1
        for b in hits:
            if b > a:
                r = (b - a) % period
                if min(r, period - r) <= tol:
                    n += 1
        best = max(best, n)
    return best


def identify(y, fs: float, min_corr: float | None = None) -> list[dict]:
    """Find digital voice systems in a channelised narrowband signal. Returns the confirmed systems,
    best first: {system, variant, baud, hits, corr, polarity, confidence}."""
    freq = discriminate(y, fs)
    freq = freq - np.median(freq)
    found = {}
    for baud in BAUDS:
        words = [w for w in WORDS if w.baud == baud]
        for _, s in symbol_streams(freq, fs, baud):
            for w in words:
                L = len(w.symbols)
                thr = min_corr or (0.93 if L <= 10 else 0.82)
                c = _norm_corr(s, w.symbols)
                if c.size == 0:
                    continue
                hits = _peaks(c, thr, L)
                if not hits:
                    continue
                spaced = _spaced(hits, w.period)
                peak = float(np.max(np.abs(c[hits])))
                strong_single = L >= 24 and peak >= (0.9 if w.levels == 2 else 0.95)
                if spaced < w.min_hits and not strong_single:
                    continue
                pol = "normal" if np.mean(c[hits]) > 0 else "inverted"
                if w.variant == "LSF/stream":
                    pol = "unknown"
                conf = min(0.99, 0.5 + 0.15 * spaced + 0.3 * (peak - thr) / (1 - thr))
                key = (w.system, w.variant)
                if key not in found or conf > found[key]["confidence"]:
                    found[key] = {"system": w.system, "variant": w.variant, "baud": baud, "hits": spaced,
                                  "corr": round(peak, 3), "polarity": pol, "confidence": round(conf, 2),
                                  "sync_len": L}
    # one entry per system: its best variant, plus the other variants seen
    by_sys = {}
    for r in sorted(found.values(), key=lambda r: -r["confidence"]):
        if r["system"] in by_sys:
            by_sys[r["system"]]["also"].append(r["variant"])
        else:
            by_sys[r["system"]] = {**r, "also": []}
    out = sorted(by_sys.values(), key=lambda r: -r["confidence"])
    # one channel carries one system: a long sync word (>= 20 symbols) found at a rate outranks systems
    # matched only by short words at the same rate, which random 4-FSK payload can imitate
    long_bauds = {r["baud"] for r in out if r["sync_len"] >= 20}
    out = [r for r in out if r["sync_len"] >= 20 or r["baud"] not in long_bauds]
    # two short-word systems at one rate: keep the one whose sync recurs far more often
    keep = []
    for r in out:
        rival = next((k for k in keep if k["baud"] == r["baud"] and k["sync_len"] < 20 and r["sync_len"] < 20), None)
        if rival and r["hits"] * 2 <= rival["hits"]:
            continue
        keep.append(r)
    return keep
