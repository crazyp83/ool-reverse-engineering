# Firmware

Static analysis of the hub firmware that ships inside the official Android app, plus comparison with a live hub that reported **app version 5.8.3** and **radio version 4**. The live hub was not flashed or dumped for this write-up. Vendor source is not included in this repository; findings are described, not pasted as long decompiled listings.

## Images

Two ESP-IDF OTA images were taken from official app packages (not from a hub dump):

| Field | Image from app 4.3.7 | Image from app 3.9.8 |
|-------|----------------------|----------------------|
| Size | 1,568,064 bytes | 1,564,928 bytes |
| Image magic | `0xE9` | `0xE9` |
| Segments | 5 | 5 |
| `app_desc` date | 25 Jun 2025, 15:30:32 | 4 Jan 2025 |
| Project name | `simple_ota` | `simple_ota` |
| IDF string | `v5.3.1-638-ga0f798cfc4-dirty` | same dirty IDF family |
| ASCII `050803` | Present | Absent |

The 4.3.7 image matches the live 5.8.3 lineage (`050803` ↔ 5.8.3). The 3.9.8 image is older. ESP-IDF path strings name `/IDF/examples/ool_gen2/main/simple_ota_example.c`. The chip target is classic ESP32, consistent with the ESP-WROOM-32D module.

`app_desc.secure_version` is 0. Flash-encryption and secure-boot app features were not found. Image-header chip and magic checks are used on OTA; there is no extra application signature beyond HTTPS/TLS.

## Radio driver

See [hardware.md](hardware.md) for pins, the 10-byte payload, and the opcode table. Additional firmware notes:

- The ESP never programs nRF registers (no `RF_CH`, `SETUP_AW`, `EN_AA`, and so on). Those either live in module firmware or are set by an init path that was not isolated as register writes.
- A earlier suspicion that a `14 2B 41` table in DROM was the channel list was a **false positive** (it was a pointer, not RF). Wi-Fi "Channel %d" logs are Wi-Fi scan, not the show radio.
- App-layer address bytes come from a short-id pair in RAM (the TCP group id). Broadcast uses `FF FF`.
- A state blob holds volume, music, theme, effect, pre-scaled RGB, timer, brightness, power, a color/theme/music mode byte, and timezone. TCP handlers update it; an apply path copies fields into a staging buffer; a TX task emits 10-byte frames.
- `a6 0c` (super-reset) clears theme to 0, effect to 4, and related latches, then applies — so the radio is pushed a theme packet after a reset, in addition to the pairing side effects described in [pairing.md](pairing.md).

## Music and beats

The hub sends music fields (song, mode, order, command, volume) over the same 10-byte RF path. Song-progress logs look like hub-side timers ("Played %d/91(S)"), not per-beat ticks.

Low-latency beat sync is **inferred** to be speaker → lights on the proprietary 2.4 GHz link. Each speaker/projector has its own show radio. The hub starts the song and mode; the speaker's Bluetooth DSP can detect beats and the accessory radio can emit short bursts (FCC accessory timing fits "tick" traffic better than the hub's longer test-mode on-time). No per-beat opcode was identified in the hub TX/RX tables, and the hub does not appear to relay beats. The beat packet format is unknown without a capture.

The receive path does listen: it reads 10-byte frames, treats opcode `EF` as a special ack (and may reply), and accepts certain frames whose address matches the hub short id (`F0` / `FD` and related).

## UART, console, backup

Described in [hardware.md](hardware.md). The firmware includes the ESP-IDF UART driver and standard ESP_LOG output. No custom CLI command table was found beyond normal logs and Binding/OTA state prints.

A serial flash backup is a reasonable precaution before any invasive work, using a 3.3 V USB-UART and a confirmed P1 pinout. This project has not performed that backup.

## OTA

| Item | Detail |
|------|--------|
| Local trigger | TCP `a6 bb` + length + HTTPS URL |
| Production URL | `https://cdndraw.echo-xm.com/ool_ota.bin` |
| Implementation | `esp_https_ota` / `esp_ota_ops` |
| Progress | Hub → app `a6 04` / `ab` frames |
| Checks | Magic `0xE9`, chip id, `secure_version` compare |
| Signature | No extra app PKI found; HTTPS + image header |

This project's clients **never send** `a6 bb`. See [network-and-cloud.md](network-and-cloud.md) for blocking the CDN.

## What remains unknown

1. Exact RF silicon and the module's register/init map.
2. On-air data rate, CRC, preamble/sync, and address width.
3. Whether a stock nRF24L01+ can demodulate EC24RF30P traffic at all.
4. Exact `F1` (pair) and `F9` (unpair) key byte positions and the full bind/unbind air sequence.
5. Which of the three channels each packet uses, and whether the module hops.
6. Speaker beat opcode.
7. Proven P1 pinout.
8. Live eFuse security bits (the bundled image says encryption is off; the live chip should still be checked before a dump).
