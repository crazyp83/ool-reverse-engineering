# Hardware

Identifications come from public FCC exhibits and from static analysis of the hub firmware bundled in the official app. Chip names use two confidence levels: **confirmed marking** (read from a photo or stated in a test report) and **inferred** (function or family from placement, pinout, or context). Block diagrams and schematics for the 2024 filings are long-term confidential and were not available.

Photos are not included in this repository. Use the official exhibits on [fccid.io](https://fccid.io/).

## Related FCC IDs

| FCC ID | Product (as listed) | Notes |
|--------|---------------------|-------|
| [GPO883047B](https://fccid.io/GPO883047B) | 2024 Hub V2, model 883047 | Primary hub studied here |
| [GPO883047](https://fccid.io/GPO883047) | 2023 Hub (non-B) | Predecessor |
| [GPO114357](https://fccid.io/GPO114357) | 2018 indoor hub | Earlier generation |
| [GPO883103B](https://fccid.io/GPO883103B) | 2024 Lightshow Box w/Speaker | Speaker + proprietary 2.4 GHz |
| [GPO883104B](https://fccid.io/GPO883104B) | 2024 Lightshow Projection V2 | Projector |
| [GPO113687](https://fccid.io/GPO113687) | 2018 light strings | Still the current string radio family |

Other GPO filings that look OOL-adjacent include pathway stakes, Edison bulbs, tube lights, earlier speakers and trees, Hollygram, and AppLights. They were not all photographed for this project.

The 2024 hub grant is a composite device: Wi-Fi DTS, BLE DTS, and a proprietary 2.4 GHz DXX radio. Test lab: Shenzhen STS. PCB silkscreen: **ECB83047**. The test adapter was a 100–240 V, 0.2 A supply; the hub itself takes **DC 5 V / 1000 mA**, with on-board regulators producing 3.3 V for the ESP32 and the radio module.

## Hub chips (GPO883047B)

| Role | Identification | Confidence |
|------|----------------|------------|
| Application SoC | ESP-WROOM-32D (ESP32) | Confirmed (module marking + firmware target) |
| Ethernet PHY | RTL8201F | Confirmed from hub teardown / photos used in the research notes |
| 2.4 GHz show radio | EC24RF30P-class module, nRF24 / SI24R1 / BK242x family | Inferred from module silk, pinout, and FCC GFSK parameters |
| Wi-Fi / BLE | The ESP32's built-in 2.4 GHz radio | Confirmed |

Accessories (speaker and projector) each have their own EC24RF30P-class show radio plus an Actions Bluetooth audio SoC (ATS28xx-class) for classic Bluetooth audio on the speaker path.

## Proprietary 2.4 GHz radio

FCC reports for the hub and accessories agree on three **non-hopping** GFSK channels:

- 2420 MHz
- 2443 MHz
- 2465 MHz

(nRF-style `RF_CH` = 20 / 43 / 65.) Data rate and on-air CRC are not stated. Hub test-mode timing was about 1.62 ms on, period ~10.59 ms (~15% duty). Accessories were measured as three 0.64 ms bursts, period ~10.76 ms.

## ESP32-to-radio SPI (bit-bang)

The hub firmware talks to the radio module with **software bit-bang SPI**, not the ESP32 hardware SPI driver. Transactions are half-duplex (a write and a read are separate CS frames). Every payload the ESP clocks is **10 bytes**. The image contains no nRF-style register writes; the module appears to own RF_SETUP, channel, address width, and CRC.

| Signal | ESP32 GPIO | Notes |
|--------|------------|-------|
| CS | 14 | Idle high |
| CLK | 12 | Software clock |
| MOSI | 13 | |
| MISO | 15 | Input; also polled between transfers |
| RST | 4 | Held high after configure (active-low reset released) |

These five signals match the EC24RF30P module pins (CS, CLK, MOSI, MOSO, 3.3V, GND, RST, plus an unlabeled eighth pin that may be CE/IRQ or unused).

## Radio payload format

The 10-byte buffer the hub clocks to the module, confirmed from firmware:

```
[0] [1]  destination / group address (2 bytes)
[2]      opcode
[3..9]   parameters, often zero-padded
```

- Broadcast / wildcard address: `FF FF`
- Hub/group short address: the same 2-byte group id used on the TCP device list (big-endian u16). Documentation uses `12 34` as an **example** of the format. That short id is not simply the last two bytes of the Ethernet MAC.
- Special reply path also uses `00 00` with opcode `EF`

Known opcodes (hub → devices unless noted):

| Op | Role | Payload shape | Confidence |
|----|------|---------------|------------|
| `01` | Music | `[id \| 01 \| sub \| arg \| 0…]` | Confirmed |
| `02` | Theme | `[id \| 02 \| theme \| effect \| 0…]` | Confirmed |
| `03` | Color | `[id \| 03 \| R \| G \| B \| 0…]` (brightness is not on the air; RGB is already scaled) | Confirmed |
| `11` | Music (alt) | With the music play path | High |
| `DD` | Clear | `FF FF DD …` | High |
| `EF` | Ack | Both directions; `00 00 EF …` | Confirmed |
| `F0` | Id announce | `[id \| F0 …]` or `FF FF F0 …` | Confirmed |
| `F2` | Reset sequence | Related to super-reset | High |
| `F5` | Power | `[id \| F5 \| 00 …]` = off; `F5 01` in on/BT paths | Confirmed (off) |
| `F9` | Bind key | Opcode plus a 6-byte device key, ~500 ms between keys | High |
| `FB` | Bluetooth flag | `[… \| FB \| 0 \| 0/1 \| 0…]` | Confirmed |
| `FD` | Control / RX | TX `FF FF FD …`; also accepted on RX | High |
| `FE` | Broadcast | `FF FF FE …` | Confirmed |

Power on does not send a lone "ON" opcode; the hub re-pushes the current theme, color, or music path. Theme and color changes go out after a short delay (about 30–50 ms). Exact bind-key byte placement and speaker beat packets still need a radio capture. Beat sync is inferred to run speaker-to-lights on this same 2.4 GHz link, not through the hub per beat.

## UART header

FCC internal photos show an unlabeled **5-pin through-hole header (P1)** on the hub. A typical ESP32 layout would be 3.3 V, GND, TX0, RX0, and IO0 (or EN). That mapping is **not silkscreen-confirmed**. Treat it as a likely UART0 + boot strap until a continuity check to the WROOM pins proves it.

- Console is almost certainly **UART0** (GPIO1 TX, GPIO3 RX).
- Inferred baud: **115200 8N1** (ESP-IDF default). The ROM may also print at 74880 before the app starts.
- Logic must be **3.3 V only**. Do not apply 5 V to ESP32 or radio pins. Power the hub from its 5 V adapter; a USB-UART should supply logic only.

The bundled firmware image is a plaintext ESP image (`0xE9`) with `secure_version` 0 and no flash-encryption strings. A serial backup with esptool is likely possible, but confirm the live chip's security info before relying on that.

## BLE

The hub has a BLE radio (FCC). The official app uses BLE during setup (scan names containing `OOL`; a GATT service with write and notify characteristics). Day-to-day show control is the local TCP protocol, not BLE. Speaker audio from a phone is classic Bluetooth to the speaker, not the hub.

## Lightshow Box outlets

The Lightshow Box (speaker / light-show box, FCC ID [GPO883103B](https://fccid.io/GPO883103B)) has **6 AC outlets**:

- 4 side outlets, each labeled 125 V, 60 Hz, max **1.25 A**
- 2 unlabeled corner outlets

A live test on 6 December 2026 found that **all 6 are hub-switched**, including the corner outlets:

- Steady on while the show is on
- Off when the show is off
- They flash with the built-in show music

The outlets are **separate channels**. Two of them blinked at clearly different rates during the same song. The box generates that pattern itself. The hub only sends the same on/off, theme, and music commands it sends to every other device; no per-outlet command is known. Independent outlet control would need a radio capture (see [radio-plan.md](radio-plan.md) and [roadmap.md](roadmap.md)).
