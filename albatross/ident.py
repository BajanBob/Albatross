"""One call to identify a channelised signal: modulation (modrec), digital voice system by sync word
(syncid) and ITU emission designator (emission)."""
from __future__ import annotations

from .emission import designator
from .modrec import classify_iq
from .syncid import identify as sync_identify

# modulations that can carry a sync-word digital voice system (FM-family, narrow)
_FM_FAMILY = ("2-FSK", "4-FSK", "8-FSK", "NFM")


def identify_signal(y, fs: float) -> dict:
    r = classify_iq(y, fs)
    obw = r["params"].get("obw_hz", 0)
    sysr = None
    if r["mod"].startswith(_FM_FAMILY) and 0 < obw < 16e3:
        found = sync_identify(y, fs)
        if found:
            sysr = found[0]
            r["system"] = sysr["system"]
            r["params"]["baud_est"] = sysr["baud"]            # the system's symbol rate, from its sync word
            r["system_detail"] = {k: sysr[k] for k in ("variant", "baud", "hits", "corr", "polarity", "confidence")}
            if len(found) > 1:
                r["system_detail"]["others"] = [f["system"] for f in found[1:]]
    bw = r["params"].get("chirp_bw_hz", obw)                # LoRa: the chirp bandwidth, not its skirts
    em = designator(r["mod"], bw, r.get("system"), sysr["variant"] if sysr else None)
    r["designator"], r["designator_source"] = em["designator"], em["source"]
    return r
