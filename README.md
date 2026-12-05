# Albatross SDR

GPU-accelerated wideband software-defined radio for **Nvidia Jetson Thor**. Albatross listens across a wide span at once and classifies what it hears. It also runs on any CUDA GPU, or on a plain CPU for development.

> The albatross has the widest wingspan of any bird and crosses whole oceans. Albatross the SDR covers a wide bandwidth and works anywhere: band plans are region-selectable (ITU 1/2/3, plus per-country overrides).

## What it does (v0.3)

**Hears it all.** Demodulators for **AM, synchronous AM, DSB-SC, USB, LSB, CW, NFM and WFM**. Choose **AUTO** and Albatross picks the right one from what it has identified.

**Identifies every signal on screen.** Each detected signal is channelised out of a rolling GPU buffer and classified, with a confidence score and measured parameters:

| Family | Identified as | Measured |
|---|---|---|
| Carrier | CW / unmodulated carrier | — |
| Amplitude | AM, ASK/OOK, DSB-SC, SSB voice | occupied bandwidth |
| Frequency | NFM, WFM, 2/4/8-FSK | deviation, tone shift, baud |
| Phase | BPSK, QPSK/OQPSK, 8PSK | symbol rate |
| QAM | 16-QAM, 64-QAM+ | symbol rate, C42 cumulant |
| Multicarrier | OFDM / spread-spectrum / noise-like | useful-symbol time and subcarrier spacing (from the cyclic prefix), flatness |
| Chirp | LoRa / chirp spread spectrum | chirp bandwidth, sweep direction, symbol time, spreading factor (SF6-12) |

The classifier is an explainable expert system that runs on the GPU. It uses envelope statistics, power-law spectral lines, cyclostationary symbol-rate estimation, fourth-order cumulants, instantaneous-frequency histograms and spectral flatness. The test suite (`pytest tests`) covers all 14 test modulations at 25 dB and 15 dB SNR. Two cases are known limits at 15 dB: AM with weak sidebands reads as a bare carrier, and 64-QAM can read as 16-QAM. A trained neural classifier (TensorRT/ONNX via `ALBATROSS_MODEL`) is the Phase 3 upgrade.

**Names the digital voice system, not just the modulation.** DMR, P25 Phase 1, System Fusion (YSF), M17 and
NXDN96 are all 4-FSK at 4800 symbols/s, so modulation alone can't separate them. Albatross FM-discriminates
the channel, slices symbols at each candidate rate and timing phase, and correlates against each system's
published frame sync words. It reports a system only when the sync recurs at the right frame spacing, or when a
long sync word matches almost perfectly:

| System | Sync word | Symbol rate |
|---|---|---|
| DMR | BS/MS voice and data, direct-mode TS1/TS2 (ETSI TS 102 361) | 4800 |
| P25 Phase 1 | 0x5575F5FF77FF | 4800 |
| System Fusion (YSF) | 0xD471C9634D | 4800 |
| NXDN48 / NXDN96 | FSW 0xCDF59 | 2400 / 4800 |
| M17 | LSF/stream 0x55F7, packet 0x75FF | 4800 |
| D-STAR | GMSK frame sync | 4800 |

The sync words were checked against two working open decoders, DSD-FME and MMDVMHost. Inverted spectrum is
handled and reported. On test signals at 10-25 dB SNR, all seven systems are identified 252/252 times, with no
false reports on 50 ordinary FSK, FM, CW and PSK signals. This is identification only: Albatross does not
decode or decrypt voice.

**ITU emission designators.** Every identified signal carries one, e.g. 11K0F3E, 2K70J3E, 7K60FXE. Standardised
systems use their published designator (DMR 7K60FXE, P25 8K10F1E, NXDN 4K00F1E/8K30F1E, D-STAR 6K00F7W).
Everything else is built from the measured bandwidth and the recognised modulation, and marked *est.*

**Analyst.** Albatross tracks every emitter over time: first and last seen, hits, modulation and band allocation. Press **Report** to get a summary of what's active, what's new, what's outside its expected allocation and what's still unidentified. Point it at a local LLM and it adds an analyst-style assessment. On Jetson Thor the model runs on the device itself, so nothing leaves the box:

```bash
ALBATROSS_LLM_URL=http://localhost:8000/v1 ALBATROSS_LLM_MODEL=<model> python -m albatross ...
```

Any OpenAI-compatible server works: NVIDIA NIM, TensorRT-LLM, vLLM, llama.cpp or Ollama. The report is also at `GET /api/report`, and the raw emitter table at `GET /api/emitters`.

**Bit-level decoding with proven decoders.** `--audio-udp 127.0.0.1:7355` streams the demodulated audio (48 kHz s16le mono) to direwolf (APRS/AX.25), multimon-ng (POCSAG/FLEX/EAS/DTMF), fldigi (RTTY/PSK31/Olivia), WSJT-X (FT8/WSPR) and other decoders.

**Digital voice: discriminator to DSD-FME.** The new **DISC** mode outputs the raw FM discriminator (no de-emphasis, no filtering of the symbol levels). `--disc-tcp 7355` serves it the way SDR++ does, so DSD-FME connects directly:

```bash
python -m albatross --source hackrf --freq 446e6 --rate 10e6 --disc-tcp 7355
dsd-fme -i tcp              # in another window; click the signal in Albatross (AUTO picks DISC for DMR/P25/NXDN/YSF/D-STAR/M17)
```

