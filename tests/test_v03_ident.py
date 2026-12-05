"""v0.3: digital voice system ID by sync word, emission designators, LoRa / OFDM detail, DISC audio."""
import socket
import time

import numpy as np
import pytest

from albatross import testsignals as T
from albatross.backend import xp
from albatross.demod import MODES, Demodulator
from albatross.emission import designator, format_bw
from albatross.ident import identify_signal
from albatross.modrec import classify_iq
from albatross.syncid import WORDS, dsd_symbols, hex_symbols, identify

EXPECT = {"DMR": "DMR", "P25": "P25 Phase 1", "YSF": "System Fusion (YSF)", "M17": "M17",
          "NXDN48": "NXDN", "NXDN96": "NXDN", "DSTAR": "D-STAR"}


def test_sync_words_match_the_published_open_decoder_strings():
    # DSD-FME writes sync words as '1' (+3) / '3' (-3); ours come from the standards' hex
    assert np.array_equal(hex_symbols("5575F5FF77FF"), dsd_symbols("111113113311333313133333"))   # P25
    assert np.array_equal(hex_symbols("755FD7DF75F7"), dsd_symbols("131111333113313313113313"))   # DMR BS voice
    assert np.array_equal(hex_symbols("D5D7F77FD757"), dsd_symbols("311131133313133331131113"))   # DMR MS data
    assert np.array_equal(hex_symbols("5D577F7757FF"), dsd_symbols("113111131333131311133333"))   # DMR direct TS1 voice
    assert np.array_equal(hex_symbols("55F7"), dsd_symbols("11113313"))                           # M17 LSF
    assert np.array_equal(np.sign(hex_symbols("CDF59")), np.sign(dsd_symbols("3131331131")))      # NXDN FSW


@pytest.mark.parametrize("system", list(EXPECT))
@pytest.mark.parametrize("invert", [False, True])
def test_each_system_is_identified_by_its_sync_word(system, invert):
    for seed in range(3):
        x, fs = T.digital_voice(system, seconds=0.5, snr=15, invert=invert, seed=seed)
        found = identify(x, fs)
        assert found and found[0]["system"] == EXPECT[system]
        assert len(found) == 1, found


def test_no_system_on_ordinary_signals():
    for kind in ("NFM", "2FSK", "4FSK", "CW", "QPSK"):
        for seed in range(4):
            T.rng = np.random.default_rng(seed)
            x, fs = T.make(kind, fs=48e3, n=24000, snr=20)
            assert identify(x, fs) == []


def test_dmr_and_p25_share_a_modulation_but_not_a_system():
    a = identify_signal(xp.asarray(T.digital_voice("DMR", seconds=0.5, snr=20, seed=4)[0]), 48e3)
    b = identify_signal(xp.asarray(T.digital_voice("P25", seconds=0.5, snr=20, seed=4)[0]), 48e3)
    assert a["system"] == "DMR" and a["designator"] == "7K60FXE" and a["designator_source"] == "standard"
    assert b["system"] == "P25 Phase 1" and b["designator"] == "8K10F1E"
    assert a["params"]["baud_est"] == 4800 == b["params"]["baud_est"]


def test_format_bw_follows_itu_appendix_1():
    cases = {150: "150H", 400: "400H", 2700: "2K70", 6000: "6K00", 11000: "11K0", 12500: "12K5",
             180400: "180K", 1.25e6: "1M25", 8e6: "8M00", 1.2e9: "1G20"}
    for hz, s in cases.items():
        assert format_bw(hz) == s


def test_designators_for_common_modes():
    assert designator("NFM / analogue FM", 11000)["designator"] == "11K0F3E"
    assert designator("AM (DSB with carrier)", 6000)["designator"] == "6K00A3E"
    assert designator("SSB voice (USB/LSB)", 2700)["designator"] == "2K70J3E"
    assert designator("CW / unmodulated carrier", 150)["designator"] == "150HA1A"
    assert designator("4-FSK", 9000, "NXDN", "NXDN48 FSW")["designator"] == "4K00F1E"
    assert designator("OFDM", 1.25e6)["source"] == "estimated"


@pytest.mark.parametrize("sf,bw,fs,n", [(7, 125e3, 500e3, 1 << 17), (9, 250e3, 1e6, 1 << 18),
                                        (12, 125e3, 500e3, 1 << 20)])
def test_lora_spreading_factor(sf, bw, fs, n):
    for snr in (10, 40):
        x, fs2 = T.lora(sf, bw, fs, n=n, snr=snr, seed=1)
        r = classify_iq(xp.asarray(x), fs2)
        assert r["mod"].startswith("LoRa") and r["params"]["sf_est"] == sf
        assert abs(r["params"]["chirp_bw_hz"] - bw) < 0.12 * bw


def test_ofdm_subcarrier_spacing():
    x, fs = T.make("OFDM", snr=20)                       # 256-point FFT at 96 kHz: 375 Hz spacing
    r = classify_iq(xp.asarray(x), fs)
    assert r["mod"] == "OFDM" and abs(r["params"]["subcarrier_spacing_hz"] - 375) < 2


def test_disc_mode_is_the_raw_discriminator():
    assert "DISC" in MODES
    x, fs = T.digital_voice("DMR", fs=48e3, seconds=0.2, snr=30, seed=1)
    a = Demodulator("DISC", fs)(xp.asarray(x))
    assert len(a) == pytest.approx(0.2 * 48000, rel=0.02)
    lv = np.sort(a[200:-200])
    assert lv[int(0.98 * len(lv))] > 0.02 and lv[int(0.02 * len(lv))] < -0.02    # both +-3 levels present


def test_auto_mode_picks_disc_for_digital_voice():
    from albatross.engine import auto_mode
    assert auto_mode("4-FSK", 446e6, "DMR") == "DISC"
    assert auto_mode("NFM / analogue FM", 446e6, None) == "NFM"


def test_tcp_audio_server_feeds_a_decoder():
    from albatross.engine import Engine
    from albatross.sources import SyntheticSource
    src = SyntheticSource(2e6, 145e6, seconds=0.2)
    port = 47000 + int(time.time()) % 1000
    e = Engine(src, 1024, disc_tcp=f"127.0.0.1:{port}")
    e.start()
    try:
        c = socket.create_connection(("127.0.0.1", port), timeout=5)
        time.sleep(0.3)
        e.set_demod(145e6 - 0.4e6, "DISC")
        c.settimeout(5)
        got = b""
        t0 = time.time()
        while len(got) < 4800 and time.time() - t0 < 8:
            got += c.recv(65536)
        assert len(got) >= 4800                            # 48 kHz s16le arriving like SDR++'s TCP sink
        c.close()
    finally:
        e.stop()
