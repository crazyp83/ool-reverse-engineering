# OOL RF sniffer (draft)

UNTESTED. Built from static analysis of hub firmware 5.8.3. See [docs/radio-plan.md](../../docs/radio-plan.md) and [docs/firmware.md](../../docs/firmware.md).

## What it does

- Cycles an nRF24L01+ across RF_CH 20 / 43 / 65 (2420 / 2443 / 2465 MHz)
- 10-byte payloads, auto-ack off, CRC disabled (try CRC_8/16 if silent)
- Decodes opcodes documented from the firmware TX task

Set `HUB_ADDR` to your hub's 2-byte group id (from the TCP device-list reply). The sketch ships with the clearly fake example bytes `12 34` only as a format illustration.

## What still needs a capture

- Exact data rate, CRC, and on-air address width / sync word
- Whether the EC24RF30P uses stock nRF framing or a module-private SPI protocol
- Full pair (`F1`) and unpair (`F9`) key layouts and beat packets from the speaker

## TX helpers

Compile-time disabled (`#if 0`). Do not enable until sniffed packets match the tables in the firmware notes.
