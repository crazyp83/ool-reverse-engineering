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
- Hub/group short address: the same 2-byte group id used on the TCP device list (big-endian u16). Documentation uses the clearly fake value `12 34` as an **example** of the format. The live group id is the low 16 bits of the hub's Wi-Fi station MAC (the Ethernet MAC is that address plus 3 on this ESP32).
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
| `F1` | Pair (bind) | Opcode plus a 6-byte device key and a slot byte (sent for `a5 01`), ~500 ms between keys | High |
| `F2` | Reset sequence | Related to super-reset | High |
| `F5` | Power | `[id \| F5 \| 00 …]` = off; `F5 01` in on/BT paths | Confirmed (off) |
| `F9` | Unpair (unbind) | Opcode plus a 6-byte device key (sent for `a5 02`) | High |
| `FB` | Bluetooth flag | `[… \| FB \| 0 \| 0/1 \| 0…]` | Confirmed |
| `FD` | Control / RX | TX `FF FF FD …`; also accepted on RX | High |
| `FE` | Broadcast | `FF FF FE …` | Confirmed |

Power on does not send a lone "ON" opcode; the hub re-pushes the current theme, color, or music path. Theme and color changes go out after a short delay (about 30–50 ms). Exact pair/unpair key byte placement and speaker beat packets still need a radio capture. Beat sync is inferred to run speaker-to-lights on this same 2.4 GHz link, not through the hub per beat.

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
- 2 unlabeled corner outlets. The manual's wording ("six outlets… each outlet is rated for a maximum of 1.25 Amps") applies to all six. Spare fuse in the box: 8 A, 125 V. The manual advises against operating the box in extreme weather.

A live test on 6 December 2026 found that **all 6 are hub-switched**, including the corner outlets:

- Steady on while the show is on
- Off when the show is off
- They flash with the built-in show music

The outlets are **separate channels**. Two of them blinked at clearly different rates during the same song. The box generates that pattern itself. The hub only sends the same on/off, theme, and music commands it sends to every other device; no per-outlet command is known. Independent outlet control would need a radio capture (see [radio-plan.md](radio-plan.md) and [roadmap.md](roadmap.md)).

## Device types

The hub's device list (`a5 00 01`) holds a 6-byte key per device. The first two bytes, little-endian, are the **product id**. The official app only turns that id into a name (and uses a few ids to unlock Op. 2 features); **neither the app nor the hub firmware carries any capability data** (single color versus color, outlets, Bluetooth). The hub sends one theme, color, and music payload to every device and each device renders it itself, so "single color" behavior is a property of the hardware. Gemmy notes that previous-generation lights glow warm white during the six Op. 2 songs.

Audio-capable items fall into two groups:

- **Original-6 audio** (product ids 2, 3, 4, 5): the first-generation Speaker, Lightshow Box, and Projection Sets. They play songs 1–6 only. Confirmed on a Lightshow Box (id 3): ids 6–10 were silent (id 11 not captured, treated as silent).
- **Op. 2 audio** (product ids 32, 45, 46, 47, 53): the Universal Virtuoso Speaker, Merry Moves Spotlight Set, Speaker Op. 2, Premium Speaker Op. 2, and an unnamed id 53. These are what the official app uses to unlock songs 7–12. Official notes (App Store 3.1.8/3.1.9 and a 2026-10-23 Gemmy release) also require a 2024–2025 or Op. 2 hub.

Hub limits: **60 items** per hub (Gemmy FAQ and the app's limit; the firmware's bind handler has no cap other than frame length). Up to about 216 W (1.8 A) of lights end to end on one plug. The columns below say where each fact comes from: *app* = names in the app source, *official* = Gemmy manuals, FAQ, product pages.

### Original generation ("Op. 1")

| Id | App name | Class | Notes |
|----|----------|-------|-------|
| 1, 14 | Lightshow Tree | Tree | |
| 2 | Speaker | **Speaker** | Bluetooth speaker |
| 3 | Lightshow Box | **Speaker + 6 outlets** | The Lightshow Box with Speaker: 6 hub-switched outlets, Bluetooth, built-in songs 0–5, keypad timer. Confirmed 2026-12-06: ids 0–5 play the original six songs; ids 6–10 were silent (id 11 not captured, treated as silent) |
| 4 | Projection Set of 5 | Projector | Bluetooth, speaker-style buttons |
| 5 | Projection Set of 3 | Projector | Bluetooth, fuse in the plug |
| 6 | SnowFlurry | Décor | |
| 7 | Edison Light Bulb | Bulb | |
| 12 | TubeLights Pathway | Pathway | |
| 15 | 22" Moravian Star | Décor | |
| 17 | Candy Cane Arch Pathway | Pathway | |
| 18 | 12' Rope Light | Rope | |
| 21 | 36" Snowflake | Décor | |
| 128, 129 | Topiary Tree | Tree | |
| 130, 131 | Mini Light String / Mini Lights | String | Official listing: color-changing |
| 132, 133 | C9 Light String / C9 Lights | String | 24 W per string |
| 134 | Hanging Snowflake | Décor | |
| 135–137, 150 | *(no name in the app)* | ? | The app shows the hex key |
| 138, 139 | Lighted Wreath / Wreath | Décor | |
| 140, 141 | Lighted Garland / Garland | Décor | |
| 142, 143 | G100 Light String / G100 Lights | String | |
| 144 | Faceted Icicle Light String | String | |
| 145 | Color Changing Icicle | String | Named color-changing |
| 146, 147 | Dancing Icicle | String | |
| 148, 149 | Candy Cane Pathway | Pathway | |
| 151 | Snowman Pathway | Pathway | |
| 152 | C7 Light String | String | |
| 153 | Hanging Sign | Décor | |
| 160 | Gift Box Pathway | Pathway | |
| 161 | NetLight | Net | |
| 162 | 48" Snowman | Décor | |
| 163 | 36" Gift Stack | Décor | |

