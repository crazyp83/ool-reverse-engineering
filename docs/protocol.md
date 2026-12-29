# Local protocol reference

The Orchestra of Lights hub is controlled over **plain TCP port 8087**. There is no TLS, no checksum, and no sequence number. The official app and this project use the same framing. The password is a user-set 6–10 character ASCII string sent in the clear; anyone who can sniff the LAN can reuse it. Keep it in `OOL_BIND_KEY` or the Home Assistant config entry, never in a public file.

Firmware and radio version used for the layouts below: **5.8.3 / radio 4**.

## Framing

Every frame is:

```
u16 little-endian length | body
```

`length` is the number of bytes in `body`. `body` starts with a 1-byte opcode, then a payload. The hub often sends one frame per TCP segment. It sometimes repeats a status frame a few milliseconds later.

| Opcode | Role |
|--------|------|
| `aa` | Set / command (almost always `aa 00 00` then a type byte) |
| `a0` | Authentication and password |
| `a6` | Query, power, version, RSSI, Bluetooth, reset, OTA |
| `a5` | Device list, scan, bind, unbind, rename |
| `a1` | Wi-Fi scan and join |
| `af` | Keepalive |
| `ab` | Hub-to-client progress (OTA / reset). Never sent by the client |
| `b0` / `b1` | UDP discovery (see below) |

The hub replies to the clock-sync `aa e1`, to `a0` auth, to `a6` queries, to `af`, and it pushes status after power changes. Theme, color, music, playlist, and timer `aa` commands usually get **no immediate reply**; read state back with `a6 01`.

## Transport rules

- **One client at a time.** A second client is refused or kicks the first.
- A client that sends nothing is dropped after about **2.1 seconds**. Send the handshake immediately after connect.
- After authentication, the official app sends `af 00 00 00` every several seconds of idle; the hub replies `af 01 00 00`. Suggest a keepalive every ~5 seconds on a long-lived session. Home Assistant does not keep a session open; it connects, works, and closes.
- Leave at least **one second** between sessions, and never leave a connected session idle. Clean back-to-back sessions did not hurt the hub even at a 0 s gap (100 of 100). What does lock the hub's TCP server up is **one connection that sits idle (sends nothing) while a second client keeps retrying**: the retries get no reply, then connects are refused (ping still works) and only a power cycle brings port 8087 back (reproduced 2026-12-06; [findings-log.md](findings-log.md) section 12). So: close a session promptly, or keep it busy (a state frame or an `af 00 00 00` keepalive at least every 0.7 s; the hub drops a quiet client after about 2 s); run one session at a time; and after a refused or unanswered connect wait at least 5 seconds (then longer) instead of retrying quickly.

## Discovery

UDP broadcast to `255.255.255.255:8087`:

```
03 00 | b0 00 01
```

The hub replies with opcode **`b1`**. The reply carries the hub MAC (bytes 5–10 of the body, 0-based in the app parser), an optional group name starting around byte 19, and an `old_version` flag around byte 34. A peer address of `192.168.1.1` is treated by the app as the hub's setup SoftAP, not the home LAN.

The official app often skips discovery and reconnects to a saved address. For Home Assistant, use any stable address the HA host can reach — a DHCP reservation in your router is one common option, as is a hostname that already tracks the hub.

## Handshake

Do this in order, immediately after TCP connect:

