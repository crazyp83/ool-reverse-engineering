# Orchestra of Lights — local control

Open tools for the Gemmy Orchestra of Lights hub: a documented local TCP protocol and a Home Assistant custom integration.

This project is **not affiliated with, endorsed by, or supported by Gemmy Industries**. Orchestra of Lights is a trademark of its owner. Gemmy's firmware, mobile apps, and trademarks are not included here and remain theirs. The work was done for **interoperability** — so the hub, speakers, and light shows can be controlled from open home-automation tools.

## Disclaimer

Use this at your own risk. Talking to the hub with unofficial software can change pairing, Wi-Fi, or the hub password, and some commands can unpair every light and speaker. **Firmware updates are intentionally blocked** in the client and in the Home Assistant integration. The "danger zone" commands (pairing, unpairing, reset, password, and Wi-Fi) stay locked until you unlock them on purpose. Keep a backup of your official-app setup before you experiment.

## What works

Against hub firmware **5.8.3** (radio version 4) the local protocol and integration can:

- Turn the show on and off
- Select all 44 official themes and the five effect styles
- Set color and brightness
- Play, pause, and stop the built-in songs, set volume, and choose loop or random
- Edit the 12-slot playlist
- Read and write the hub's daily on/off timer
- Read the paired-device list and Bluetooth audio flag
- Discover the hub on the LAN (UDP) and talk to it with no cloud connection

Internet access is not required for day-to-day control. Optionally blocking the hub's internet access — with whatever firewall, parental-control, or DNS tool you already use — is a reasonable hardening step; local control keeps working.

## Hardware in brief

The 2024 "V2" hub (FCC ID [GPO883047B](https://fccid.io/GPO883047B)) is an **ESP32-WROOM-32D** with an RTL8201F Ethernet PHY and a 2.4 GHz short-range radio module (EC24RF30P-class, nRF24-compatible family) that talks to lights, projectors, and speakers. Local control is **plain TCP on port 8087** (no TLS). The radio work is documented but **parked** until someone captures the on-air link; see [docs/hardware.md](docs/hardware.md) and [docs/radio-plan.md](docs/radio-plan.md).

## Home Assistant integration

This works on Home Assistant OS, Supervised, Container, and Core. The usual path:

1. Read [docs/ool-user-guide.md](docs/ool-user-guide.md) for first-time hub setup in the official app, the hub password, and how to find the hub's address.
2. Install the integration with [HACS](docs/home-assistant.md#install) (custom repository, until it is a default) or by copying `custom_components/ool` into your Home Assistant `custom_components` directory — that is `/config/custom_components/ool` on OS and Supervised, or the equivalent config folder on Container and Core. Restart, then add **Gemmy Orchestra of Lights**.
3. Enter a host the Home Assistant machine can reach (IP or hostname) and the hub password you set in the official app.

The Home Assistant host must be able to open **TCP port 8087** to the hub. That is typically the same LAN or VLAN; if they are on different segments, allow that port between them. A DHCP reservation in your router (any brand) keeps the address stable, but it is not required if you use a hostname that already stays current.

You will get a light, a speaker (play/pause/stop/volume), theme and effect controls, playlist slots, the hub timer, a paired-device count, and optional HomeKit exposure. Full entity and service reference, example automations, HomeKit notes, and troubleshooting: [docs/home-assistant.md](docs/home-assistant.md).

The declared HACS minimum is Home Assistant **2026.3.0**, which is the version that loads brand images from `custom_components/ool/brand/`.

## Safety notes

- The hub accepts **one TCP client at a time** and drops a quiet client after about two seconds. Home Assistant opens a short session, then disconnects. If the official app will not connect, wait a moment and try again.
- Playing a song can **turn the lights on**. Stopping music does not turn them off.
- There is **no resume** command; play after pause may restart the track.
- Leave a **gap of at least one second** between hub sessions. A burst of rapid reconnects has locked a hub's control port until it was power-cycled.
- Do not send `a6 0c` (Reset All Lights) or bind/unbind frames unless you mean to. A bare reset has unpaired almost every device on a hub under test.
- Firmware update (`a6 bb`) is never sent.

## Documentation

| Doc | Contents |
|-----|----------|
| [docs/protocol.md](docs/protocol.md) | Framing, handshake, discovery, every opcode, status fields, playlists, timer, dangerous frames |
| [docs/hardware.md](docs/hardware.md) | FCC IDs, chips, SPI pins, UART header, radio payload format |
| [docs/firmware.md](docs/firmware.md) | Static analysis of the bundled hub firmware |
| [docs/app.md](docs/app.md) | Official app protocol surface (no vendor source is included) |
| [docs/pairing.md](docs/pairing.md) | Device list, scan, bind, unbind, reset |
| [docs/network-and-cloud.md](docs/network-and-cloud.md) | Cloud endpoints, OTA, MQTT, isolating the hub |
| [docs/ool-user-guide.md](docs/ool-user-guide.md) | Official-app setup, password, finding the hub, themes, songs, and official links |
| [docs/home-assistant.md](docs/home-assistant.md) | Install (all HA install types), entities, services, automations, HomeKit, troubleshooting |
| [docs/radio-plan.md](docs/radio-plan.md) | Parked RF work, gear list, sniffer sketch |
| [docs/findings-log.md](docs/findings-log.md) | Dated log of discoveries and incidents |
| [docs/roadmap.md](docs/roadmap.md) | Open items and the path toward HACS / HA Core |

A stand-alone client lives in `tools/ool_client.py`. Offline tests (no Home Assistant, no real hub) are in `tests/`.

## License

- **Code** (the Home Assistant integration, tests, and tools) is under the [MIT License](LICENSE), Copyright (c) 2026 Paul Doyle.
- **Documentation** in `docs/` is under [CC BY 4.0](docs/LICENSE).
- Gemmy's firmware, app, and trademarks are **not** included and remain theirs.
- This project was created for interoperability with open home-automation software.

## Status

Research and a working integration as of December 2026, tested against firmware 5.8.3. The 2.4 GHz radio capture is not done. This repository is set up so it can later be submitted to the HACS default catalog; see the roadmap for what is still required.