### Op. 2

| Id | App name | Class |
|----|----------|-------|
| 22 | 24" Tube Light Starburst | Décor |
| 23 | Star Tree Topper | Décor |
| 25 | Tree Kit | Tree |
| 29 | Snowflake Ornament Garland | Décor |
| 31 | Wire Frame Ornament | Décor |
| **32** | **Virtuoso Speaker** | **Speaker** (unlocks 12 songs) |
| 33 | Snowflake Pathway | Pathway |
| 34 | C9 Light String | String |
| 35 | Curtain Light | Curtain (official: 12 animated scenes; the app only changes color) |
| 36 | Candy Cane Pathway | Pathway |
| 37 | NetLight | Net |
| 38 | TubeLights | Pathway |
| 39 | Modern Angled Icicle | String |
| 40 | Candy Cane Lightshow Pathway Arch | Pathway |
| 41 | Rope Light | Rope |
| 42 | 36" Snowflake | Décor |
| 43 | Edison Style Bulb | Bulb |
| 44 | 22" Moravian Star | Décor |
| 45 | Merry Moves Projection Set | **Projector** (also unlocks 12 songs) |
| **46** | **Speaker** | **Speaker** (unlocks 12 songs) |
| **47** | **Premium Speaker** | **Speaker** (unlocks 12 songs) |
| 48 | Lightshow Christmas Tree | Tree |
| 49 | 24' Lighted Spheres | Décor |
| 50 | Blow Mold Christmas Bulb | Décor |
| 51 | Dancing Light String | String |
| 53 | *(no name in the app)* | Speaker-class: it unlocks 12 songs |
| 54 | 12' Lighted Spheres | Décor |

Ids not listed are unknown. Ids 2/3 and 32/46/47 are the speakers. The product ids that unlock Op. 2 features are 32, 45, 46, 47, and 53. The "Class" column is inferred from the name and Gemmy's product pages, not read from the device. Numbers for the Lightshow Box, projection sets, the 60-item limit, and the 216 W limit come from Gemmy's manuals and FAQ.

### Official Op. 2 statements

Paraphrased from the [App Store version history](https://apps.apple.com/us/app/orchestra-of-lights/id1432527373) (3.1.8 on 2025-08-29 and 3.1.9 on 2026-08-26), [orchestraoflights.com](https://orchestraoflights.com/), and Gemmy's Op. 2 press release (PR Newswire, 2026-10-23):

- Songs 7–12 need two things: an **Op. 2 hub or a 2024–2025 hub** (GPO883047B, the 2024 V2, is in that group) **and** an Op. 2 speaker item.
- The named Op. 2 speakers are the **Universal Virtuoso Speaker** (six plug-in ports; successor to the Lightshow Box) and the **Illuminations Merry Moves Spotlight Set** (FCC ID [GPO882350](https://fccid.io/GPO882350)).
- During those new songs, previous-generation items are described as glowing warm / complementary white.
- The Op. 2 hub is said to control up to 60 items and the collection is sold at Lowe's.
- 2026 items called out officially include the Curtain Light (12 animated scenes), Starburst, Christmas Bulb blow mold, a 6-ft Christmas Tree, a Spheres set, C9, icicle and rope strings, and Snowflake, Candy Cane, and Arch pathway markers.
- App Store 3.1.8 notes 2025 hub enhancements: faster scanning, and faster binding and super-reset. 3.1.9 is the Op. 2 app release.

This is why the integration hides songs 7–12 until an Op. 2-capable speaker or projector (product ids 32, 45, 46, 47, or 53) is in the paired list: the songs live in the speaker, not in the hub.

### Op. 2 hub (model 881995) — no public internals

Model **881995** (Lowe's item 8251727) is the current hub on [the official products page](https://orchestraoflights.com/products/). There is **no FCC grant** under that model number, and a 2026-12-06 search of FCC/ISED listings, YouTube, Reddit, Lowe's, GitHub, Hackaday, and image queries found **no teardown or internal photos**. Official marketing photos show only the closed case (white "Op.2" lid, gold sides, Ethernet, 5 V barrel, reset button, external antenna, two LEDs). Chips are unknown. See [hub-versions.md](hub-versions.md#op-2-hub-881995--teardown-search-2026-12-06).
