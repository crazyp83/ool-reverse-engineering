# Official app

The official app is **Orchestra of Lights** by Gemmy (`com.gemmy.orchestraoflights` on Android; iOS app id 1432527373). This note is from **static analysis of Android 4.3.7** (versionCode 101), with a version check against 3.9.8, plus an iOS packet capture of the same local protocol.

**Gemmy's app, APK, and decompiled source are not in this repository.** Method names below are short identifiers from that analysis, used only to point at a behavior.

## Transport

- Discovery: UDP `b0` / `b1` on port 8087, as in [protocol.md](protocol.md).
- Control: TCP 8087, `u16le` length + body.
- BLE: during setup, a scan name containing `OOL`, a GATT service with write and notify characteristics. The same binary frames can be written over BLE (optionally XORed with a per-device random). Day-to-day show control is TCP.
- The app can also embed a small HTTP file server to serve a bundled `ota.bin` during a local update flow.

Once a local TCP session is authenticated, the app prefers local builders. Otherwise it can fall through to AWS IoT MQTT mirrors (see [network-and-cloud.md](network-and-cloud.md)).

## Handshake

The local session constructor:

1. Clock `aa … e1 HH MM SS tz_sign tz_abs 00 00` (timezone is not a constant; it comes from the phone).
2. Optional `aa 01` ack.
3. Auth probe `a0 00 01`.
4. If the hub has a password enabled, prompt and send `a0 01` + ASCII key.
5. Version `a6 02`, status `a6 01`.
6. Keepalives `af 00 00 00`.

The user-set hub password is 6–10 characters (enforced in the UI). It is not derived from the MAC or a hidden constant; it is whatever was stored on the hub.

The iOS app, in one capture, also sent a bare `a6 08` after the handshake. The Android app does not emit `a6 08`. Android "Reset All Lights" is `a6 0c`.

## Command surface

The builders match the layouts in [protocol.md](protocol.md):

- Preset light shows force effect 4.
- Color RGB is pre-scaled by brightness in the UI.
- Music mode 0 is Loop, 1 is Random.
- 6-slot and 12-slot playlist writers; the 12-slot form is used on newer hub firmware.
- Bind, unbind, list, scan, and rename on opcode `a5`.
- Wi-Fi join on `a1 01` (also over BLE). The app contains a leftover factory/test SSID/password pair used as a template; do not treat it as a live credential.
- OTA start `a6 bb` with `https://cdndraw.echo-xm.com/ool_ota.bin`.

Theme, effect, and song names used by this project come from the app's real pickers (theme list, effect list, and `tab_song_selection` song list). An older `strings.xml` table has leftover song names that the picker does not use; those leftovers are ignored.

## Status parser

The app's status parser is the corrected layout in [protocol.md](protocol.md) (theme at offset 15, effect at 16, including the length prefix). Early capture notes had those two labels swapped; the app is authoritative and matches later live tests.

## Product types

The first two bytes of each 6-byte device key are a little-endian product id. The app maps those ids to names (Lightshow Tree, Speaker, Projection Set, Operation 2 speakers and lights, and so on). The Home Assistant integration uses the same map; see `custom_components/ool/const.py`.

## What was not copied here

Long decompiled listings, the APK, and bundled firmware binaries are omitted on purpose (copyright, size, and safety). Reproduce behavior from the frame layouts and from the integration's protocol module.
