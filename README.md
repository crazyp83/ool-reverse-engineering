# Orchestra of Lights (unofficial)

Unofficial Home Assistant integration and reverse-engineering notes for the Gemmy Orchestra of Lights system (domain `ool`). This repository documents the hub's local TCP protocol and ships a custom component for local control.

> **Not affiliated with Gemmy.** This is an independent, community project. It is not made, endorsed, sponsored, or supported by Gemmy Industries. "Orchestra of Lights" and "Gemmy" are trademarks of their owner and are used here only to say which product this works with. Gemmy's firmware, mobile apps, and trademarks are not included and remain theirs. The icons and logo in this repository are original artwork, not Gemmy's.

The work was done for **interoperability**, so the hub, speakers, and light shows can be controlled from open home-automation tools. Code is under the [MIT License](LICENSE). Documentation and the original brand images are under [CC BY 4.0](docs/LICENSE).

## Disclaimer

Use this at your own risk. Talking to the hub with unofficial software can change pairing or the hub password, and some commands can unpair every light and speaker. **Firmware updates are intentionally blocked** in the client and in the Home Assistant integration. The "danger zone" commands (pairing, unpairing, reset and password) stay locked until you unlock them on purpose, and those services are admin-only. Wi-Fi join is not exposed in Home Assistant until it is verified on hardware. Keep a backup of your official-app setup before you experiment.

## What works

Against hub firmware **5.8.3** (radio version 4) the local protocol and integration can:

- Turn the show on and off (since 0.7.2, off is repeated in one session so a projector is more likely to hear it)
- Select all 44 official themes and the five effect styles
- Set color and brightness
- Play, pause, and resume the built-in songs, set volume, and choose loop or random. Songs 7–12 appear only when an Operation 2 speaker is paired, or the Show all 12 songs option is on
- Edit the 12-slot playlist (the same song gate applies)
- Read and write the hub's daily on/off timer
- Read the paired-device list and Bluetooth audio flag
- Discover the hub on the LAN (UDP) and talk to it with no cloud connection
- Flash a colour or theme for doorbells, arrivals or alerts and put the previous look back (`ool.flash`, rate limited)
- Run timed light shows from YAML/JSON (`ool.run_show`), including a built-in demo and a New Year's countdown
- Switch individual sets with optional smart plugs, and power-cycle a stuck hub with an optional watchdog (off by default)
- Apply holiday themes (Christmas through Thanksgiving, plus Game Day in your team colours) to the display and to optional Hue/WLED lights, with a Holiday theme sensor and an optional auto-holiday mode
- Pulse Hue/WLED lights in tempo with OOL songs (off by default), run countdowns to any time (`ool.run_countdown`), and block music during quiet hours
- Take a whole-display colour from xLights or FPP over DDP or E1.31 (off by default; one colour, at most 4 changes a second)
- Run **Random Frenzy** and **Christmas Frenzy**, which hop between built-in looks in one held session
- Document which Orchestra of Lights entities to include or leave off when you edit your own HomeKit Bridge (seven everyday tiles, or the two Christmas switches)
- Or use just two Apple Home switches (0.8.0): **Christmas Lights** (on/off) and **Christmas Music** (on = every playable song on a looping shuffle with the Christmas LightShow; off = pause)

Internet access is not required for day-to-day control. Optionally blocking the hub's internet access — with whatever firewall, parental-control, or DNS tool you already use — is a reasonable hardening step; local control keeps working.

## Known limitations

- The hub accepts **one TCP client at a time** and drops a quiet client after about two seconds. Home Assistant opens a short session, then disconnects. If the official app will not connect, wait a moment and try again. Close the official app before you add or reload the integration.
- On the wire, colour and theme frames have a practical floor of about **20 ms** each (roughly 45–50 frames a second in a held session). The integration caps shows at 4 frames a second, well below that.
- The hub **cannot address one set**: every command goes to every paired light. Use smart plugs per set for separate on/off. Colour and theme stay the same on every powered set.
- Playing a song can **turn the lights on**. Pausing music does not turn them off.
- The hub has **no stop** frame; the app's stop is pause. Resume is `aa 00 00 01 03`.
- Leave a **gap of at least one second** between hub sessions. A burst of rapid reconnects has locked a hub's control port until it was power-cycled.
- Do not send `a6 0c` (Reset All Lights) or bind/unbind frames unless you mean to. A bare reset has unpaired almost every device on a hub under test.
- Firmware update (`a6 bb`) is never sent.

## Hardware in brief

