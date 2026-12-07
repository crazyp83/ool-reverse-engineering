<cursor_untrusted_data_1337 source="CallDynamicTool">

# Findings log

Dated notes from 5–6 December 2026 (America/New_York). Written in neutral wording. No site-specific names, addresses, or credentials.

## 2026-12-05 — Hardware and network

- Public FCC exhibits for the 2024 hub (GPO883047B), projector, and speaker were reviewed. The hub is an ESP-WROOM-32D with Ethernet and a proprietary 2.4 GHz show radio on 2420 / 2443 / 2465 MHz. See [hardware.md](hardware.md).
- A read-only network probe of a live hub found a single open TCP port: **8087**. No TLS control service. Idle connections closed after about 2.1 seconds. One unsolicited 43-byte status frame was seen on a couple of connections.

## 2026-12-05 — Local protocol capture

- An official-app session on the LAN was captured. Framing is `u16le` length plus body; opcodes `aa`, `a0`, `a6`, `af`. The handshake is clock sync, auth probe, ASCII password, version, then status.
- The password travels in the clear. It is the user-set hub password, not a hidden factory constant.
- Power, theme/effect, and color/brightness were mapped to app actions. Color RGB is pre-scaled by brightness. Discovery was not on the wire in that capture (the app used a saved IP). UDP `b0`/`b1` discovery is documented from the Android app.
- No Gemmy cloud traffic was visible from the phone during that short session. Hub OTA/MQTT use is documented from the app and firmware instead.

## 2026-12-05 — App and firmware static analysis

- Android app 4.3.7 was analyzed (the APK and decompiled tree are not in this repo). Command tables, status offsets, pairing, OTA URL, and AWS IoT topics were recorded. Android "Reset All Lights" is `a6 0c`, not `a6 08`.
- The bundled 5.8.3-lineage firmware image was disassembled. Bit-bang SPI pins, 10-byte radio payloads, and TCP-to-RF mappings were recovered. See [firmware.md](firmware.md) and [app.md](app.md).

## 2026-12-05 — Live command decode, and the reset incident

- With approval to decode commands, a live session swept many `a6` sub-opcodes and exercised theme, color, and timer frames. Version `a6 02` is firmware 5.8.3 / radio 4. `a6 0a` is Wi-Fi RSSI (`ff` on Ethernet). Clock trailing bytes are the timezone.
- The sweep included **`a6 0c`**. At the time, the status frame only showed music `play_status` changing from 1 to 0. The paired-device list was not read immediately. It was later found that **9 of 10 devices had been unpaired**. They had to be paired again from the official app. `a6 0c` is the super-reset / Reset All Lights command and can drop RF pairings even when most status fields look unchanged.
- A bare `a6 08` (also sent by the iOS app on connect) produced no reply and no status change. A bare `a6 bb` without a URL did not start an OTA and left the version unchanged. Those frames are now blocked in the client.
- Theme ids 0–43 and effect ids 0–4 were named from the app. Out-of-range ids were echoed in status but are treated as undefined.

## 2026-12-05 — Music, playlists, pairing list

- Music play, pause, stop, volume, loop/random, and 6- and 12-slot playlists were tested live and restored afterwards. Wire song indexes are 0–11. Playing a song can turn the lights on. The song index is the raw song id, not a playlist slot. (Corrected on 2026-12-06: `aa 00 00 01 03` is resume, not stop; there is no stop frame.) Unsolicited music progress frames were not observed in short listens.
- The read-only device list (`a5 00 01`) was decoded: count bytes, big-endian group id, 8-byte records with a 6-byte key and a slot (`ff` = unbound). Active scan and bind/unbind layouts were taken from the app and later matched byte-for-byte in offline tests.

## 2026-12-06 — Home Assistant integration

- A custom integration (0.1 → 0.3.0) was built: light, themes, effects, color, brightness, music, playlist, timer, paired-device sensor, Bluetooth switch, and a locked danger zone. Example automations and a HomeKit Bridge setup (including a Docker-on-macOS mDNS workaround) were documented.
- Known product bugs were fixed: a `time` module name clash, preset themes forcing effect 4, lossy RGB read-back, and a **minimum gap between TCP sessions**.
- **Burst lock-up:** a stress test of about 100 rapid reconnects left the hub answering ICMP but refusing TCP 8087. Closing the official app was not enough; a **power cycle** restored the port. Session spacing is now at least 1 second (5 seconds after a failure).
- `scan_and_bind_all` was added to follow the official app's scan-then-bind-all path. It is tested against a fake hub only.


## 2026-12-06 — Lightshow Box outlets

