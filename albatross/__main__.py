"""albatross — run the SDR with its web UI.

  python -m albatross                         # synthetic signals, no hardware
  python -m albatross --source hackrf --freq 145e6 --rate 10e6 --gain 30
  python -m albatross --source rtlsdr --rate 2.4e6 --freq 1090e6
  python -m albatross --source file --path capture.cs8 --fmt cs8 --rate 10e6 --freq 145e6
  python -m albatross --source hackrf --freq 446e6 --disc-tcp 7355   # then: dsd-fme -i tcp
"""
import argparse
from .sources import open_source
from .engine import Engine
from .server import serve


def main():
    p = argparse.ArgumentParser(prog="albatross")
    p.add_argument("--source", default="synthetic", help="synthetic | file | any SoapySDR driver (hackrf, rtlsdr, uhd, lime)")
    p.add_argument("--args", default="", help="extra SoapySDR args, e.g. serial=1234")
    p.add_argument("--path", help="IQ file for --source file")
    p.add_argument("--fmt", default="cf32", choices=["cf32", "cs8", "cu8"])
    p.add_argument("--freq", type=float, default=145.0e6)
    p.add_argument("--rate", type=float, default=10e6)
    p.add_argument("--gain", type=float, default=30.0)
    p.add_argument("--fft", type=int, default=4096)
    p.add_argument("--region", default="ITU2", choices=["ITU1", "ITU2", "ITU3"])
    p.add_argument("--country", default=None, help="ISO code for band-plan overrides, e.g. JP")
    p.add_argument("--lo-offset", type=float, default=0.0,
                   help="converter offset in Hz: displayed RF = hardware freq + offset "
                        "(Ham-It-Up upconverter: -125e6, 9.75 GHz LNB: 9750e6)")
    p.add_argument("--audio-udp", default=None, metavar="HOST:PORT",
                   help="also send demodulated audio (48 kHz s16le mono) to an external decoder")
    p.add_argument("--disc-tcp", default=None, metavar="[HOST:]PORT",
                   help="serve demodulated audio over TCP like SDR++ (48 kHz s16le mono); "
                        "DSD-FME connects with `dsd-fme -i tcp` (port 7355). Use mode DISC for digital voice")
    p.add_argument("--port", type=int, default=8073)
    p.add_argument("--no-browser", action="store_true", help="don't open the web UI automatically")
    a = p.parse_args()

    if not a.no_browser:
        import threading, webbrowser
        threading.Timer(2.0, lambda: webbrowser.open(f"http://localhost:{a.port}")).start()

    src = open_source(a.source, path=a.path, fmt=a.fmt, sample_rate=a.rate,
                      center_freq=a.freq, gain=a.gain, args=a.args, lo_offset=a.lo_offset)
    serve(Engine(src, a.fft, a.region, a.country, audio_udp=a.audio_udp, disc_tcp=a.disc_tcp), port=a.port)


if __name__ == "__main__":
    main()
