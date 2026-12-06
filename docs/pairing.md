# Pairing and the device list

All of this uses opcode **`a5`** on the local TCP port, except Reset All Lights, which is **`a6 0c`**. Bind, unbind, scan, and reset can change which devices respond. The read-only list fetch is the exception.

Device key suffixes are unique to a hub. Do not publish them. Examples below use obviously fake keys such as `0200aabbccdd`. Group ids are a big-endian u16 unique to each hub; **`12 34` is a clearly fake example of the format**, not a value to copy.

## Requests

| Body | Meaning | Safe? |
|------|---------|-------|
| `a5 00 01` (full frame `03 00 a5 00 01`) | Fetch the current device list | Yes, read-only |
| `a5 ff` (frame `02 00 a5 ff`) | Active RF scan for nearby products | Side-effecting |
| `a5 01` + bind payload | Bind listed keys into a group | Dangerous |
| `a5 02` + unbind payload | Unbind listed keys | Dangerous |
| `a5 03` + group + name[12] | Rename the group / hub display name | Usually unwanted |

### Bind (`a5 01`)

```
len_lo len_hi | a5 01 | count | group_hi group_lo | count | 0x20 | device_key[6] × N
```

- Body length = `7 + 6*N`.
- Group is **big-endian**.
- `0x20` is a constant always written by the app (purpose unknown).
- Each device key is 6 bytes. This is **not** a standard Ethernet MAC. Bytes 0–1 are the product id (little-endian).

### Unbind (`a5 02`)

```
len_lo len_hi | a5 02 | count | group_hi group_lo | device_key[6] × N
```

Body length = `5 + 6*N`. There is no trailing `count` / `0x20` pair.

### Rename (`a5 03`)

```
10 00 | a5 03 | group_hi group_lo | name[12]
```

Name is ASCII padded with `0xFF` to 12 bytes. The Home Assistant integration does not expose this.

## Device-list reply (`a5 00`)

```
len | a5 00 | count_a count_b | group_hi group_lo | pad | (8-byte record) × N
```

- `N = count_a + count_b` (the app adds the two count bytes; one is often 0).
- The app requires at least `(N * 8) + 10` bytes including the length prefix.
- Group = big-endian u16 at the position the app reads as offset 6 in the TCP buffer (including the length prefix).

Each 8-byte record:

| Offset in record | Field |
|------------------|--------|
| 0–1 | Product id (little-endian u16), also the start of the key |
| 0–5 | Device key (hex form is what the app stores as the device id) |
| 6 | Bind slot; `0xFF` means unbound |
| 7 | Pad (not read by the app) |

A bound device is a key whose slot is not `0xFF`.

## Official app flow

1. **List what is known** — "Searching Devices" sends `a5 00 01`, waits a couple of seconds, and fills the UI from the `a5 00` reply.
2. **Active scan** — "Scanning" sends `a5 ff`. The same list reply then includes newly heard unbound devices. If Bluetooth audio is on, the app turns it off first and does not necessarily turn it back on.
3. **Bind selected or bind all** — build a list of hex keys, then send `a5 01`. On firmware ≤ 5.6.3 and a large `N`, the app binds **one key at a time** and refreshes the list in between. Newer firmware may send the whole list in one frame. Timeouts scale with `N`.
4. **Reset All Lights** — confirm dialog, then `a6 0c` (or the cloud `hub_superreset=1` topic). The app shows a "Resetting" progress bar, re-lists devices, and is meant to **auto-bind** unbound devices it finds afterwards. A success toast says the lights are reset; a failure asks for lights within about 10 feet of the hub.

`scan_and_bind_all` in the Home Assistant integration follows that scan-then-bind-all path, including the Bluetooth-off first step. It has been tested against a simulated hub, not by running a reset on a live show.

## Reset incident

During early command sweeping, a bare `a6 0c` was sent among many other `a6` sub-opcodes. Status at the time only showed a music `play_status` change. The device list was not read immediately. Later it was clear that **9 of 10 paired devices had been unpaired**. They had to be paired again from the official app. Treat `a6 0c` as a command that can drop the RF pairing table even when the TCP status frame looks almost unchanged.

The iOS app's bare `a6 08` on connect is a different frame and was not the Android reset command. It is still blocked in this project because its purpose is not fully known.

## Cloud mirrors

The same bind, unbind, list, and super-reset operations can be published on AWS IoT topics under `$aws/things/<hub_mac>/` when the hub is online. Isolating the hub from the internet (see [network-and-cloud.md](network-and-cloud.md)) removes that remote path.