- A live test of the Lightshow Box found **6 AC outlets**: four side outlets labeled 125 V 60 Hz, max 1.25 A, plus two unlabeled corner outlets.
- All six are hub-switched: steady while the show is on, off when the show is off, and they flash with music. The corner outlets are not always-on pass-through.
- Two outlets blinked at clearly different rates during the same song, so they are **separate channels**. The box generates the pattern itself; no per-outlet hub command is known. See [hardware.md](hardware.md).
- The on, off, and music steps were also sent from the Home Assistant integration, which behaved as expected.

## 2026-12-06 — Phase 1 documentation pass

Source analysis plus a few gentle live reads (at least 2.5 s between sessions; no firmware, reset, bind, scan, password-change, or Wi-Fi frames). Details are in [protocol.md](protocol.md) and [hardware.md](hardware.md).

- **Resume, not stop.** The app's play button sends pause (`01 02`) and then, when paused, `01 03`; hub status becomes 3 and the app shows it as playing. The community project had it right. Live: play → 1, pause → 2, `01 03` → 3, power off → 0. Integration 0.3.2 fixed.
- **Song id.** `play_index` is the raw id (0–11). The hub accepted all twelve ids even with a six-song playlist. Names per id cannot be read from the hub and still need an ear check.
- **`a6 08`.** One bare frame: no reply, connection stays open, status unchanged. The firmware has no handler for sub-command 8.
- **Device list header.** `count_a`, `count_b`, then the group id, which is the low 16 bits of the hub's Wi-Fi MAC address.
- **Wrong password.** `a0 01 00`, socket stays open, no lockout, and the hub does not gate other commands on authentication. A correct key worked immediately afterwards.
- **Op. 2.** The hub is unaware; the app unlocks ids above 5 when the list holds product id 32, 45, 46, 47, or 53, and picks the 12-slot playlist frame from the version reply.
- **Clock and DST.** The hub has no DST logic and fires its timer on exact local hh:mm. The integration now sends Home Assistant's time zone offset on every connection (`01 05` winter, `01 04` summer in America/New_York).
- **Device types.** The app has names only; no capability data exists in the app or the firmware. Table added to [hardware.md](hardware.md#device-types).

## 2026-12-06 — Songs confirmed by ear; integration 0.3.3

A recording of a live play-through (volume 10, about 8 seconds each, then pause and resume) confirmed:

- Wire ids 0–5 on a first-generation Lightshow Box (product id 3): Jingle Bells (instrumental), Classic Christmas Medley (opens with Joy to the World), Bell Carol (Carol of the Bells), Dance of the Sugar Plum Fairy, Deck the Halls, Religious Medley (opens with Away in a Manger).
- Ids 6–10 were completely silent, even though the hub accepted and echoed each command. Id 11 was not in the recording; treated as silent, matching the official app's gate.
- Pause then `aa 00 00 01 03` resumes mid-track, confirmed by ear.

Integration 0.3.3 now hides songs 7–12 unless the paired-device list includes product id 32, 45, 46, 47, or 53, or the **Show all 12 songs** option is on. A leftover Operation 2 id in a gen-1 playlist shows as Unavailable (Op.2 song).

The documented example group id was changed from a live suffix to the clearly fake value `12 34`.

## 2026-12-06 — Integration 0.3.4; Op. 2 hub internals still unpublished

Playlist writes now follow the official app: 12-slot `aa 06` only when the radio byte is 3 or higher and the firmware version string sorts after "5.7.2"; otherwise 6-slot `aa 05`. Firmware 5.7.2 itself stays on 6 slots. The Firmware sensor reports generation, radio version, playlist slot count, and expected TCP client limit. Tower hubs and radio versions below 3 are flagged untested. Both firmware-update frames (`a6 0b` and `a6 bb`) remain hard-blocked.

The reference hub's label is **FCC ID GPO883047B, model 883047**, photographed 2026-12-06.

Official Op. 2 notes (App Store 3.1.8 / 3.1.9, orchestraoflights.com, PR Newswire 2026-10-23) say songs 7–12 need an Op. 2 hub or a 2024–2025 hub **and** an Op. 2 speaker (Universal Virtuoso or Merry Moves Spotlight Set). Previous-generation lights glow warm / complementary white during the new songs. The Op. 2 hub is marketed at up to 60 items, sold at Lowe's. App 3.1.8 listed 2025 hub enhancements (faster scan, faster binding and super-reset).

A search for teardown or internal photos of the Op. 2 hub (model 881995) found none: no FCC grant under that model, no ISED listing recovered, no board shots on YouTube, Reddit, Lowe's, GitHub, Hackaday, or Facebook. Official product photos show only the closed case. Public app builds stop at iOS 3.1.9 and Android 4.3.x; both the 4.3.x bundled `ota.bin` and the live CDN file remain firmware 5.8.3. No 3.2.x app and no newer hub image were found, so the 881995 firmware is still unknown.

## 2026-12-06 — Speaker and projector song compatibility (0.3.5)

Official App Store and Gemmy notes, plus the live Lightshow Box check, are now applied in the integration: songs 7–12 need an Operation 2 speaker or projector *and* a 2024–2025 or Operation 2 hub. First-generation Lightshow Boxes, Speakers, and Projection Sets play only the original six. The speaker entity reports which paired audio devices are which, and warns (once per play, plus a `silent_devices` attribute) when a song 7–12 is playing while original-6 speakers are still paired. Source names stay short for HomeKit.


## 2026-12-06 — Power-outage persistence (live)

A live test on the Ethernet 2024 V2 hub (firmware 5.8.3) with the lights already on. Distinctive, non-default values were set, then the hub was unplugged from power (not just the network cable) and plugged back in about two minutes later.

State written before the outage, confirmed on the raw `a6 01` frame and in Home Assistant:

- Lights on, theme Frozen Fire (id 2), effect Lightshow (id 4), brightness 70%
- Volume 25, music idle, loop mode (shuffle off)
- Timer disabled, window 07:13–19:47
- Playlist unchanged; play index 4; Bluetooth off; 10 paired devices

The hub was unplugged at about 10:02 PM America/New_York and reported plugged back in at about 10:04 PM. Instrumented times the same evening:

- **10:02:38 PM** — first confirmed ICMP failure and TCP 8087 timeout (the hub was already down).
- **10:03:21 PM** — Home Assistant marked the hub entities unavailable (11 of 12 watched entities; about one 30-second poll plus a connect timeout after the unplug). The **Watchdog power cycles** sensor stayed at 0 and did not go unavailable. That counter is for the optional hub-power-switch watchdog, not for a manual unplug.
- **10:03:27 PM** — first observed ICMP reply and TCP 8087 accept. That is about 30 seconds before the stated 10:04 PM plug-in, so “about 10:04” is likely rounded and power was back a little earlier. Confirmed downtime from the first failed check to the first reply was 49 seconds.
- **10:03:51 PM** — Home Assistant reported the light on again (Frozen Fire at 70%). That is 24 seconds after port 8087 accepted, on the next poll.
- **10:04:51 PM** — three consecutive 5-second checks of ping, TCP, and Home Assistant all looked stable.

After the hub was stable, a full status and paired-device list matched the pre-outage snapshot with **no differences**: power, theme, effect, brightness, scaled RGB, volume, play mode, play status, play index, Bluetooth, timer enable and times, playlist, unused status bytes, firmware 5.8.3, and the paired-device count and slots. Lights came back on with the same show. Music had already been idle before the outage (changing the theme had stopped it), so this test does not show whether a playing song would resume by itself.

The status frame has no clock field. Each client hello (`aa e1`) sets the hub clock, and an Ethernet hub may also use NTP once it is online, so this test cannot tell whether the clock itself survived. In practice the first Home Assistant session after reconnect writes the current time.

The lights-off case was not tested. The reconnect-burst lock-up threshold and Wi-Fi-only mode are still parked.

No integration code change is required for persistence. An optional later improvement, not done here: notice that the hub is reachable sooner than the next 30-second poll (Home Assistant lagged about 24 seconds behind TCP 8087 in this run).

## 2026-12-06 — Lock-up threshold ramp (live)

Goal: find how fast clean sessions can follow each other before the hub stops answering. The earlier lock-up came from about 100 rapid reconnects in a stress test; the exact rate was never measured.

Setup (America/New_York, evening of 2026-12-06): the test Home Assistant's integration entry was disabled for the run (10:14 PM to 10:18 PM), so nothing else was talking to the hub. The ramp ran on the same Mac as Home Assistant, straight to the hub (no proxy). One session = TCP connect, clock hello, auth probe, password, version, status read, clean close. Nothing that changes state was sent, and no reset, scan, bind, password, Wi-Fi, or firmware frames. Lights were on (Christmas LightShow, 100%), music idle, volume 19; the status read matched that baseline in every session.

Ramp: 10 sessions at each gap between a close and the next connect, from 5 s down to 0: 5, 3, 2, 1.5, 1, 0.75, 0.5, 0.25, 0.1, 0 s. One baseline session first. Failure rules were: connect refused or over 5 s, no hello reply, no status reply, or a garbled reply.

Result: **no failure at any gap, including no gap at all.** 100 of 100 sessions (plus the baseline) succeeded:

- Connect took 4–29 ms, the hello reply about 100–125 ms at worst, the status reply under 30 ms.
- A whole session took about 115–265 ms. At gap 0 the hub handled about 5 clean sessions per second for 10 in a row (each step: median about 150–205 ms).
- Latency did not rise as the gap shrank, and the hub answered the next session as normal afterwards.

Overlapping connections (one test, after the ramp): while the first client was connected and had said hello, a second connection was **accepted** by the hub (4 ms) but got no reply to its hello or its status request within 2 seconds. The first client was **not kicked**; it still answered a status request. A normal session worked right after. So the second client is ignored, not refused. This matches the one-client limit of this firmware.

Why the old lock-up was different, not tested: it came from the earlier stress test of ~100 reconnects, which may have differed from this ramp in a way that matters (dropped connections without a clean close, many connections at once, or commands sent in each session). The current evidence is only that **100 well-behaved, back-to-back sessions at full speed do not wedge the hub**; the lock-up threshold is therefore not a plain rate limit on clean sessions. Recovery time and whether a power cycle is needed were therefore not measured.

Integration spacing: the client keeps at least 1 s between sessions (5 s after a failed one). That is far more careful than anything tested here (gap 0 passed), so no change is recommended: it costs almost nothing for a 30-second poll, and the failure case is the one that matters. If a later test deliberately abandons connections or opens several at once, that is where a limit would show up.

After the run the integration entry was enabled again; all OOL entities were available within about 20 seconds, the HomeKit bridge still listed 2 paired clients and accepted connections, and the lights stayed on at 100% with volume 19 (no restore was needed).

## 2026-12-06 — Stress test, the idle-holder lock-up, and the hop test (live)

The integration entry was disabled while these ran, and the scripts talked to the hub directly from the iMac, one session at a time.

- **Command latency.** The hub sends no reply to a colour or theme set. A status read shows the change after a median of 18.1 ms (worst 31.9 ms over 20 sets). It echoes `af` keepalives.
- **Colour cycle and strobe, in one session.** Colour changes from 1 s down to 20 ms apart: 2140 frames, no errors, achieved spacing within 2 ms of target. White/black strobe at 2, 5, 10 and 20 Hz: 60, 150, 300 and 600 frames, all sent on time, hub healthy afterwards. The hub works through about 45-50 colour frames a second (20 frames sent in 1 ms took about 430 ms to land), so 20 ms is the practical floor; the slight flicker seen at the fastest steps is the hub and radio at their limit.
- **Clean and unclean reconnects are not the lock-up.** 100 of 100 clean sessions passed at a 0 s gap (earlier ramp), and 20 connects that were dropped with a reset after the hello also left the hub fine.
- **The lock-up, reproduced.** One connection that connects and sends nothing, plus a second client retrying a full session every 1.5-3.5 s: the retries connected but got no reply four times, the fifth was closed by the hub, and from 16.6 s every connect was refused. The idle holder was closed by the hub at about 22 s. Ping kept answering (3-5 ms) and TCP 8087 stayed refused for the 5 minutes watched. Only a **power cycle** brought it back, the same state as the old "~100 reconnects" lock-up (which was probably the same thing: a quiet or abandoned connection plus retries). The hub's TCP server dies while its network stack stays up.
- **Recovery.** After the power cycle (plugged back in at about 10:46 PM ET) the hub answered ping and TCP at the first probe at 10:47:28 PM and a full health session passed at 10:47:34 PM (connect 8 ms, status 17 ms). The hub came back with the same settings it had (solid blue at 40%, volume 19, shuffle, timer), as in the power-outage test.
- **Random theme and effect hop test** (11:00:00-11:01:40 PM ET, one persistent session, a keepalive at least every 0.45 s, a different valid theme and effect each hop, never the same combo twice in a row): 3 s hops 7/7, 2 s 10/10, 1 s 20/20, 0.5 s 40/40, 0.25 s 80/80. Hop spacing stayed within 2.2 ms of target at every speed (0.25 s: min 247.9, median 250.0, max 252.0 ms). The hub sent no reply to any theme frame (only keepalive echoes), never closed the session, and the final status showed Christmas LightShow at 100%. A normal session worked right after. There is still no effect-speed field: how fast a hop *looks* clean is up to the eye, because each theme frame restarts the animation.

What the integration does about it (0.7.0): sessions are closed promptly or kept busy (a frame or keepalive at least every 0.7 s); a session that gets no handshake reply is given up after about 2 s; after a refused or unanswered connect the next attempt waits 5 s, then 10 s, then 15 s; and when polls keep being refused while the host answers, Home Assistant raises a Repair telling you to close the phone app and power-cycle the hub. Random Frenzy uses the one-session, steady-traffic pattern the hop test proved.

## Still parked

Radio capture and a confirmed UART header pinout, as described in [radio-plan.md](radio-plan.md). Wi-Fi-only mode needs physical access to the hub. The lights-off power-outage case and an exact count of ignored connects that wedge the hub (it took five retries beside one idle holder) have not been tested.


</cursor_untrusted_data_1337>