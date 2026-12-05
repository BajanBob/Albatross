"""Sweep the cross-carrier product code and draw the evidence plots.

    python tools/xcarrier_sim.py                 # full sweep (a few minutes on a laptop CPU)
    python tools/xcarrier_sim.py --quick         # smoke run

Writes research/xcarrier/: results.csv, user_rate.png, burst_success.png, REPORT.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from albatross import xcarrier as X  # noqa: E402

# Validated categorical palette (light surface), fixed order; contrast WARN -> direct labels + markers + table.
COLORS = {"none": "#257de0", "rs10_8": "#f47230", "rs10_7": "#00b894", "adaptive": "#f2a600"}
LABELS = {"none": "No cross-carrier code (10 data)", "rs10_8": "RS(10,8) across carriers",
          "rs10_7": "RS(10,7) across carriers", "adaptive": "Adaptive: NPR map picks carriers and (N,K) for 99% delivery"}
SHORT = {"none": "No outer code", "rs10_8": "RS(10,8)", "rs10_7": "RS(10,7)", "adaptive": "Adaptive"}
MARKERS = {"none": "o", "rs10_8": "s", "rs10_7": "^", "adaptive": "D"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def sweep(code, ch, grid, bursts, seed, fer_curve):
    rng = np.random.default_rng(seed)
    rows = []
    for e in grid:
        t = time.time()
        r = X.run_point(code, ch, float(e), bursts, fer_curve, rng)
        assert r["wrong_but_trusted"] == 0, "a wrong carrier block passed LDPC + CRC"
        for s in X.SCHEMES:
            rows.append({"ldpc_rate": round(code.rate, 3), "ebn0_db": float(e), "scheme": s,
                         "burst_success": r[s]["success"], "user_kbps": r[s]["user_bps"] / 1e3,
                         "carriers": r[s]["carriers"], "k": r[s]["k"], "carrier_fer": r["carrier_fer"],
                         "plan": json.dumps(r["plan"]) if s == "adaptive" else ""})
        print(f"  rate {code.rate:.2f}  Eb/N0 {e:5.1f} dB  carrier FER {r['carrier_fer']:.3f}  "
              + "  ".join(f"{SHORT[s]} {r[s]['user_bps'] / 1e3:6.1f} kb/s" for s in X.SCHEMES)
              + f"  ({time.time() - t:.1f}s)", flush=True)
    return rows


def plot(rows, out, key, ylabel, title, fname, pct=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rates = sorted({r["ldpc_rate"] for r in rows})
    fig, axes = plt.subplots(1, len(rates), figsize=(6.2 * len(rates), 5.2), sharey=True, dpi=140)
    axes = np.atleast_1d(axes)
    for ax, rate in zip(axes, rates):
        sub = [r for r in rows if r["ldpc_rate"] == rate]
        ends = []
        for s in X.SCHEMES:
            xs = [r["ebn0_db"] for r in sub if r["scheme"] == s]
            ys = [r[key] * (100 if pct else 1) for r in sub if r["scheme"] == s]
            ax.plot(xs, ys, color=COLORS[s], lw=2, marker=MARKERS[s], ms=6, mec="white", mew=1.5,
                    label=LABELS[s], solid_capstyle="round")
            ends.append([ys[-1], s, xs[-1]])
        top = 105 if pct else 370
        gap = top * 0.07                                           # spread end labels so none overlap
        ends.sort(key=lambda e: -e[0])
        for i in range(1, len(ends)):
            ends[i][0] = min(ends[i][0], ends[i - 1][0] - gap)
        for y, s, x in ends:                                       # direct labels in text ink
            ax.annotate(SHORT[s], (x, y), xytext=(8, 0), textcoords="offset points", va="center",
                        fontsize=8.5, color=INK)
        ax.set_ylim(-3 if pct else -10, top)
        ax.set_title(f"Inner LDPC rate {rate:.2f}", fontsize=10.5, color=INK, loc="left")
        ax.set_xlabel("Downlink Eb/N0 per coded bit (dB)", color=INK2, fontsize=9)
        ax.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color("#bdbdbd")
        ax.tick_params(colors=INK2, labelsize=8.5)
        ax.set_xlim(min(r["ebn0_db"] for r in sub) - 0.2, max(r["ebn0_db"] for r in sub) + 2.0)
    axes[0].set_ylabel(ylabel, color=INK2, fontsize=9)
    if key == "user_kbps":
        for ax in axes:
            ax.axhline(300, color=INK2, lw=1, ls=(0, (4, 3)))
            ax.annotate("300 kb/s target", (ax.get_xlim()[0], 300), xytext=(4, 4), textcoords="offset points",
                        fontsize=8, color=INK2)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=4, fontsize=8.5, frameon=False,
               labelcolor=INK, bbox_to_anchor=(0.5, 0.035))
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=INK)
    fig.text(0.01, 0.005, "Simulated: 10 x 25 kHz channels, MSK at 56 kb/s each, independent hard-limiting transponders, "
             "static NPR penalties, 1.5 dB log-normal fades, 3% carrier outage. Real LDPC + CRC-32 + GF(256) RS.",
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.09, 1, 0.95))
    fig.savefig(out / fname)
    plt.close(fig)


def report(rows, out, ch, codes, bursts, seconds):
    def best(rate, scheme, target):
        sub = sorted((r for r in rows if r["ldpc_rate"] == rate and r["scheme"] == scheme), key=lambda r: r["ebn0_db"])
        hit = next((r["ebn0_db"] for r in sub if r["burst_success"] >= target), None)
        return "not reached" if hit is None else f"{hit:.1f} dB"

    def peak(rate, scheme):
        return max(r["user_kbps"] for r in rows if r["ldpc_rate"] == rate and r["scheme"] == scheme)

    lines = ["# Cross-carrier product code: simulation results", "",
             "A connectionless burst waveform for bonded, hard-limited 25 kHz UHF SATCOM channels. "
             "One LDPC codeword (with CRC-32) per carrier per burst; Reed-Solomon over GF(256) across carriers; "
             "erasures flagged by LDPC parity + CRC, so RS(N,K) rebuilds up to N-K lost carriers exactly.", "",
             "## Setup", "",
             f"- {ch.n_carriers} channels x 25 kHz, MSK (CPM, h = 1/2) at {ch.rate_bps / 1e3:.0f} kb/s each "
             f"(the MIL-STD-188-181B/C top rate), {ch.n_carriers * ch.rate_bps / 1e3:.0f} kb/s on air in total.",
             f"- Each channel its own hard-limiting transponder; uplink {ch.uplink_margin_db:.0f} dB above the downlink, "
             "limiter small-signal suppression (Davenport).",
             f"- Static NPR (intermodulation) penalty per channel, dB: {', '.join(f'{v:g}' for v in ch.npr_penalty_db)}.",
             f"- Per burst, per carrier: log-normal fade sigma {ch.fade_sigma_db} dB and {ch.outage_prob:.0%} chance "
             "the carrier is lost outright.",
             "- Adaptive: the transmitter's own NPR map (measured with 0.5 dB error) and a calibrated LDPC frame-error "
             "curve choose which carriers to use and the RS parity, maximising expected user data. No return link.",
             f"- Inner codes: {', '.join(f'regular LDPC n={c.n}, k={c.k} (rate {c.rate:.2f}, girth >= 6)' for c in codes)}; "
             "normalised min-sum, 30 iterations.",
             f"- {bursts} bursts per point; {seconds / 60:.1f} min on CPU. Every carrier block is really encoded "
             "and decoded; RS recovery is spot-checked bit-exact; no wrong block ever passed LDPC + CRC.", "",
             "## Headline numbers", "",
             "| Inner rate | Scheme | Peak user rate | Eb/N0 for 99% bursts |", "|---|---|---|---|"]
    for c in codes:
        rate = round(c.rate, 3)
        for s in X.SCHEMES:
            lines.append(f"| {c.rate:.2f} | {LABELS[s]} | {peak(rate, s):.0f} kb/s | {best(rate, s, 0.99)} |")
    lines += ["", "## Full table", "", "| Inner rate | Eb/N0 dB | Scheme | Burst success | User kb/s | Carriers | K |",
              "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['ldpc_rate']:.2f} | {r['ebn0_db']:.1f} | {SHORT[r['scheme']]} | "
                     f"{r['burst_success']:.1%} | {r['user_kbps']:.1f} | {r['carriers']} | {r['k']} |")
    lines += ["", "## Reading it", "",
              "- Without a cross-carrier code, one lost carrier loses the burst; with 10 carriers and a 3% outage per "
              "carrier, about a quarter of bursts fail however strong the signal is.",
              "- RS(10,8) turns those losses into corrected erasures for 20% overhead.",
              "- The adaptive plan stops spending power and parity on channels the NPR map already knows are poor, and "
              "picks the fastest (carriers, N, K) predicted to deliver 99% of bursts - no return link, so a lost burst "
              "cannot be re-requested.",
              "- 300 kb/s of user data needs the rate-0.67 inner code and a strong link: a large terminal, not a handheld.",
              "", "Plots: user_rate.png, burst_success.png. Raw data: results.csv. "
              "Re-run: `python tools/xcarrier_sim.py`."]
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--bursts", type=int, default=400)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default=str(ROOT / "research" / "xcarrier"))
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    ch = X.Channel()
    n = 576 if a.quick else 1152
    codes = [X.LDPC(n, 3, 6), X.LDPC(n, 3, 9), X.LDPC(n, 3, 12)]
    bursts = 40 if a.quick else a.bursts
    rows = []
    for code in codes:
        cal = np.arange(-1.0, 8.01, 0.25)
        _, _, curve = X.calibrate_fer(code, cal, frames=60 if a.quick else 300)
        lo = 0.0 if code.rate < 0.6 else 2.0 if code.rate < 0.7 else 3.0
        grid = np.arange(lo, lo + (4.01 if a.quick else 8.01), 1.0 if a.quick else 0.5)
        print(f"LDPC n={code.n} k={code.k} rate {code.rate:.3f}")
        rows += sweep(code, ch, grid, bursts, a.seed, curve)
    with open(out / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    plot(rows, out, "user_kbps", "User data rate (kb/s)", "User data delivered per burst stream", "user_rate.png")
    plot(rows, out, "burst_success", "Bursts delivered intact (%)", "Burst success rate", "burst_success.png", pct=True)
    report(rows, out, ch, codes, bursts, time.time() - t0)
    print(f"wrote {out} in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