OP25 and MMDVM-based tools take the same discriminator over `--audio-udp`. Decode only what the law where you are allows.

**Global.** Band plans cover 3 kHz–10.5 GHz: VLF, LW/MW/SW broadcast, every amateur band from 2200 m to 3 cm, marine, aero, GNSS, satcom, ISM, Wi-Fi, 5G n78, X-band and QO-100. They're selectable by ITU region, with per-country overrides.

## Covering 18 kHz to 10 GHz

No single receiver covers this whole range well, so Albatross is built to sit behind whichever front end covers the part you want. `--lo-offset` makes the display show true RF when you use a converter.

| Range | Front end | Albatross flags |
|---|---|---|
| 18 kHz – 60 MHz | Upconverter (e.g. Ham-It-Up, 125 MHz LO) + HackRF | `--source hackrf --lo-offset -125e6 --freq 7.1e6` |
| 18 kHz – 64 MHz | Direct-sampling HF SDR (RX-888, Airspy HF+) via SoapySDR | `--source <driver>` |
| 1 MHz – 6 GHz | HackRF One (your current radio) | `--source hackrf` |
| 1 MHz – 7.2 GHz, up to 400 MHz wide | USRP X410 over 25 GbE (Phase 2) | `--source uhd` |
| 6 – 10.5 GHz | Downconverter / Ku LNB (9.75 GHz LO) into HackRF | `--lo-offset 9750e6 --freq 10489.5e6` |

Albatross only receives. It identifies and measures signals and demodulates analogue voice. It does not break encryption. The laws on monitoring and on disclosing what you hear differ from country to country, so check your national rules.

## Download (Windows & Linux)

**Latest release (v0.3.1), no Python needed:**

- [Albatross-windows-x64.zip](https://github.com/BajanBob/Albatross/releases/download/v0.3.1/Albatross-windows-x64.zip) - Windows desktop folder (exe, launchers, README)
- [Albatross-windows-x64.exe](https://github.com/BajanBob/Albatross/releases/download/v0.3.1/Albatross-windows-x64.exe) - Windows single-file executable (unpacks itself on each start, so it opens a few seconds slower; put hackrf.dll beside it for a HackRF)
- [Albatross-linux-x64.zip](https://github.com/BajanBob/Albatross/releases/download/v0.3.1/Albatross-linux-x64.zip)
- [Source code (zip)](https://github.com/BajanBob/Albatross/archive/refs/tags/v0.3.1.zip)

Every version is on the [Releases page](https://github.com/BajanBob/Albatross/releases).

1. Unzip it anywhere.
2. Run **Start-Demo** (`Start-Demo.bat` / `start-demo.sh`). It opens the web UI on a test band that has one signal of every modulation type.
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
| `dsp.py` | Spectrum, channelizer, detector |
| `demod.py` | AM, SAM, DSB, USB, LSB, CW, NFM, WFM, DISC |
| `modrec.py` | Automatic modulation recognition and parameter measurement (incl. OFDM, LoRa) |
| `syncid.py` | Digital voice system identification by frame sync words |
| `emission.py` | ITU emission designators |
| `ident.py` | One call: modulation + system + designator |
| `xcarrier.py` | Research: cross-carrier product code for bonded UHF SATCOM channels |
| `analyst.py` | Emitter tracking and reports, optional local LLM |
| `classify.py` | Band labels; ONNX/TensorRT model hook (`ALBATROSS_MODEL`) |
| `testsignals.py` | Generators for every modulation (synthetic source and tests) |
| `bandplan.py` | ITU region and country band plans |
| `engine.py` | Processing loop behind the web UI |
| `holoscan_app.py` | Holoscan operator graph for Thor |
| `server.py`, `web/` | Web UI (waterfall, signals, audio) |

## Roadmap

1. **Software core**: done in v0.1. v0.2 added every analogue demodulator, modulation ID and the analyst. v0.3 adds digital voice system ID by sync word, emission designators, OFDM and LoRa measurement, and the discriminator feed for DSD-FME.
2. **Wideband front end**: a 25 GbE source (USRP X410 or FPGA/ADC through the Holoscan Sensor Bridge) at 100–500 MSps, with GPUDirect so IQ lands straight in GPU memory.
3. **AI layer**: a trained TensorRT modulation classifier (more classes, lower SNR), anomaly and interference detection, built-in FT8/APRS/ADS-B decoders, and an agentic analyst that retunes the radio itself to follow up on what it finds. Feeds Orca, Uranus and Tradewind.
4. **Product**: T4000 module on a custom carrier board, rugged enclosure, GNSS timing for multi-unit direction finding.

Receive-only by design. Transmit will come later as an option the user enables, following the rules of their region.

## Research: cross-carrier product code (bonded 25 kHz UHF SATCOM)

`albatross/xcarrier.py` simulates a connectionless burst waveform for bonded, hard-limited 25 kHz UHF SATCOM
channels: one LDPC codeword (with CRC-32) per carrier, a Reed-Solomon code across the carriers so a lost carrier
is corrected, and an adaptive mode that picks carriers and (N, K) from the transmitter's own NPR map with no
return link. Run `python tools/xcarrier_sim.py` (about 3 minutes); results, plots and the report land in
`research/xcarrier/`. Simulation only - it transmits nothing.
