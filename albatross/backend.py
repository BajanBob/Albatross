"""Array backend: CuPy on the GPU (Jetson Thor / any CUDA), NumPy otherwise.

Everything in the DSP chain uses `xp`, so IQ samples stay in GPU memory
from the moment they are uploaded until only small results (spectrum rows,
audio, detections) come back to the host.
"""
import os

GPU = False
xp = None

if os.environ.get("ALBATROSS_CPU") != "1":
    try:
        import cupy as _cp  # type: ignore
        _cp.cuda.runtime.getDeviceCount()
        xp = _cp
        GPU = True
    except Exception:
        xp = None

if xp is None:
    import numpy as _np
    xp = _np


def to_device(a):
    return xp.asarray(a)


def to_host(a):
    if GPU:
        return a.get()
    return a


def describe() -> str:
    if GPU:
        props = xp.cuda.runtime.getDeviceProperties(0)
        name = props["name"].decode() if isinstance(props["name"], bytes) else props["name"]
        return f"GPU (CuPy) — {name}"
    return "CPU (NumPy) — install CuPy on Thor for GPU acceleration"
