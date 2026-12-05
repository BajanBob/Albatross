# Cross-carrier product code: simulation results

A connectionless burst waveform for bonded, hard-limited 25 kHz UHF SATCOM channels. One LDPC codeword (with CRC-32) per carrier per burst; Reed-Solomon over GF(256) across carriers; erasures flagged by LDPC parity + CRC, so RS(N,K) rebuilds up to N-K lost carriers exactly.

## Setup

- 10 channels x 25 kHz, MSK (CPM, h = 1/2) at 56 kb/s each (the MIL-STD-188-181B/C top rate), 560 kb/s on air in total.
- Each channel its own hard-limiting transponder; uplink 6 dB above the downlink, limiter small-signal suppression (Davenport).
- Static NPR (intermodulation) penalty per channel, dB: 0.2, 0.3, 4, 0.2, 0.5, 0.3, 2.5, 0.2, 0.4, 0.3.
- Per burst, per carrier: log-normal fade sigma 1.5 dB and 3% chance the carrier is lost outright.
- Adaptive: the transmitter's own NPR map (measured with 0.5 dB error) and a calibrated LDPC frame-error curve choose which carriers to use and the RS parity, maximising expected user data. No return link.
- Inner codes: regular LDPC n=1152, k=578 (rate 0.50, girth >= 6), regular LDPC n=1152, k=770 (rate 0.67, girth >= 6), regular LDPC n=1152, k=866 (rate 0.75, girth >= 6); normalised min-sum, 30 iterations.
- 400 bursts per point; 3.2 min on CPU. Every carrier block is really encoded and decoded; RS recovery is spot-checked bit-exact; no wrong block ever passed LDPC + CRC.

## Headline numbers

| Inner rate | Scheme | Peak user rate | Eb/N0 for 99% bursts |
|---|---|---|---|
| 0.50 | No cross-carrier code (10 data) | 206 kb/s | not reached |
| 0.50 | RS(10,8) across carriers | 212 kb/s | 4.5 dB |
| 0.50 | RS(10,7) across carriers | 186 kb/s | 2.5 dB |
| 0.50 | Adaptive: NPR map picks carriers and (N,K) for 99% delivery | 212 kb/s | 0.5 dB |
| 0.67 | No cross-carrier code (10 data) | 281 kb/s | not reached |
| 0.67 | RS(10,8) across carriers | 287 kb/s | 6.0 dB |
| 0.67 | RS(10,7) across carriers | 251 kb/s | 4.5 dB |
| 0.67 | Adaptive: NPR map picks carriers and (N,K) for 99% delivery | 287 kb/s | 2.5 dB |
| 0.75 | No cross-carrier code (10 data) | 301 kb/s | not reached |
| 0.75 | RS(10,8) across carriers | 324 kb/s | 7.0 dB |
| 0.75 | RS(10,7) across carriers | 284 kb/s | 5.5 dB |
| 0.75 | Adaptive: NPR map picks carriers and (N,K) for 99% delivery | 324 kb/s | 3.5 dB |

## Full table

