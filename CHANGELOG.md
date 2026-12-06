# Changelog

All notable changes to the Home Assistant integration are listed here.

## 0.3.2 — 2026-12-06

- **Clock fix:** the hub clock sent at every connection (`aa 00 00 e1 HH MM SS sign hours`) now uses Home Assistant's configured time zone, read again for each session, instead of the process time zone. The offset therefore follows daylight saving time automatically (for example −5 in winter and −4 in summer for America/New_York), including when the HA container runs in UTC. Half-hour zones are rounded to whole hours, as the app does. The hub's daily timer fires on exact local hh:mm, so a wrong offset moved the timer.
- **Music fix:** `aa 00 00 01 03` is **resume**, not stop. The app sends it when the play button is pressed after a pause, and the hub then reports `play_status` 3. The app and the hub have no stop frame. The integration now sends it to resume a paused speaker, reports status 3 as playing (sensor option `resumed`, was `stopped`), and maps `media_player.media_stop` to pause. Live-checked on a real hub (status values only); this corrects an earlier mislabel and agrees with the community project listed in the README.
- New offline tests for the clock (winter, summer, both daylight-saving transitions, UTC, Berlin, half-hour zone, process zone different from the HA zone) and for the resume/pause frames.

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
