"""Cross-carrier product coding for bonded, hard-limited 25 kHz UHF SATCOM channels.

A connectionless burst waveform: one burst puts one LDPC codeword on each of N bonded carriers, and a
Reed-Solomon code runs ACROSS the carriers (byte i of every carrier's block forms one RS codeword), so a
carrier that is lost (fade, interference, a transponder driven into intermodulation) is *corrected*, not
merely survived. Erasures are flagged by the inner LDPC decoder / CRC, so RS(N, K) rebuilds up to N-K lost
carriers exactly. With no return link, the transmitter picks (which carriers, N, K) per burst from a noise
power ratio (NPR) / linearity map it measures by listening to its own downlink through the bent-pipe.

Everything here is a real, bit-exact implementation (not an error-count model):
  * LDPC: regular Gallager code, systematic encoder by GF(2) elimination, normalised min-sum decoder,
    vectorised over many codewords.
  * RS: maximum-distance-separable code over GF(2^8) in Cauchy form (systematic), erasure decoding by
    inverting the K x K submatrix of the surviving rows.
  * Channel: constant-envelope modulation (MSK, the h = 1/2 member of the CPM family used by
    MIL-STD-188-181B/C) through a hard-limiting transponder: uplink noise, limiter small-signal
    suppression (Davenport's approximation), static per-channel NPR penalty, per-burst log-normal fade,
    random carrier outage, downlink noise.

This is a research simulation for the claim "a connectionless burst waveform for bonded, hard-limited
25 kHz UHF SATCOM channels". It does not transmit anything.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field

import numpy as np

# ---------------------------------------------------------------- GF(2^8) and Reed-Solomon (Cauchy form)
_PRIM = 0x11D
_EXP = np.zeros(512, dtype=np.int32)
_LOG = np.zeros(256, dtype=np.int32)
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= _PRIM
_EXP[255:510] = _EXP[:255]


def gf_mul(a, b):
    a = np.asarray(a, dtype=np.int32)
    b = np.asarray(b, dtype=np.int32)
    r = _EXP[(_LOG[a] + _LOG[b]) % 255]
    return np.where((a == 0) | (b == 0), 0, r)


def gf_inv(a: int) -> int:
    if a == 0:
        raise ZeroDivisionError("GF(256) inverse of 0")
    return int(_EXP[255 - _LOG[a]])


def gf_matmul(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """(r x k) . (k x c) over GF(256)."""
    out = np.zeros((A.shape[0], B.shape[1]), dtype=np.int32)
    for j in range(A.shape[1]):
        out ^= gf_mul(A[:, j:j + 1], B[j:j + 1, :])
    return out


def gf_matinv(M: np.ndarray) -> np.ndarray:
    n = M.shape[0]
    A = np.concatenate([M.astype(np.int32) % 256, np.eye(n, dtype=np.int32)], axis=1)
    for c in range(n):
        piv = next((r for r in range(c, n) if A[r, c]), None)
        if piv is None:
            raise np.linalg.LinAlgError("singular over GF(256)")
        A[[c, piv]] = A[[piv, c]]
        A[c] = gf_mul(A[c], gf_inv(int(A[c, c])))
        for r in range(n):
            if r != c and A[r, c]:
                A[r] ^= gf_mul(A[c], int(A[r, c]))
    return A[:, n:]


class CrossCarrierRS:
    """Systematic MDS (Reed-Solomon, Cauchy form) code with N symbols, K of them data, over GF(256).
    Carrier j carries row j: rows 0..K-1 are the data blocks, K..N-1 parity. Any K surviving rows rebuild
    all data, i.e. any N-K carriers may be erased."""

    def __init__(self, n: int, k: int):
        if not 1 <= k <= n <= 255:
            raise ValueError("need 1 <= K <= N <= 255")
        self.n, self.k = n, k
        xs = np.arange(n - k, dtype=np.int32)                 # Cauchy: 1/(x_i + y_j), x and y disjoint
        ys = np.arange(n - k, n, dtype=np.int32)
        C = np.array([[gf_inv(int(x ^ y)) for y in ys] for x in xs], dtype=np.int32) if n > k else \
            np.zeros((0, k), dtype=np.int32)
        self.G = np.concatenate([np.eye(k, dtype=np.int32), C.reshape(n - k, k)], axis=0)   # N x K

    def encode(self, data: np.ndarray) -> np.ndarray:
        """data: K x L bytes -> N x L bytes (one row per carrier)."""
        data = np.asarray(data, dtype=np.int32)
        if data.shape[0] != self.k:
            raise ValueError(f"need {self.k} data rows")
        return gf_matmul(self.G, data).astype(np.uint8)

    def decode(self, rows: np.ndarray, erased) -> np.ndarray:
        """rows: N x L received bytes; erased: carrier indices lost. Returns the K x L data, exactly."""
        erased = set(int(e) for e in erased)
        alive = [j for j in range(self.n) if j not in erased]
        if len(alive) < self.k:
            raise ValueError(f"{len(erased)} carriers lost, this code corrects {self.n - self.k}")
        use = alive[:self.k]
        if use == list(range(self.k)):
            return np.asarray(rows[:self.k], dtype=np.uint8)
        inv = gf_matinv(self.G[use])
        return gf_matmul(inv, np.asarray(rows, dtype=np.int32)[use]).astype(np.uint8)


# ---------------------------------------------------------------- LDPC (regular Gallager, min-sum)
class LDPC:
    """Regular (wc, wr) LDPC code of length n, systematic encoding, normalised min-sum decoding."""

    def __init__(self, n: int, wc: int, wr: int, seed: int = 7):
        if (n * wc) % wr:
            raise ValueError("n*wc must be divisible by wr")
        rng = np.random.default_rng(seed)
        m = n * wc // wr
        H = np.zeros((m, n), dtype=np.uint8)
        base = np.zeros((m // wc, n), dtype=np.uint8)        # Gallager construction: wc stacked bands
        for r in range(m // wc):
            base[r, r * wr:(r + 1) * wr] = 1
        perms = [np.arange(n)] + [rng.permutation(n) for _ in range(wc - 1)]
        mb = m // wc
        for _ in range(20000):                                # remove 4-cycles by swapping columns in a band
            for bnd in range(wc):
                H[bnd * mb:(bnd + 1) * mb] = base[:, perms[bnd]]
            O = H.astype(np.int32) @ H.T.astype(np.int32)
            np.fill_diagonal(O, 0)
            bad = np.argwhere(np.triu(O) > 1)
            if bad.size == 0:
                break
            r1, r2 = bad[rng.integers(len(bad))]
            col = int(rng.choice(np.nonzero(H[r1] & H[r2])[0]))
            bnd = int(r2 // mb) or int(r1 // mb) or int(rng.integers(1, wc))    # band 0 stays fixed
            other = int(rng.integers(n))
            perms[bnd][[col, other]] = perms[bnd][[other, col]]
        self.girth6 = bool(bad.size == 0)
        self.H, self.n, self.m, self.wc, self.wr = H, n, m, wc, wr
        self._systematic()
        cr, vc = np.nonzero(H)                                # edges, grouped by check (row-major)
        self.e_chk, self.e_var = cr, vc
        order = np.lexsort((cr, vc))                          # edges grouped by variable
        self.var_order = order
        self.inv_var_order = np.argsort(order)

    def _systematic(self):
        """Gaussian elimination over GF(2): find info positions and a parity map so codewords can be
        built as c[info] = u, c[parity] = P u."""
        A = self.H.copy()
        m, n = A.shape
        pivots, r = [], 0
        for c in range(n):
            if r == m:
                break
            rows = np.nonzero(A[r:, c])[0]
            if rows.size == 0:
                continue
            p = r + rows[0]
            A[[r, p]] = A[[p, r]]
            others = np.nonzero(A[:, c])[0]
            others = others[others != r]
            A[others] ^= A[r]
            pivots.append(c)
            r += 1
        self.rank = r
        self.parity_pos = np.array(pivots)
        self.info_pos = np.array([c for c in range(n) if c not in set(pivots)])
        self.k = self.info_pos.size
        self._P = A[:r][:, self.info_pos]                      # parity bit i = P[i] . u   (mod 2)

    @property
    def rate(self) -> float:
        return self.k / self.n

    def encode(self, u: np.ndarray) -> np.ndarray:
        """u: B x k bits -> B x n codeword bits."""
        u = np.atleast_2d(np.asarray(u, dtype=np.uint8))
        c = np.zeros((u.shape[0], self.n), dtype=np.uint8)
        c[:, self.info_pos] = u
        c[:, self.parity_pos] = (u.astype(np.float32) @ self._P.T.astype(np.float32)).astype(np.int32) & 1
        return c

    def syndrome_ok(self, bits: np.ndarray) -> np.ndarray:
        if not hasattr(self, "_Hf"):
            self._Hf = self.H.T.astype(np.float32)               # BLAS matmul; sums are small exact integers
        s = np.atleast_2d(bits).astype(np.float32) @ self._Hf
        return ~((s.astype(np.int32) & 1).any(axis=1))

    def decode(self, llr: np.ndarray, iters: int = 30, alpha: float = 0.8):
        """llr: B x n (positive = bit 0). Returns (bits B x n, ok B) - ok means every parity check holds."""
        llr = np.atleast_2d(llr).astype(np.float32)
        bits = (llr < 0).astype(np.uint8)
        ok = self.syndrome_ok(bits)
        act = np.nonzero(~ok)[0]                               # only rows still failing keep iterating
        if act.size == 0:
            return bits, ok
        L = llr[act]
        v2c = L[:, self.e_var]
        E = self.e_chk.size
        idx = np.arange(self.wr)[None, None, :]
        for _ in range(iters):
            B = L.shape[0]
            x = v2c.reshape(B, self.m, self.wr)
            mag = np.abs(x)
            neg = x < 0
            par = (neg.sum(axis=2, keepdims=True) & 1).astype(bool)
            sgn = np.where(neg ^ par, -1.0, 1.0).astype(np.float32)   # sign of the product of the others
            i1 = mag.argmin(axis=2)[..., None]
            min1 = np.take_along_axis(mag, i1, 2)
            np.put_along_axis(mag, i1, np.inf, 2)
            min2 = mag.min(axis=2, keepdims=True)
            c2v = (alpha * sgn * np.where(idx == i1, min2, min1)).reshape(B, E)
            cv = c2v[:, self.var_order].reshape(B, self.n, self.wc)
            post = L + cv.sum(axis=2)
            hard = (post < 0).astype(np.uint8)
            good = self.syndrome_ok(hard)
            if good.any():
                done = act[good]
                bits[done], ok[done] = hard[good], True
                keep = ~good
                act, L, post, cv, hard = act[keep], L[keep], post[keep], cv[keep], hard[keep]
                if act.size == 0:
                    break
                B = L.shape[0]
            v2c = (post[..., None] - cv).reshape(B, E)[:, self.inv_var_order]
        else:
            bits[act] = hard
        if act.size:
            bits[act] = hard
        return bits, ok


# ---------------------------------------------------------------- CRC-32 inside each carrier's block
CRC_BITS = 32


def _crc_of(payload_bits: np.ndarray) -> np.ndarray:
    return np.unpackbits(np.frombuffer(zlib.crc32(np.packbits(payload_bits).tobytes()).to_bytes(4, "big"),
                                       dtype=np.uint8))


def with_crc(payload: np.ndarray) -> np.ndarray:
    """B x (k-32) payload bits -> B x k info bits ending in a CRC-32 of the payload."""
    payload = np.atleast_2d(np.asarray(payload, dtype=np.uint8))
    return np.concatenate([payload, np.array([_crc_of(r) for r in payload])], axis=1)


def crc_ok(info: np.ndarray) -> np.ndarray:
    """True where the last 32 bits are the CRC-32 of the rest: catches an LDPC decoder that converged to
    the wrong codeword, so a carrier is only trusted (and only counted as delivered) when it is right."""
    info = np.atleast_2d(info)
    return np.array([np.array_equal(_crc_of(r[:-CRC_BITS]), r[-CRC_BITS:]) for r in info])


def carrier_delivered(code: "LDPC", bits: np.ndarray, synd_ok: np.ndarray) -> np.ndarray:
    return synd_ok & crc_ok(bits[:, code.info_pos])


# ---------------------------------------------------------------- channel: hard-limited bent-pipe
def limiter_suppression(snr_in_lin: np.ndarray) -> np.ndarray:
    """Output/input SNR ratio of a bandpass hard limiter (Davenport): pi/4 (-1.05 dB) when the uplink
    is noise-dominated, rising to 1 when the signal dominates."""
    rho = np.asarray(snr_in_lin, dtype=float)
    return (1 + rho) / (4 / math.pi + rho)


@dataclass
class Channel:
    """N bonded 25 kHz channels through independently hard-limiting transponders."""
    n_carriers: int = 10
    rate_bps: float = 56_000.0              # MIL-STD-188-181B/C top CPM rate per 25 kHz channel
    uplink_margin_db: float = 6.0           # uplink Eb/N0 above the downlink (a well-sized terminal)
    npr_penalty_db: np.ndarray = field(default_factory=lambda: np.array(
        [0.2, 0.3, 4.0, 0.2, 0.5, 0.3, 2.5, 0.2, 0.4, 0.3]))   # static, per channel (intermodulation)
    fade_sigma_db: float = 1.5              # per burst, per carrier, log-normal
    outage_prob: float = 0.03               # per burst, per carrier: interference / collision - lost

    def effective_ebn0_db(self, ebn0_db: float, rng: np.random.Generator, bursts: int) -> np.ndarray:
        """bursts x N effective Eb/N0 (per coded bit, dB) at the demodulator; -inf = carrier lost."""
        N = self.n_carriers
        down = 10 ** ((ebn0_db - self.npr_penalty_db[None, :N] + rng.normal(0, self.fade_sigma_db, (bursts, N))) / 10)
        up = 10 ** ((ebn0_db + self.uplink_margin_db) / 10) * np.ones_like(down)
        sup = limiter_suppression(up)
        total = 1 / (1 / (up * sup) + 1 / down)
        out = 10 * np.log10(total)
        out[rng.random((bursts, N)) < self.outage_prob] = -np.inf
        return out


def bpsk_llr(bits: np.ndarray, ebn0_db: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """MSK with coherent offset-QPSK detection has BPSK's per-bit error rate; LLRs at the given Eb/N0
    per coded bit (one value per codeword row). A lost carrier gives zero LLRs (no information)."""
    e = np.asarray(ebn0_db, dtype=float)[:, None]
    lost = ~np.isfinite(e)
    es = np.where(lost, 0.0, 10 ** (np.where(lost, 0, e) / 10))
    sigma2 = np.where(lost, 1.0, 1 / (2 * np.maximum(es, 1e-12)))
    x = 1.0 - 2.0 * bits
    y = x + rng.normal(0, 1, bits.shape) * np.sqrt(sigma2)
    llr = 2 * y / sigma2
    return np.where(lost, 0.0, llr)


# ---------------------------------------------------------------- adaptive carrier / code selection
def poisson_binomial_tail(p: np.ndarray, more_than: int) -> float:
    """P(more than `more_than` of independent events with probabilities p happen)."""
    dist = np.zeros(len(p) + 1)
    dist[0] = 1.0
    for pi in p:
        dist[1:] = dist[1:] * (1 - pi) + dist[:-1] * pi
        dist[0] *= (1 - pi)
    return float(dist[more_than + 1:].sum())


@dataclass
class Plan:
    carriers: list            # which channels carry this burst
    k: int                    # data carriers (RS K); parity = len(carriers) - k
    p_fail: float             # predicted burst failure probability
    goodput_factor: float     # k * (1 - p_fail), in carriers' worth of user data


def expected_carrier_loss(ebn0_db: float, npr_db: float, ch: "Channel", fer_curve) -> float:
    """Predicted chance one carrier is lost in a burst: outage, or an LDPC/CRC failure averaged over the
    log-normal fade (Gauss-Hermite quadrature) through the same hard-limited link model as the channel."""
    nodes, weights = np.polynomial.hermite_e.hermegauss(15)
    weights = weights / weights.sum()
    down = 10 ** ((ebn0_db - npr_db + ch.fade_sigma_db * nodes) / 10)
    up = 10 ** ((ebn0_db + ch.uplink_margin_db) / 10)
    total = 10 * np.log10(1 / (1 / (up * limiter_suppression(up)) + 1 / down))
    fer = float(np.sum(weights * np.array([fer_curve(t) for t in total])))
    return 1 - (1 - ch.outage_prob) * (1 - fer)


def choose_plan(npr_map_db: np.ndarray, ebn0_db: float, fer_curve, ch: "Channel",
                max_drop: int = 4, max_parity: int = 4, target_fail: float = 0.01) -> Plan:
    """No return link: from the transmitter's own NPR/linearity map, choose which carriers to use and the
    cross-carrier code (N, K) with the most user data per burst whose predicted burst failure is at most
    `target_fail` (a lost burst cannot be re-requested). If no plan meets the target, the most reliable one.
    fer_curve(ebn0_db) -> LDPC frame error rate (measured once, e.g. by calibrate_fer)."""
    order = np.argsort(npr_map_db)                            # best channels first
    loss = {int(c): expected_carrier_loss(ebn0_db, float(npr_map_db[c]), ch, fer_curve) for c in order}
    best = None
    for drop in range(0, max_drop + 1):
        use = [int(c) for c in order[:len(order) - drop]]
        if not use:
            continue
        p = np.array([loss[c] for c in use])
        for par in range(0, min(max_parity, len(use) - 1) + 1):
            pf = poisson_binomial_tail(p, par)
            k = len(use) - par
            plan = Plan(sorted(use), k, pf, k * (1 - pf))
            meets, best_meets = pf <= target_fail, best is not None and best.p_fail <= target_fail
            if best is None or (meets and not best_meets) or \
                    (meets and best_meets and plan.goodput_factor > best.goodput_factor + 1e-12) or \
                    (not meets and not best_meets and pf < best.p_fail):
                best = plan
    return best


def calibrate_fer(code: LDPC, ebn0_grid_db, frames: int = 200, seed: int = 1):
    """Measure the LDPC frame error rate on a plain AWGN channel; returns (grid, fer) and an interpolator."""
    rng = np.random.default_rng(seed)
    grid = np.asarray(ebn0_grid_db, dtype=float)
    fer = []
    for e in grid:
        c = code.encode(with_crc(rng.integers(0, 2, (frames, code.k - CRC_BITS), dtype=np.uint8)))
        bits, synd = code.decode(bpsk_llr(c, np.full(frames, e), rng))
        ok = carrier_delivered(code, bits, synd)
        fer.append(max(1 - ok.mean(), 0.5 / frames))
    fer = np.array(fer)
    lg = np.log10(fer)

    def curve(x):
        return float(10 ** np.interp(x, grid, lg, left=0.0, right=lg[-1]))
    return grid, fer, curve


# ---------------------------------------------------------------- one sweep point, all schemes
SCHEMES = ("none", "rs10_8", "rs10_7", "adaptive")


def run_point(code: LDPC, ch: Channel, ebn0_db: float, bursts: int, fer_curve, rng: np.random.Generator,
              npr_meas_sigma_db: float = 0.5, check_rs_every: int = 25) -> dict:
    """Simulate `bursts` bursts at one Eb/N0 (per coded bit). Every carrier carries a real LDPC codeword;
    the same channel realisation is shared by all schemes. Returns burst success rates and user data rates."""
    N = ch.n_carriers
    eff = ch.effective_ebn0_db(ebn0_db, rng, bursts)                       # bursts x N
    payload = rng.integers(0, 2, (bursts * N, code.k - CRC_BITS), dtype=np.uint8)
    cw = code.encode(with_crc(payload))
    bits, synd = code.decode(bpsk_llr(cw, eff.reshape(-1), rng))
    ok = carrier_delivered(code, bits, synd)
    wrong_but_trusted = int((ok & (bits != cw).any(axis=1)).sum())        # must stay 0
    ok = ok.reshape(bursts, N)                                              # carrier decoded this burst?
    burst_s = code.n / ch.rate_bps
    npr_meas = ch.npr_penalty_db[:N] + rng.normal(0, npr_meas_sigma_db, N)  # self-measured, noisy
    plan = choose_plan(npr_meas, ebn0_db, fer_curve, ch)
    res = {}
    lost = ~ok
    for name, carriers, k in (("none", list(range(N)), N), ("rs10_8", list(range(N)), 8),
                              ("rs10_7", list(range(N)), 7), ("adaptive", plan.carriers, plan.k)):
        n_lost = lost[:, carriers].sum(axis=1)
        good = n_lost <= (len(carriers) - k)
        res[name] = {"success": float(good.mean()),
                     "user_bps": float(good.mean() * k * (code.k - CRC_BITS) / burst_s),
                     "carriers": len(carriers), "k": k}
    # spot-check that the real RS code rebuilds the data whenever the count says it should
    rs = CrossCarrierRS(N, 8)
    for b in range(0, bursts, check_rs_every):
        er = np.nonzero(lost[b])[0]
        if len(er) <= 2:
            data = rng.integers(0, 256, (8, 64), dtype=np.uint8)
            rows = rs.encode(data)
            rows[er] = 0                                                    # erased carriers carry nothing
            assert np.array_equal(rs.decode(rows, er), data), "RS failed to rebuild"
    res["plan"] = {"carriers": plan.carriers, "k": plan.k, "p_fail_pred": plan.p_fail}
    res["carrier_fer"] = float(lost.mean())
    res["wrong_but_trusted"] = wrong_but_trusted
    return res