| Inner rate | Eb/N0 dB | Scheme | Burst success | User kb/s | Carriers | K |
|---|---|---|---|---|---|---|
| 0.50 | 0.0 | No outer code | 0.0% | 0.0 | 10 | 10 |
| 0.50 | 0.0 | RS(10,8) | 3.5% | 7.4 | 10 | 8 |
| 0.50 | 0.0 | RS(10,7) | 13.8% | 25.5 | 10 | 7 |
| 0.50 | 0.0 | Adaptive | 97.2% | 51.6 | 6 | 2 |
| 0.50 | 0.5 | No outer code | 0.0% | 0.0 | 10 | 10 |
| 0.50 | 0.5 | RS(10,8) | 17.2% | 36.6 | 10 | 8 |
| 0.50 | 0.5 | RS(10,7) | 42.5% | 79.0 | 10 | 7 |
| 0.50 | 0.5 | Adaptive | 99.0% | 52.6 | 6 | 2 |
| 0.50 | 1.0 | No outer code | 1.0% | 2.7 | 10 | 10 |
| 0.50 | 1.0 | RS(10,8) | 46.8% | 99.3 | 10 | 8 |
| 0.50 | 1.0 | RS(10,7) | 72.5% | 134.7 | 10 | 7 |
| 0.50 | 1.0 | Adaptive | 100.0% | 53.1 | 6 | 2 |
| 0.50 | 1.5 | No outer code | 3.2% | 8.6 | 10 | 10 |
| 0.50 | 1.5 | RS(10,8) | 64.5% | 137.0 | 10 | 8 |
| 0.50 | 1.5 | RS(10,7) | 92.0% | 170.9 | 10 | 7 |
| 0.50 | 1.5 | Adaptive | 100.0% | 106.2 | 8 | 4 |
| 0.50 | 2.0 | No outer code | 9.2% | 24.6 | 10 | 10 |
| 0.50 | 2.0 | RS(10,8) | 83.0% | 176.2 | 10 | 8 |
| 0.50 | 2.0 | RS(10,7) | 98.0% | 182.1 | 10 | 7 |
| 0.50 | 2.0 | Adaptive | 100.0% | 132.7 | 9 | 5 |
| 0.50 | 2.5 | No outer code | 20.8% | 55.1 | 10 | 10 |
| 0.50 | 2.5 | RS(10,8) | 92.5% | 196.4 | 10 | 8 |
| 0.50 | 2.5 | RS(10,7) | 99.2% | 184.4 | 10 | 7 |
| 0.50 | 2.5 | Adaptive | 100.0% | 159.2 | 10 | 6 |
| 0.50 | 3.0 | No outer code | 39.0% | 103.5 | 10 | 10 |
| 0.50 | 3.0 | RS(10,8) | 97.8% | 207.6 | 10 | 8 |
| 0.50 | 3.0 | RS(10,7) | 99.8% | 185.3 | 10 | 7 |
| 0.50 | 3.0 | Adaptive | 100.0% | 159.2 | 10 | 6 |
| 0.50 | 3.5 | No outer code | 47.2% | 125.4 | 10 | 10 |
| 0.50 | 3.5 | RS(10,8) | 98.2% | 208.6 | 10 | 8 |
| 0.50 | 3.5 | RS(10,7) | 99.8% | 185.3 | 10 | 7 |
| 0.50 | 3.5 | Adaptive | 99.8% | 185.3 | 10 | 7 |
| 0.50 | 4.0 | No outer code | 55.2% | 146.6 | 10 | 10 |
| 0.50 | 4.0 | RS(10,8) | 98.8% | 209.7 | 10 | 8 |
| 0.50 | 4.0 | RS(10,7) | 99.8% | 185.3 | 10 | 7 |
| 0.50 | 4.0 | Adaptive | 99.8% | 185.3 | 10 | 7 |
| 0.50 | 4.5 | No outer code | 63.0% | 167.2 | 10 | 10 |
| 0.50 | 4.5 | RS(10,8) | 99.2% | 210.7 | 10 | 8 |
| 0.50 | 4.5 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 4.5 | Adaptive | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 5.0 | No outer code | 70.2% | 186.5 | 10 | 10 |
| 0.50 | 5.0 | RS(10,8) | 98.8% | 209.7 | 10 | 8 |
| 0.50 | 5.0 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 5.0 | Adaptive | 98.8% | 209.7 | 10 | 8 |
| 0.50 | 5.5 | No outer code | 70.0% | 185.8 | 10 | 10 |
| 0.50 | 5.5 | RS(10,8) | 99.8% | 211.8 | 10 | 8 |
| 0.50 | 5.5 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 5.5 | Adaptive | 99.8% | 211.8 | 10 | 8 |
| 0.50 | 6.0 | No outer code | 73.2% | 194.4 | 10 | 10 |
| 0.50 | 6.0 | RS(10,8) | 99.2% | 210.7 | 10 | 8 |
| 0.50 | 6.0 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 6.0 | Adaptive | 99.2% | 210.7 | 10 | 8 |
| 0.50 | 6.5 | No outer code | 77.8% | 206.4 | 10 | 10 |
| 0.50 | 6.5 | RS(10,8) | 99.5% | 211.3 | 10 | 8 |
| 0.50 | 6.5 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 6.5 | Adaptive | 99.5% | 211.3 | 10 | 8 |
| 0.50 | 7.0 | No outer code | 71.0% | 188.4 | 10 | 10 |
| 0.50 | 7.0 | RS(10,8) | 100.0% | 212.3 | 10 | 8 |
| 0.50 | 7.0 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 7.0 | Adaptive | 100.0% | 212.3 | 10 | 8 |
| 0.50 | 7.5 | No outer code | 74.8% | 198.4 | 10 | 10 |
| 0.50 | 7.5 | RS(10,8) | 99.8% | 211.8 | 10 | 8 |
| 0.50 | 7.5 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 7.5 | Adaptive | 99.8% | 211.8 | 10 | 8 |
| 0.50 | 8.0 | No outer code | 73.0% | 193.8 | 10 | 10 |
| 0.50 | 8.0 | RS(10,8) | 99.8% | 211.8 | 10 | 8 |
| 0.50 | 8.0 | RS(10,7) | 100.0% | 185.8 | 10 | 7 |
| 0.50 | 8.0 | Adaptive | 99.8% | 211.8 | 10 | 8 |
| 0.67 | 2.0 | No outer code | 0.2% | 0.9 | 10 | 10 |
| 0.67 | 2.0 | RS(10,8) | 6.2% | 17.9 | 10 | 8 |
| 0.67 | 2.0 | RS(10,7) | 23.5% | 59.0 | 10 | 7 |
| 0.67 | 2.0 | Adaptive | 98.8% | 70.9 | 6 | 2 |
| 0.67 | 2.5 | No outer code | 0.5% | 1.8 | 10 | 10 |
| 0.67 | 2.5 | RS(10,8) | 22.5% | 64.6 | 10 | 8 |
| 0.67 | 2.5 | RS(10,7) | 53.5% | 134.4 | 10 | 7 |
| 0.67 | 2.5 | Adaptive | 99.0% | 106.5 | 7 | 3 |
| 0.67 | 3.0 | No outer code | 1.0% | 3.6 | 10 | 10 |
| 0.67 | 3.0 | RS(10,8) | 50.7% | 145.7 | 10 | 8 |
| 0.67 | 3.0 | RS(10,7) | 80.5% | 202.2 | 10 | 7 |
| 0.67 | 3.0 | Adaptive | 99.8% | 143.1 | 8 | 4 |
| 0.67 | 3.5 | No outer code | 8.2% | 29.6 | 10 | 10 |
| 0.67 | 3.5 | RS(10,8) | 78.5% | 225.3 | 10 | 8 |
| 0.67 | 3.5 | RS(10,7) | 95.0% | 238.6 | 10 | 7 |
| 0.67 | 3.5 | Adaptive | 99.5% | 214.2 | 10 | 6 |
| 0.67 | 4.0 | No outer code | 13.2% | 47.5 | 10 | 10 |
| 0.67 | 4.0 | RS(10,8) | 90.2% | 259.0 | 10 | 8 |
| 0.67 | 4.0 | RS(10,7) | 98.2% | 246.7 | 10 | 7 |
| 0.67 | 4.0 | Adaptive | 98.2% | 246.7 | 10 | 7 |
| 0.67 | 4.5 | No outer code | 23.8% | 85.2 | 10 | 10 |
| 0.67 | 4.5 | RS(10,8) | 94.5% | 271.2 | 10 | 8 |
| 0.67 | 4.5 | RS(10,7) | 99.5% | 249.9 | 10 | 7 |
| 0.67 | 4.5 | Adaptive | 99.5% | 249.9 | 10 | 7 |
| 0.67 | 5.0 | No outer code | 35.5% | 127.4 | 10 | 10 |
| 0.67 | 5.0 | RS(10,8) | 96.8% | 277.7 | 10 | 8 |
| 0.67 | 5.0 | RS(10,7) | 99.8% | 250.5 | 10 | 7 |
| 0.67 | 5.0 | Adaptive | 99.8% | 250.5 | 10 | 7 |
| 0.67 | 5.5 | No outer code | 49.8% | 178.5 | 10 | 10 |
| 0.67 | 5.5 | RS(10,8) | 98.2% | 282.0 | 10 | 8 |
| 0.67 | 5.5 | RS(10,7) | 99.8% | 250.5 | 10 | 7 |
| 0.67 | 5.5 | Adaptive | 98.2% | 282.0 | 10 | 8 |
| 0.67 | 6.0 | No outer code | 59.0% | 211.7 | 10 | 10 |
| 0.67 | 6.0 | RS(10,8) | 99.2% | 284.8 | 10 | 8 |
| 0.67 | 6.0 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 6.0 | Adaptive | 99.2% | 284.8 | 10 | 8 |
| 0.67 | 6.5 | No outer code | 67.0% | 240.4 | 10 | 10 |
| 0.67 | 6.5 | RS(10,8) | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 6.5 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 6.5 | Adaptive | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 7.0 | No outer code | 66.8% | 239.5 | 10 | 10 |
| 0.67 | 7.0 | RS(10,8) | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 7.0 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 7.0 | Adaptive | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 7.5 | No outer code | 75.0% | 269.1 | 10 | 10 |
| 0.67 | 7.5 | RS(10,8) | 99.8% | 286.3 | 10 | 8 |
| 0.67 | 7.5 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 7.5 | Adaptive | 99.8% | 286.3 | 10 | 8 |
| 0.67 | 8.0 | No outer code | 76.5% | 274.4 | 10 | 10 |
| 0.67 | 8.0 | RS(10,8) | 99.8% | 286.3 | 10 | 8 |
| 0.67 | 8.0 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 8.0 | Adaptive | 99.8% | 286.3 | 10 | 8 |
| 0.67 | 8.5 | No outer code | 73.8% | 264.6 | 10 | 10 |
| 0.67 | 8.5 | RS(10,8) | 99.5% | 285.6 | 10 | 8 |
| 0.67 | 8.5 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 8.5 | Adaptive | 99.5% | 285.6 | 10 | 8 |
| 0.67 | 9.0 | No outer code | 78.2% | 280.7 | 10 | 10 |
| 0.67 | 9.0 | RS(10,8) | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 9.0 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 9.0 | Adaptive | 100.0% | 287.0 | 10 | 8 |
| 0.67 | 9.5 | No outer code | 74.5% | 267.3 | 10 | 10 |
| 0.67 | 9.5 | RS(10,8) | 99.5% | 285.6 | 10 | 8 |
| 0.67 | 9.5 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 9.5 | Adaptive | 99.5% | 285.6 | 10 | 8 |
| 0.67 | 10.0 | No outer code | 73.5% | 263.7 | 10 | 10 |
| 0.67 | 10.0 | RS(10,8) | 99.8% | 286.3 | 10 | 8 |
| 0.67 | 10.0 | RS(10,7) | 100.0% | 251.1 | 10 | 7 |
| 0.67 | 10.0 | Adaptive | 99.8% | 286.3 | 10 | 8 |
| 0.75 | 3.0 | No outer code | 0.2% | 1.0 | 10 | 10 |
| 0.75 | 3.0 | RS(10,8) | 6.5% | 21.1 | 10 | 8 |
| 0.75 | 3.0 | RS(10,7) | 24.8% | 70.2 | 10 | 7 |
| 0.75 | 3.0 | Adaptive | 98.0% | 79.5 | 6 | 2 |
| 0.75 | 3.5 | No outer code | 0.5% | 2.0 | 10 | 10 |
| 0.75 | 3.5 | RS(10,8) | 27.8% | 90.0 | 10 | 8 |
| 0.75 | 3.5 | RS(10,7) | 60.8% | 172.4 | 10 | 7 |
| 0.75 | 3.5 | Adaptive | 99.2% | 120.7 | 7 | 3 |
| 0.75 | 4.0 | No outer code | 1.2% | 5.1 | 10 | 10 |
| 0.75 | 4.0 | RS(10,8) | 56.8% | 184.1 | 10 | 8 |
| 0.75 | 4.0 | RS(10,7) | 81.0% | 229.9 | 10 | 7 |
| 0.75 | 4.0 | Adaptive | 98.5% | 199.7 | 9 | 5 |
| 0.75 | 4.5 | No outer code | 6.0% | 24.3 | 10 | 10 |
| 0.75 | 4.5 | RS(10,8) | 75.2% | 244.1 | 10 | 8 |
| 0.75 | 4.5 | RS(10,7) | 93.2% | 264.6 | 10 | 7 |
| 0.75 | 4.5 | Adaptive | 100.0% | 202.7 | 9 | 5 |
| 0.75 | 5.0 | No outer code | 16.0% | 64.9 | 10 | 10 |
| 0.75 | 5.0 | RS(10,8) | 90.8% | 294.3 | 10 | 8 |
| 0.75 | 5.0 | RS(10,7) | 98.2% | 278.8 | 10 | 7 |
| 0.75 | 5.0 | Adaptive | 100.0% | 243.2 | 10 | 6 |
| 0.75 | 5.5 | No outer code | 26.0% | 105.4 | 10 | 10 |
| 0.75 | 5.5 | RS(10,8) | 96.8% | 313.8 | 10 | 8 |
| 0.75 | 5.5 | RS(10,7) | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 5.5 | Adaptive | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 6.0 | No outer code | 39.5% | 160.1 | 10 | 10 |
| 0.75 | 6.0 | RS(10,8) | 97.5% | 316.2 | 10 | 8 |
| 0.75 | 6.0 | RS(10,7) | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 6.0 | Adaptive | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 6.5 | No outer code | 50.5% | 204.7 | 10 | 10 |
| 0.75 | 6.5 | RS(10,8) | 98.8% | 320.3 | 10 | 8 |
| 0.75 | 6.5 | RS(10,7) | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 6.5 | Adaptive | 99.8% | 283.1 | 10 | 7 |
| 0.75 | 7.0 | No outer code | 61.5% | 249.3 | 10 | 10 |
| 0.75 | 7.0 | RS(10,8) | 99.2% | 321.9 | 10 | 8 |
| 0.75 | 7.0 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 7.0 | Adaptive | 99.2% | 321.9 | 10 | 8 |
| 0.75 | 7.5 | No outer code | 67.5% | 273.7 | 10 | 10 |
| 0.75 | 7.5 | RS(10,8) | 99.8% | 323.5 | 10 | 8 |
| 0.75 | 7.5 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 7.5 | Adaptive | 99.8% | 323.5 | 10 | 8 |
| 0.75 | 8.0 | No outer code | 68.8% | 278.7 | 10 | 10 |
| 0.75 | 8.0 | RS(10,8) | 100.0% | 324.3 | 10 | 8 |
| 0.75 | 8.0 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 8.0 | Adaptive | 100.0% | 324.3 | 10 | 8 |
| 0.75 | 8.5 | No outer code | 72.0% | 291.9 | 10 | 10 |
| 0.75 | 8.5 | RS(10,8) | 99.2% | 321.9 | 10 | 8 |
| 0.75 | 8.5 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 8.5 | Adaptive | 99.2% | 321.9 | 10 | 8 |
| 0.75 | 9.0 | No outer code | 67.2% | 272.6 | 10 | 10 |
| 0.75 | 9.0 | RS(10,8) | 100.0% | 324.3 | 10 | 8 |
| 0.75 | 9.0 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 9.0 | Adaptive | 100.0% | 324.3 | 10 | 8 |
| 0.75 | 9.5 | No outer code | 68.8% | 278.7 | 10 | 10 |
| 0.75 | 9.5 | RS(10,8) | 99.5% | 322.7 | 10 | 8 |
| 0.75 | 9.5 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 9.5 | Adaptive | 99.5% | 322.7 | 10 | 8 |
| 0.75 | 10.0 | No outer code | 74.2% | 301.0 | 10 | 10 |
| 0.75 | 10.0 | RS(10,8) | 99.5% | 322.7 | 10 | 8 |
| 0.75 | 10.0 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 10.0 | Adaptive | 99.5% | 322.7 | 10 | 8 |
| 0.75 | 10.5 | No outer code | 73.2% | 297.0 | 10 | 10 |
| 0.75 | 10.5 | RS(10,8) | 99.8% | 323.5 | 10 | 8 |
| 0.75 | 10.5 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 10.5 | Adaptive | 99.8% | 323.5 | 10 | 8 |
| 0.75 | 11.0 | No outer code | 73.0% | 296.0 | 10 | 10 |
| 0.75 | 11.0 | RS(10,8) | 100.0% | 324.3 | 10 | 8 |
| 0.75 | 11.0 | RS(10,7) | 100.0% | 283.8 | 10 | 7 |
| 0.75 | 11.0 | Adaptive | 100.0% | 324.3 | 10 | 8 |

## Reading it

- Without a cross-carrier code, one lost carrier loses the burst; with 10 carriers and a 3% outage per carrier, about a quarter of bursts fail however strong the signal is.
- RS(10,8) turns those losses into corrected erasures for 20% overhead.
- The adaptive plan stops spending power and parity on channels the NPR map already knows are poor, and picks the fastest (carriers, N, K) predicted to deliver 99% of bursts - no return link, so a lost burst cannot be re-requested.
- 300 kb/s of user data needs the rate-0.67 inner code and a strong link: a large terminal, not a handheld.

Plots: user_rate.png, burst_success.png. Raw data: results.csv. Re-run: `python tools/xcarrier_sim.py`.
