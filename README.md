# Albatross SDR

GPU-accelerated wideband software-defined radio for **Nvidia Jetson Thor**. Albatross listens across a wide span at once and classifies what it hears. It also runs on any CUDA GPU, or on a plain CPU for development.

> The albatross has the widest wingspan of any bird and crosses whole oceans. Albatross the SDR covers a wide bandwidth and works anywhere: band plans are region-selectable (ITU 1/2/3, plus per-country overrides).

## What v0.1 (Phase 1) does

- Takes IQ from a **HackRF One**, an RTL-SDR, a USRP, LimeSDR or anything else SoapySDR supports. It can also replay IQ files or use a built-in synthetic test source.
- Uploads each block to the GPU once and keeps all DSP there: windowed FFT spectrum, channelizer (DDC) and FM demodulation.
- Detects signals above the noise floor and labels each one with a modulation guess (by bandwidth) and its band-plan name.
- Serves a **web UI** at `:8073` with a live waterfall and spectrum and a signal list. Click a signal to hear it as NFM or WFM in the browser, from any device on the network.
- `holoscan_app.py` is the same pipeline written as Nvidia Holoscan operators for production on Thor.

## Download (Windows & Linux)

Grab `Albatross-windows-x64.zip` or `Albatross-linux-x64.zip` from **Releases**. No Python is needed.

1. Unzip it anywhere.
2. Run **Start-Demo** (`Start-Demo.bat` / `start-demo.sh`) to try it with test signals. The web UI opens in your browser.
3. Plug in a HackRF and run **Start-HackRF**. The HackRF driver library (libhackrf) has to be installed:
   - **Linux:** `sudo apt install libhackrf0`
   - **Windows:** put `hackrf.dll` and `libusb-1.0.dll` next to `Albatross.exe`, or install PothosSDR. Use Zadig to set the HackRF's USB driver to WinUSB.

Every option works from the command line too, e.g. `Albatross.exe --source hackrf --freq 433.92e6 --region ITU1`. RTL-SDR, USRP and other SoapySDR radios currently need the from-source install below.

GitHub Actions builds the zips on every push to `main` and publishes them as a Release named after the version in `albatross/__init__.py`. Bump that version to cut a new release.

## Quick start (from source)

```bash
pip install -r requirements.txt
python -m albatross                                   # synthetic signals, no hardware
# open http://localhost:8073

python -m albatross --source hackrf --freq 145e6 --rate 10e6 --gain 30
python -m albatross --source rtlsdr --freq 1090e6 --rate 2.4e6
python -m albatross --source hackrf --region ITU1     # Europe/Africa band plan
python -m albatross --source hackrf --region ITU3 --country JP
```

On Jetson Thor, install CuPy (`pip install cupy-cuda13x`) and the header will show **GPU (CuPy)**. Set `ALBATROSS_CPU=1` to force the CPU.

Run the Holoscan pipeline (headless; prints detections and writes NFM audio to `audio.raw`):

```bash
python -m albatross.holoscan_app --source hackrf --freq 145e6 --listen 145.5e6
```

## Layout

| File | Role |
|---|---|
| `backend.py` | CuPy/NumPy switch (`xp`), host↔device helpers |
| `sources.py` | SoapySDR, file and synthetic IQ sources |
| `dsp.py` | Spectrum, channelizer, FM demod, detector |
| `classify.py` | Heuristic labels now; ONNX/TensorRT model hook (`ALBATROSS_MODEL`) |
| `bandplan.py` | ITU region and country band plans |
| `engine.py` | Processing loop behind the web UI |
| `holoscan_app.py` | Holoscan operator graph for Thor |
| `server.py`, `web/` | Web UI (waterfall, signals, audio) |

## Roadmap

1. **Software core**: this release.
2. **Wideband front end**: a 25 GbE source (USRP X410 or FPGA/ADC through the Holoscan Sensor Bridge) at 100–500 MSps, with GPUDirect so IQ lands straight in GPU memory.
3. **AI layer**: a TensorRT modulation classifier, anomaly/interference detection, FT8/APRS/ADS-B decoders, and a local LLM band summary. Feeds Orca, Uranus and Tradewind.
4. **Product**: T4000 module on a custom carrier board, rugged enclosure, GNSS timing for multi-unit direction finding.

Receive-only by design. Transmit will come later as an option the user enables, following the rules of their region.
