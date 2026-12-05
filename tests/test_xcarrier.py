"""Cross-carrier product code: the pieces are real codes, and the combination behaves as claimed."""
import itertools

import numpy as np
import pytest

from albatross import xcarrier as X


def test_rs_rebuilds_any_n_minus_k_lost_carriers():
    rng = np.random.default_rng(1)
    for n, k in ((10, 8), (10, 7), (9, 8), (6, 3)):
        rs = X.CrossCarrierRS(n, k)
        data = rng.integers(0, 256, (k, 40), dtype=np.uint8)
        rows = rs.encode(data)
        assert np.array_equal(rows[:k], data)                    # systematic: data carriers carry data as-is
        for lost in itertools.combinations(range(n), n - k):
            got = rows.copy()
            got[list(lost)] = rng.integers(0, 256, got[list(lost)].shape)   # erased carriers carry garbage
            assert np.array_equal(rs.decode(got, lost), data)


def test_rs_refuses_too_many_losses():
    rs = X.CrossCarrierRS(10, 8)
    with pytest.raises(ValueError):
        rs.decode(np.zeros((10, 4), np.uint8), [0, 1, 2])


def test_gf256_inverse():
    for a in range(1, 256):
        assert int(X.gf_mul(a, X.gf_inv(a))) == 1


@pytest.fixture(scope="module")
def code():
    return X.LDPC(288, 3, 6, seed=3)


def test_ldpc_is_a_valid_code_without_4_cycles(code):
    H = code.H.astype(int)
    assert set(H.sum(0)) == {3} and set(H.sum(1)) == {6}
    O = H @ H.T
    np.fill_diagonal(O, 0)
    assert O.max() <= 1                                          # girth >= 6
    u = np.random.default_rng(2).integers(0, 2, (20, code.k), dtype=np.uint8)
    cw = code.encode(u)
    assert code.syndrome_ok(cw).all()
    assert np.array_equal(cw[:, code.info_pos], u)


def test_ldpc_decodes_a_clean_signal_and_fails_on_no_signal(code):
    rng = np.random.default_rng(4)
    cw = code.encode(X.with_crc(rng.integers(0, 2, (30, code.k - X.CRC_BITS), dtype=np.uint8)))
    bits, synd = code.decode(X.bpsk_llr(cw, np.full(30, 4.0), rng))
    ok = X.carrier_delivered(code, bits, synd)
    assert ok.all() and np.array_equal(bits, cw)
    bits, synd = code.decode(X.bpsk_llr(cw, np.full(30, -np.inf), rng))   # carrier lost
    assert not X.carrier_delivered(code, bits, synd).any()


def test_crc_catches_a_wrong_codeword(code):
    rng = np.random.default_rng(5)
    good = X.with_crc(rng.integers(0, 2, (1, code.k - X.CRC_BITS), dtype=np.uint8))
    assert X.crc_ok(good).all()
    bad = good.copy()
    bad[0, 3] ^= 1
    assert not X.crc_ok(bad).any()


def test_limiter_suppression_limits():
    assert X.limiter_suppression(1e-6) == pytest.approx(np.pi / 4, rel=1e-3)
    assert X.limiter_suppression(1e6) == pytest.approx(1.0, rel=1e-3)


def test_adaptive_plan_drops_bad_channels_and_adds_parity_when_weak():
    ch = X.Channel()

    def fer(e):                                                  # a steep waterfall at 2 dB
        return float(1 / (1 + np.exp(4 * (e - 2.0))))
    strong = X.choose_plan(ch.npr_penalty_db, 9.0, fer, ch)
    weak = X.choose_plan(ch.npr_penalty_db, 3.5, fer, ch)
    assert 2 not in weak.carriers                               # the 4 dB NPR channel is not worth using when weak
    assert (len(weak.carriers) - weak.k) >= 1                   # and it spends parity
    assert strong.k >= weak.k
    assert 0 <= strong.p_fail <= 0.01                            # strong link: meets the 99% delivery target


def test_outer_code_turns_carrier_losses_into_delivered_bursts(code):
    """End to end on a small code: with carriers lost at random, RS(10,8) delivers far more bursts than
    sending 10 independent data carriers, and nothing wrong is ever trusted."""
    rng = np.random.default_rng(7)
    _, _, curve = X.calibrate_fer(code, np.arange(-1, 6.1, 0.5), frames=40)
    ch = X.Channel(outage_prob=0.08)
    r = X.run_point(code, ch, 5.0, 60, curve, rng)
    assert r["wrong_but_trusted"] == 0
    assert r["rs10_8"]["success"] > r["none"]["success"] + 0.2
    # adaptive aims for 99% delivery (no return link): it must be the most reliable of the three
    assert r["adaptive"]["success"] >= 0.95
    assert r["adaptive"]["success"] >= max(r[s]["success"] for s in ("rs10_8", "rs10_7")) - 0.02
