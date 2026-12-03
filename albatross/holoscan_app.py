"""Holoscan pipeline for Jetson Thor.

    IQSourceOp -> SpectrumOp -> DetectOp -> SinkOp
                \-> ChannelOp -> FMDemodOp -> AudioSinkOp

Requires the Holoscan SDK (JetPack 7 / `pip install holoscan`). Each operator
wraps the same kernels as engine.py, so behaviour matches the web-UI loop.
In Phase 2 swap IQSourceOp for a Holoscan Sensor Bridge / 25 GbE receiver
operator that DMAs samples straight into GPU memory (zero-copy).

Run:  python -m albatross.holoscan_app --source hackrf --freq 145e6 --count 500
"""
import argparse
import numpy as np

from holoscan.core import Application, Operator, OperatorSpec  # type: ignore
from holoscan.conditions import CountCondition  # type: ignore

from .backend import to_device, describe
from .dsp import Spectrum, Channel, detect
from .demod import Demodulator, MODES
from .classify import Classifier
from .bandplan import plan
from .sources import open_source


class IQSourceOp(Operator):
    def __init__(self, fragment, *args, src=None, block=1 << 18, **kw):
        self.src, self.block = src, block
        super().__init__(fragment, *args, **kw)

    def setup(self, spec: OperatorSpec):
        spec.output("iq")

    def compute(self, op_input, op_output, context):
        op_output.emit(to_device(self.src.read(self.block)), "iq")


class SpectrumOp(Operator):
    def __init__(self, fragment, *args, fft_size=4096, **kw):
        self.spec = Spectrum(fft_size)
        super().__init__(fragment, *args, **kw)

    def setup(self, spec: OperatorSpec):
        spec.input("iq")
        spec.output("db")

    def compute(self, op_input, op_output, context):
        op_output.emit(self.spec(op_input.receive("iq")), "db")


class DetectOp(Operator):
    def __init__(self, fragment, *args, fs=10e6, src=None, bands=None, **kw):
        self.fs, self.src = fs, src
        self.cls = Classifier(bands or plan())
        super().__init__(fragment, *args, **kw)

    def setup(self, spec: OperatorSpec):
        spec.input("db")

    def compute(self, op_input, op_output, context):
        dets, floor = detect(op_input.receive("db"), self.fs, self.src.center_freq)
        for d in sorted(dets, key=lambda d: -d["snr"])[:8]:
            d = self.cls(d)
            print(f"{d['freq']/1e6:11.5f} MHz  {d['bw']/1e3:7.1f} kHz  {d['snr']:5.1f} dB  {d['kind']:<22} {d['band']}")


class DemodOp(Operator):
    def __init__(self, fragment, *args, fs=10e6, offset=0.0, mode="NFM", out="audio.raw", **kw):
        self.chan = Channel(fs, offset, MODES[mode][0], 240e3 if mode == "WFM" else 48e3)
        self.fm = Demodulator(mode, self.chan.fs_out)
        self.f = open(out, "wb")
        super().__init__(fragment, *args, **kw)

    def setup(self, spec: OperatorSpec):
        spec.input("iq")

    def compute(self, op_input, op_output, context):
        a = self.fm(self.chan(op_input.receive("iq")))
        self.f.write(np.clip(a * 32767, -32768, 32767).astype(np.int16).tobytes())


class AlbatrossApp(Application):
    def __init__(self, args):
        super().__init__()
        self.a = args

    def compose(self):
        a = self.a
        src = open_source(a.source, sample_rate=a.rate, center_freq=a.freq, gain=a.gain)
        iq = IQSourceOp(self, CountCondition(self, a.count), src=src, name="iq")
        sp = SpectrumOp(self, fft_size=a.fft, name="spectrum")
        dt = DetectOp(self, fs=src.sample_rate, src=src, bands=plan(a.region), name="detect")
        self.add_flow(iq, sp, {("iq", "iq")})
        self.add_flow(sp, dt, {("db", "db")})
        if a.listen is not None:
            dm = DemodOp(self, fs=src.sample_rate, offset=a.listen - a.freq, mode=a.mode, name="demod")
            self.add_flow(iq, dm, {("iq", "iq")})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", default="synthetic")
    p.add_argument("--freq", type=float, default=145e6)
    p.add_argument("--rate", type=float, default=10e6)
    p.add_argument("--gain", type=float, default=30)
    p.add_argument("--fft", type=int, default=4096)
    p.add_argument("--count", type=int, default=500)
    p.add_argument("--region", default="ITU2")
    p.add_argument("--listen", type=float, default=None, help="demodulate this freq to audio.raw (48 kHz s16le)")
    p.add_argument("--mode", default="NFM", choices=list(MODES))
    a = p.parse_args()
    print(f"[albatross] Holoscan pipeline on {describe()}")
    AlbatrossApp(a).run()


if __name__ == "__main__":
    main()
