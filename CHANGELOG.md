# Changelog

All notable changes to the Home Assistant integration are listed here.

## 0.3.1 — 2026-12-06

- Pairing scan now matches the official app: after `a5 ff` the client waits through the hub's RF listen window (default 26 seconds; the hub listens for about 20), then requests the device list with `a5 00 01`. The real hub does not push a list on its own after a scan.
- `start_pairing_scan` and `scan_and_bind_all` both use that wait-then-list flow.
- Fake-hub tests cover the listen window, an early unsolicited list, bind-all, already-paired, and older-firmware one-by-one bind.

## 0.3.0 — 2026-12-06

- Paired-device sensor and a refresh button (read-only `a5 00 01` list, polled every 10 minutes).
- Bluetooth audio switch (`a6 0d`).
- Danger zone: unlock switch (auto-relock after 120 seconds) plus guarded services and buttons for pairing scan, bind, unbind, Reset All Lights, set hub password, Wi-Fi join, and **scan and bind all**.
- Firmware update (`a6 bb`) and several unused/unsafe frames remain **always blocked**.
- `scan_and_bind_all` follows the official app flow (scan, then bind unbound devices in list order). Tested against a fake hub only, not a live hub.
- Fixes:
  - `import time` was shadowed by the `time` platform module and crashed the danger switch.
  - Preset light shows (themes 0, 1, 2, 4) are always sent with effect 4, matching the app.
  - Color read-back accounts for RGB being stored pre-scaled by brightness.
  - Minimum 1 second between hub sessions, and 5 seconds after a failed session, so a reconnect burst cannot lock the hub's TCP port.

## 0.2.1 — 2026-12-06

- Playlist editing (12 slots; songs 1–12 as shown in the app).
- Hub daily timer entities and `ool.set_timer`.
- Example automations for sunset, music show, 11 PM off, and sunrise safety-off (shipped disabled).
- HomeKit Bridge support documented, including the Docker-on-macOS mDNS workaround.
- Official song names from the app's song-picker list, including the six Operation 2 tracks.

## 0.2.0 — 2026-12-06

- Music play, pause, stop, volume, and loop/random mode.
- Timer and playlist protocol support in the client library.

## 0.1.0 — 2026-12-05

- Initial integration: power, 44 themes, five effect styles, color, brightness.
- Local TCP session with clock sync and password authentication.
- Config flow (hub IP + password).
