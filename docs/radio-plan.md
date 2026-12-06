# Radio plan (parked)

The 2.4 GHz show link is understood from FCC reports and firmware, but it has **not been captured on the air**. This work is parked until someone has the gear and time. Local TCP control does not depend on it.

## Why capture at all

TCP already sets power, theme, color, music, and pairing. A radio capture would:

- Confirm data rate, CRC, sync word, and address width
- Show whether a stock nRF24L01+ can hear the EC24RF30P at all
- Pin down the `F1` pair and `F9` unpair key layouts and the full bind/unbind sequence
- Identify speaker beat packets
- Show how the three FCC channels are actually used

Until then, anything that transmits on this band from a sniffer sketch must stay disabled.

## Gear list (cheapest first)

| Gear | Use | Rough price (USD) |
|------|-----|-------------------|
| USB-UART, 3.3 V logic (CP2102/CH340) | Hub console and an optional flash backup, after the P1 pinout is confirmed | $3–6 |
| 24 MHz logic-analyzer clone + sigrok/PulseView | Clip CS/CLK/MOSI/MISO(/RST) on the hub module and record the 10-byte frames and any init | $8–12 |
| nRF24L01+ PA/LNA + a spare ESP32 or Arduino-class board | First listen on RF_CH 20 / 43 / 65, 10-byte payloads, addresses `FF FF` and the hub short id | $8–15 |
| SI24R1 / "EC24" module | Closer drop-in to the hub radio if the nRF24 cannot demodulate the air signal | $3–8 |
| RTL-SDR | Cannot do 2.4 GHz — skip | — |
| HackRF, LimeSDR mini, or similar | Wideband IQ only if the logic analyzer and nRF/SI24 attempts fail | $100–300+ |

Recommended order: UART backup, logic analyzer on SPI, then a listen-only sniffer. An SDR is a last resort.

## Sniffer sketch

`firmware/ool_rf_sniffer/ool_rf_sniffer.ino` is an **untested draft**. It cycles channels 20 / 43 / 65, listens for 10-byte payloads, auto-ack off, CRC disabled (try CRC-8/16 if the air is silent), and prints known opcodes.

Set `HUB_ADDR` to **your** 2-byte group id from the TCP device list. The sketch ships with the clearly fake example bytes `12 34` only to show the format. Transmit helpers are wrapped in `#if 0` — do not enable them until sniffed packets match [hardware.md](hardware.md).

## Spare radio module

A useful experiment, once a listen works, is to power a spare EC24RF30P-class (or SI24R1) module from a bench 3.3 V supply and treat it as a known-good receiver, or to compare its SPI register map with the hub module. Do not write to the hub module until a logic-analyzer trace of normal traffic is in hand. The hub's ESP never programs nRF registers in software; the module may already be locked to the show's framing.

## Still needed from a capture

1. On-air data rate, CRC, preamble/sync, address width
2. Whether nRF24L01+ can demodulate this traffic
3. Exact `F1` (pair) / `F9` (unpair) key positions and bind/unbind sequences
4. Channel use / hopping
5. Speaker beat opcode
6. Proven P1 pinout (related, but serial rather than RF)