| Step | Body | Meaning | Reply |
|------|------|---------|-------|
| 1 | `aa 00 00 e1 HH MM SS tz_sign tz_abs 00 00` | Clock and timezone. `tz_sign` is 0 for positive offsets, 1 for negative; `tz_abs` is whole hours. Example: `01 05` = UTC−5 (US Eastern winter), `01 04` = UTC−4 (summer). See [Clock and time zone](#clock-and-time-zone). | `aa 01` |
| 2 | `a0 00 01` | Auth probe | Echo `a0 00 01` |
| 3 | `a0 01` + ASCII password | Authenticate. Password is 6–10 characters. | `a0 01 01` accepted, `a0 01 00` rejected (confirmed live with a wrong key). See [Authentication behavior](#authentication-behavior) |
| 4 | `a6 02` | Firmware version | `a6 02 maj min patch radio` — example `05 08 03 04` = 5.8.3, radio 4. Major ≤ 3 is treated as gen-1; radio ≥ 3 is "new_version" |
| 5 | `a6 01` | Full status | 41-byte body (43 bytes including the length prefix) |

The iOS app also sends a bare `a6 08` after this. Tested once on a real hub (firmware 5.8.3): **no reply, the connection stays open, and the status frame is unchanged**. The firmware's `a6` handler has no sub-command 8, so it does nothing. The purpose is unknown. The Android app does **not** send `a6 08`. This project never sends it.

## Status reply (`a6 01`)

Offsets below **include the 2-byte length prefix** (the same convention the official app uses). Total size is 43 bytes when all 12 playlist slots are present (`length` = `0x0029` = 41 body bytes).

| Offset | Field |
|--------|--------|
| 0–1 | Length (`29 00`) |
| 2–3 | `a6 01` |
| 4 | Unused (often `00`) |
| 5 | `play_mode` — 0 loop, 1 random |
| 6 | `play_status` — 0 idle, 1 playing, 2 paused, 3 resumed (playing again after a pause; the app shows it as playing) |
| 7 | `play_index` — current song, 0-based |
| 8 | Volume (0–100 observed) |
| 9–14 | Playlist slots 1–6 (`0xFF` = empty) |
| 15 | Theme id (0–43 official) |
| 16 | Effect id (0–4 official) |
| 17–19 | R, G, B as last sent (pre-scaled by brightness) |
| 20 | Timer enable (0/1) |
| 21–22 | Timer start hour, minute |
| 23–24 | Timer stop hour, minute |
| 25–33 | Unused by the app (often `00 10 00 0c …` in captures) |
| 34 | Brightness 0–100 |
| 35 | Power 0/1 |
| 36 | Bluetooth audio on/off |
| 37–42 | Playlist slots 7–12 (`0xFF` = empty), if the frame is long enough |

The hub echoes theme and effect ids verbatim even outside the official ranges (themes 0–60 and effects 0–7 were accepted into status). Values outside the official tables are undefined on the lights; do not use them.

## Set commands (`aa 00 00 …`)

### Theme and effect — type `02`

```
aa 00 00 02  theme  effect  00 00 00 00 00
```

Themes 0–43 and effects 0–4 are official. Preset light shows (themes 0, 1, 2, 4) are always sent with effect **4** (Lightshow), matching the app. Holiday themes 26–32 use effects 0–3. Other color and combo themes use 0–4.

| Id | Theme | | Id | Theme |
|----|-------|-|----|-------|
| 0 | Christmas LightShow | | 22 | Lavender |
| 1 | Rainbow Wave | | 23 | Pink |
| 2 | Frozen Fire | | 24 | Fuchsia |
| 3 | Multichange | | 25 | Purple |
| 4 | Colour Frenzy | | 26 | Valentine's Day |
| 5 | Pure White | | 27 | St. Patrick's Day |
| 6 | Warm White | | 28 | Mardi Gras |
| 7 | Polar White | | 29 | Easter |
| 8 | Soft White | | 30 | Independence Day |
| 9 | Antique White | | 31 | Halloween |
| 10 | Incandescent White | | 32 | Thanksgiving |
| 11 | Gold | | 33 | Red & White |
| 12 | Red | | 34 | Red & Green |
| 13 | Orange | | 35 | White & Blue |
| 14 | Golden Yellow | | 36 | Red, White & Chartreuse |
| 15 | Acid Yellow | | 37 | Pink & Purple |
| 16 | Chartreuse | | 38 | Pink & Green |
| 17 | Green | | 39 | Red & Turquoise |
| 18 | Mint | | 40 | Red, Turquoise & Chartreuse |
| 19 | Turquoise | | 41 | Red & Blue |
| 20 | Blue | | 42 | Multicolor |
| 21 | Royal Blue | | 43 | Red, Green, Blue & Yellow |

| Id | Effect |
|----|--------|
| 0 | Steady |
| 1 | Glimmer |
| 2 | Sparkle |
| 3 | Starry Night |
| 4 | Lightshow |

### Color and brightness — type `03`

```
aa 00 00 03  R' G' B'  00 00 00  BR
```

`R'G'B'` is the hue **pre-multiplied by BR/100**. There is no separate brightness opcode; changing brightness means resending this frame. The three zero bytes are unused white/xy placeholders. Status stores the pre-scaled RGB, so recovering the original hue at low brightness can be off by a count.

Example: hue (0, 214, 255) at brightness 100 is `00 d6 ff … 64`; at 40 it is `00 56 66 … 28`.

### Timer — type `e0`

```
aa 00 00 e0  enable  start_h  start_m  stop_h  stop_m  00 00
```

Times are 24-hour local time on the hub clock (the clock you last synced). This is a fixed daily schedule, not an event trigger. If Home Assistant automations also switch the lights, leave this timer disabled so the two do not fight.

### Music — type `01`

All of these are `aa 00 00 01` plus a sub-type. They get no immediate reply; read `a6 01`. Song indexes **on the wire are 0-based** (0–11). The official app and the Home Assistant services number the same songs **1–12**.

| Sub | Body after `aa 00 00 01` | Meaning |
|-----|--------------------------|---------|
| Mode | `00  m` (padded) | 0 = loop, 1 = random |
| Play | `01  song` (padded) | Play song `song` (0–11) |
| Pause | `02` (padded) | Pause |
| Resume | `03` (padded) | Resume after a pause (the official app sends this when the play button is pressed while paused). The hub then reports `play_status` 3. Confirmed by ear on a first-generation Lightshow Box, 2026-12-06: after pause, this frame continues the same track |
| Volume | `04  vol  vol` (padded) | Volume, byte duplicated |

There is **no stop** frame. The app's stop is pause. (Earlier versions of these notes called `03` *stop*; the app's source and the community project [orchestra-of-lights-ha](https://github.com/HomeLab-jay/orchestra-of-lights-ha) both treat it as resume.) Sending play for the same song again returns `play_status=1` and may restart the track. `a6 09 00` (power off) silences the speaker and resets `play_status` to 0.

The song index in `play` is the raw **song id** (0–11), not a playlist slot. The hub does not check it against the playlist: all twelve ids were accepted and echoed in `play_index` on a hub whose playlist held only six songs. Which song a given id plays is decided by the speaker.

Playing a song can turn the lights on. Pause and resume do not turn them off. Music commands do not change theme, effect, color, or brightness by themselves.

### Playlists — types `05` and `06`

```
aa 00 00 05  00  s1 s2 s3 s4 s5 s6          # six slots; 7–12 unchanged
aa 00 00 06  00  s1 … s12                   # all twelve slots
```

Empty slot = `ff`. `aa 06` is what writes slots 7–12 (needed on firmware ≥ 5.7.2). A 6-slot write leaves 7–12 as they were.

Built-in song names, from the app's song picker (not the leftover labels in an older strings table):

| Wire id | App number | Name |
|---------|------------|------|
| 0 | 1 | Jingle Bells (Instrumental) | Confirmed by ear, 2026-12-06 |
| 1 | 2 | Classic Christmas Medley | Confirmed; opens with Joy to the World |
| 2 | 3 | Bell Carol | Confirmed; this is Carol of the Bells |
| 3 | 4 | Dance of the Sugar Plum Fairy | Confirmed by ear |
| 4 | 5 | Deck the Halls | Confirmed by ear |
| 5 | 6 | Religious Medley | Confirmed; opens with Away in a Manger |
| 6 | 7 | Jingle Bells (Vocal) | Official Op. 2 name; silent on a first-generation Lightshow Box |
| 7 | 8 | Feliz Navidad | Official Op. 2 name; silent on a first-generation Lightshow Box |
| 8 | 9 | Jolly Old St. Nicholas | Official Op. 2 name; silent on a first-generation Lightshow Box |
| 9 | 10 | Magic Sleigh Ride | Official Op. 2 name; silent on a first-generation Lightshow Box |
| 10 | 11 | Santa's Gonna Swing Tonight | Official Op. 2 name; silent on a first-generation Lightshow Box |
| 11 | 12 | Have Yourself a Merry Little Christmas | Official Op. 2 name; id 11 was not captured in the recording, treated as silent like 6–10 |

On a first-generation Lightshow Box (product id 3), ids 0–5 play as in the table and ids 6–10 were completely silent even though the hub accepted and echoed each command (2026-12-06, confirmed by a recording). The official app therefore hides songs 7–12 unless the device list contains product id 32, 45, 46, 47, or 53. The Home Assistant integration does the same, with an optional override.

## Query and power (`a6`)

| Body | Meaning | Reply |
|------|---------|-------|
| `a6 01` | Status | Status frame above |
| `a6 02` | Firmware / radio version | `maj min patch radio` |
| `a6 09 01` / `a6 09 00` | Power on / off | Status is pushed (often twice) |
| `a6 0a` | Wi-Fi RSSI | One byte. `ff` means not on Wi-Fi (Ethernet) |
| `a6 0d 01` / `a6 0d 00` | Bluetooth audio on / off | Status `bt_on` (offset 36). A bare `a6 0d` with no payload does nothing useful |

## Device list (safe read)

```
03 00 | a5 00 01
```

This is the official app's "refresh the list I already know" request. It does not bind or unbind. See [pairing.md](pairing.md) for the reply layout (count bytes, big-endian group id, 8-byte records: 6-byte key + slot + pad). Slot `ff` = unbound. The 2-byte group id is unique to each hub; documentation and tests use the clearly fake value `12 34` only as an **example** of the format.

Reply header (body, without the 2-byte length): `a5 00 | count_a | count_b | gid_hi gid_lo | ff ff | records`. `count_a` is the number of devices in the list (10 on the test hub); `count_b` was 0. The **group id is the low 16 bits of the hub's Wi-Fi station MAC address** (the Ethernet MAC is the Wi-Fi MAC plus 3 on this ESP32) and is also the first two bytes of the hub's radio id. The two `ff` bytes are constant. Records are 8 bytes: 6-byte device key, hub-assigned slot number (`ff` = not bound), `00`. The first two bytes of a device key, little-endian, are the product id (see [Device types](hardware.md#device-types)).

An active RF scan is `02 00 a5 ff` and is **not** read-only.

## Authentication behavior

Confirmed from firmware and one live test:

- A wrong key gets `a0 01 00`. The socket stays open, the next frame is answered normally, and the correct key works immediately afterwards. There is **no lockout, counter, delay, or reset on failure**.
- The firmware does **not** gate commands on authentication. The `a0` handler only sends its reply; `a6 02` was answered on a socket whose auth had just failed. Treat the password as advisory on your LAN.

## Clock and time zone

The first frame of every session sets the hub's clock: `aa 00 00 e1 HH MM SS sign abs 00 00`. The sign byte is 1 for west of UTC. The hub turns this into a POSIX time-zone offset (the sign is inverted internally, which the firmware handles) and, when it has Internet, also syncs with NTP. It has **no daylight-saving logic**: it only knows the offset you last sent. The daily timer fires on an exact `hh:mm` match against that local time, once the clock is valid.

- The Android app sends one whole-hour offset (zone plus DST) computed when the app starts, so a DST change while the app stays open is not picked up.
- The Home Assistant integration (0.3.2 and later) sends **Home Assistant's configured time zone**, read again for each session, so the offset follows DST on the next poll: `01 05` in winter and `01 04` in summer for America/New_York. Half-hour zones are rounded to whole hours, as the app does. Versions up to 0.3.1 used the Python process time zone, which is wrong whenever it differs from Home Assistant's.

## Op. 2 songs (ids 6–11) and playlists

The hub does not know whether the speaker is an Op. 2 model. The decisions are in the app:

- **Unlock:** the app enables ids above 5 only if the device list contains product id 32, 45, 46, 47, or 53. The hub accepts a play for ids 6–11 regardless (tested). A first-generation Lightshow Box (product id 3) is **silent** on those ids: the hub reports `play_status` 1 and the matching `play_index`, but no audio plays.
- **Playlist frame:** the app sends the 12-slot `aa 06` when the `a6 02` radio byte is 3 or more and the version string is greater than `5.7.2` (a plain string comparison), otherwise the 6-slot `aa 05`. Firmware 5.8.3 accepted both. The status frame always has room for slots 7–12.

## Keepalive

```
04 00 | af 00 00 00     →     af 01 00 00
```

The app also mentions `af 02` as a remote/heartbeat signal; that path was not relied on for local control.

## Dangerous frames

Do not send these unless you intend the side effect. The Home Assistant integration keeps them behind the danger-zone switch (or blocks them entirely).

| Frame | Effect |
|-------|--------|
| `a6 0c` | **Reset All Lights / super-reset.** The Android app's reset command. Can unpair devices on the RF side. During early probing, this command unpaired 9 of 10 devices on a test hub. The official app is meant to scan and bind them again afterwards. |
| `a6 08` | Sent bare by the iOS app on every connect. Tested once on a real hub: no reply, connection stays open, no status change; the firmware has no handler for it. **Not** the Android reset command. Purpose unknown. Always blocked here (the Home Assistant proxy used in testing also blocks it). |
| `a6 bb` + length + HTTPS URL | **Start OTA.** Production URL is `https://cdndraw.echo-xm.com/ool_ota.bin`. Authenticity is HTTPS plus image-header checks, not an extra app signature. A bare `a6 bb` with no URL was inert. **Always blocked.** |
| `a6 0b` | Unused / dead OTA-path template in the app. Always blocked. |
| `a5 01` | Bind device keys into a group |
| `a5 02` | Unbind device keys |
| `a5 03` | Rename group / hub display name (always blocked in the integration) |
| `a5 ff` | Active RF scan |
| `a0 02 01` + ASCII | Change the hub password (6–10 characters). Forgetting it locks every client out. Also mirrored to the cloud password topic when the hub is online. |
| `a1 00` | Wi-Fi scan (always blocked in the integration) |
| `a1 01` | Join a Wi-Fi network (`ssidLen`, `passLen`, `auth`, then the two strings). Experimental in the protocol client; the Home Assistant integration does not expose Wi-Fi join until it is verified on hardware |

Bind and unbind layouts are in [pairing.md](pairing.md). Cloud MQTT can carry the same operations; see [network-and-cloud.md](network-and-cloud.md).

## What this protocol does not do

There is no per-bulb addressing and no pixel or frame streaming on TCP. The hub sends a short radio payload (theme, color, music, and so on); each device renders locally. Colour and theme frames have a practical floor of about 20 ms each (about 45–50 frames a second in a held session). Your own music on the speaker arrives over Bluetooth from a phone, not through the hub, so the hub cannot control it.
