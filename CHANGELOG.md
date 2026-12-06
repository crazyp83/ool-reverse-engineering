# Changelog

All notable changes to the Home Assistant integration are listed here.

## 0.3.5 — 2026-12-06

- **Speaker and projector compatibility.** Each paired item is classified as Operation 2 audio (product ids 32, 45, 46, 47, 53), original-6 audio (first-generation Speaker, Lightshow Box, and Projection Sets: ids 2, 3, 4, 5), or a light. Songs 7–12 are offered only when a 2024–2025 or Operation 2 hub is in use **and** an Operation 2 speaker or projector is paired. A 2023 or Tower hub stays on songs 1–6 even if an Operation 2 speaker is listed, and even if **Show all 12 songs** is on.
- The speaker entity keeps HomeKit source names short. When songs 7–12 are listed, attributes `op2_speakers_only_songs` and `op2_speakers_only_note` explain that they play only on Operation 2 speakers. `op2_audio_devices` and `original6_audio_devices` list slot numbers and type names. When a song 7–12 is playing (or paused) and original-6 speakers or projectors are still paired, `silent_devices` lists them, and an `ool_event` of type `song_not_supported_on_some_speakers` is fired once per play.
- New offline tests cover no audio devices, a Lightshow Box only, a Projection Set only, an Operation 2 Virtuoso only, mixed Operation 2 plus original speakers or projectors, and an Operation 2 speaker on an old hub.

## 0.3.4 — 2026-12-06

- **Playlist frame matches the official app.** The 12-slot `aa 06` write is used only when the hub's radio version (the 4th data byte of `a6 02`) is 3 or higher **and** the firmware version string sorts after "5.7.2". Otherwise the 6-slot `aa 05` frame is used. Firmware 5.7.2 itself stays on 6 slots. Playlist slots 7–12 are marked unavailable on those hubs, and `set_playlist` will not write a 7th occupied slot.
- The Firmware sensor and diagnostics now report hub generation (V2, 2023, or Tower), radio version, playlist slot count, expected TCP client limit (1 on 5.7.2+, up to 3 on 5.5–5.6), and the historical firmware-update opcode (`a6 0b` or `a6 bb`). Both update opcodes remain hard-blocked.
- A Tower hub (3.x) or a radio version below 3 is logged as untested and flagged in diagnostics.
- The reference hub used in this project is confirmed FCC ID GPO883047B, model 883047, by its label.
- Offline tests cover fake hubs at 5.6.3, 5.7.2, 5.8.3, and radio byte < 3.

## 0.3.3 — 2026-12-06

- **Song gating matches the official app.** Songs 7–12 (ids 6–11) are offered only when the paired-device list includes an Operation 2-capable device (product ids 32, 45, 46, 47, or 53). Otherwise the speaker source list, playlist slot selects, `play_song`, and `set_playlist` are limited to songs 1–6, and higher numbers are rejected with a clear error. The check is redone whenever the device list refreshes.
- New integration option **Show all 12 songs** (default off) overrides the gate. A first-generation Lightshow Box is silent on those tracks even when the hub accepts the command.
- If a gen-1 hub's current playlist already holds an Operation 2 song id, the slot shows **Unavailable (Op.2 song)** instead of failing.
- Confirmed by ear on a first-generation Lightshow Box (product id 3), 2026-12-06: ids 0–5 play Jingle Bells (instrumental), Classic Christmas Medley (opens with Joy to the World), Bell Carol (Carol of the Bells), Dance of the Sugar Plum Fairy, Deck the Halls, and Religious Medley (opens with Away in a Manger). Ids 6–10 were silent (id 11 was not captured; treated as silent). Pause then `aa 00 00 01 03` resumes, confirmed by ear.
- New offline tests for the gate, the override, each unlock product id, and the Unavailable label.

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