The 2024 "V2" hub (FCC ID [GPO883047B](https://fccid.io/GPO883047B)) is an **ESP32-WROOM-32D** with an RTL8201F Ethernet PHY and a 2.4 GHz short-range radio module (EC24RF30P-class, nRF24-compatible family) that talks to lights, projectors, and speakers. Local control is **plain TCP on port 8087** (no TLS). The radio work is documented but **parked** until someone captures the on-air link; see [docs/hardware.md](docs/hardware.md) and [docs/radio-plan.md](docs/radio-plan.md).

## Home Assistant integration

Version **0.8.1**. This works on Home Assistant OS, Supervised, Container, and Core. The usual path:

1. Read [docs/ool-user-guide.md](docs/ool-user-guide.md) for first-time hub setup in the official app, the hub password, and how to find the hub's address.
2. Install the integration with [HACS](docs/home-assistant.md#install) (custom repository, until it is a default) or by copying `custom_components/ool` into your Home Assistant `custom_components` directory — that is `/config/custom_components/ool` on OS and Supervised, or the equivalent config folder on Container and Core. Restart, then add **Orchestra of Lights (unofficial)**.
3. Enter a host the Home Assistant machine can reach (IP or hostname) and the hub password you set in the official app.

The Home Assistant host must be able to open **TCP port 8087** to the hub. That is typically the same LAN or VLAN; if they are on different segments, allow that port between them. A DHCP reservation in your router (any brand) keeps the address stable, but it is not required if you use a hostname that already stays current.

You will get a light, a speaker (play/pause/resume/volume), theme and effect controls, playlist slots, the hub timer, a paired-device count, a Show select, flash, show, theme, countdown and Frenzy services, a Holiday theme sensor, optional Hue/WLED music sync, an optional xLights/FPP bridge, optional per-set plug switches and hub watchdog, and HomeKit notes for editing your own bridge (seven everyday tiles, or the two Christmas switches). Full entity and service reference, example automations, HomeKit include/exclude lists, and troubleshooting: [docs/home-assistant.md](docs/home-assistant.md).

The declared HACS minimum is Home Assistant **2026.3.0**, which is the version that loads brand images from `custom_components/ool/brand/`.

## Documentation

| Doc | Contents |
|-----|----------|
| [docs/protocol.md](docs/protocol.md) | Framing, handshake, discovery, every opcode, status fields, playlists, timer, dangerous frames |
| [docs/hardware.md](docs/hardware.md) | FCC IDs, chips, SPI pins, UART header, radio payload format |
| [docs/hub-versions.md](docs/hub-versions.md) | Every hub generation compared: FCC IDs, chips, firmware lines, update channels, app gating, known issues |
| [docs/firmware.md](docs/firmware.md) | Static analysis of the bundled hub firmware |
| [docs/app.md](docs/app.md) | Official app protocol surface (no vendor source is included) |
| [docs/pairing.md](docs/pairing.md) | Device list, scan, bind, unbind, reset |
| [docs/network-and-cloud.md](docs/network-and-cloud.md) | Cloud endpoints, OTA, MQTT, isolating the hub |
| [docs/ool-user-guide.md](docs/ool-user-guide.md) | Official-app setup, password, finding the hub, themes, songs, and official links |
| [docs/home-assistant.md](docs/home-assistant.md) | Install (all HA install types), entities, services, Frenzy, themes, music sync, countdowns, quiet hours, xLights/FPP bridge, automations, HomeKit tiles and Siri scenes, troubleshooting |
| [docs/custom-functions.md](docs/custom-functions.md) | Can sets be addressed one by one (no), workarounds, and the designs behind flashes, shows, plugs, the watchdog, themes, music sync, the xLights bridge and Frenzy |
| [docs/radio-plan.md](docs/radio-plan.md) | Parked RF work, gear list, sniffer sketch |
| [docs/findings-log.md](docs/findings-log.md) | Dated log of discoveries and incidents |
| [docs/hacs-submission.md](docs/hacs-submission.md) | How to submit this integration to the default HACS store (do not open the PR until the checklist is green) |
| [docs/roadmap.md](docs/roadmap.md) | Open items and the path toward HACS / HA Core |

A stand-alone client lives in `tools/ool_client.py`. Offline tests (no Home Assistant, no real hub) are in `tests/`.

## License

- **Code** (the Home Assistant integration, tests, and tools) is under the [MIT License](LICENSE), Copyright (c) 2026 Paul Doyle.
- **Documentation** in `docs/`, and the original brand images in `custom_components/ool/brand/`, are under [CC BY 4.0](docs/LICENSE).
- Gemmy's firmware, app, and trademarks are **not** included and remain theirs.
- This project was created for interoperability with open home-automation software.

## Related projects

- **[HomeLab-jay/orchestra-of-lights-ha](https://github.com/HomeLab-jay/orchestra-of-lights-ha)** is an independent Home Assistant integration and command-line tool for the same hub (local TCP 8087, UDP discovery, and the app's cloud path). It was published first and its opcode list was a useful cross-check for this project's own app and firmware analysis. It does not cover pairing, bind, reset, or per-outlet work; this repository adds a danger-zone guard, the pairing and reset documentation, and the firmware and app analysis.
- **Opcode result:** that project calls `aa 00 00 01 03` **resume**; an earlier version of these notes called it *stop*. The official app and a live check on a real hub (the hub reports `play_status` 3 after pause, then `01 03`) agree with the other project, and this repository was corrected in 0.3.2. The app has no stop frame; its stop is pause.

## Status

Research and a working integration (**0.8.1**) as of December 2026, tested against firmware 5.8.3. The 2.4 GHz radio capture is not done. Listing in the official Home Assistant integrations catalog is tabled for now. For the default HACS store, see [docs/hacs-submission.md](docs/hacs-submission.md).

## About this project

I built this as a personal hobby project so I could run Orchestra of Lights from Home Assistant. It is not affiliated with or endorsed by Gemmy. Grok Bot, an AI assistant, helped me create and test the integration.

If you find this useful, you can [sponsor the project on GitHub](https://github.com/sponsors/crazyp83).
