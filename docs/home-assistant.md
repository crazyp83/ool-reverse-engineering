# Home Assistant integration

Domain: `ool`. Version: **0.3.4**. Type: hub, local polling. HACS-declared minimum Home Assistant: **2026.3.0** (the release that loads brand images from `custom_components/ool/brand/`).

## Install

This integration is a regular custom component. It works on **Home Assistant OS**, **Supervised**, **Container**, and **Core**. For official-app setup, the hub password, and finding the hub's address, see [ool-user-guide.md](ool-user-guide.md).

### Network requirement

The Home Assistant host must be able to open **TCP port 8087** to the hub.

- Typically that means the same LAN or VLAN.
- If Home Assistant and the hub are on different VLANs or subnets, allow TCP 8087 from the HA host to the hub. You do not need to open 8087 to the internet.
- A DHCP reservation in your router (any brand) keeps the address stable. A hostname that already tracks the hub is also fine.
- The hub can be on Ethernet, Wi-Fi, or both; the integration does not care, as long as 8087 is reachable.

The integration polls about every 30 seconds, opening a short TCP session each time and then disconnecting.

### Install the files

Pick one:

- **HACS** (any install type that can run HACS): add this GitHub repository as a custom integration, install **Gemmy Orchestra of Lights**, then restart.
- **Manual copy**: place the `custom_components/ool` folder from this repository into your Home Assistant configuration directory:
  - **OS or Supervised:** `/config/custom_components/ool`
  - **Container:** the `custom_components/ool` directory inside the config folder you mount into the container
  - **Core:** `<your config dir>/custom_components/ool` (the directory you pass to Home Assistant)

Restart Home Assistant, then go to Settings → Devices & services → Add integration → **Gemmy Orchestra of Lights**. Enter a host the HA machine can reach (IP or hostname) and the hub password you set in the official app.

Close the official Orchestra of Lights app completely before you add or reload the integration. On firmware **5.7.2 and later** (including the reference 5.8.3 hub) the hub accepts only one TCP client at a time. The 2023 manuals advertised up to three concurrent clients; treat that as untested on 5.5–5.6 hubs.

### Config flow

Fields: host, password. The password is stored in the config entry (Home Assistant's usual secret store for integrations) and is redacted from diagnostics. A failed login (wrong password or unreachable hub) is reported in the flow and can be retried.

## Entities

All entities belong to one device, **Orchestra of Lights Hub**.

| Entity | Kind | Notes |
|--------|------|-------|
| Light (device name) | `light` | On/off, brightness, RGB, theme as color-mode / effects as supported by the light entity |
| Effect style | `select` | Steady, Glimmer, Sparkle, Starry Night, Lightshow. Preset shows (themes 0, 1, 2, 4) are always sent with Lightshow; other styles are refused for those themes |
| Speaker | `media_player` | Play, pause, resume, volume. Play may turn the lights on. Play while paused sends the app's resume frame. The hub has no stop frame, so `media_stop` pauses. Attributes list paired Operation 2 and original-6 speakers/projectors (`op2_audio_devices`, `original6_audio_devices`). When a song 7–12 is playing, `silent_devices` lists original-6 items that cannot play it. Source names stay short for HomeKit; a note attribute explains that songs 7–12 are Operation 2 only |
| Music mode | `select` | Loop or Random |
| Playlist slot 1–12 | `select` | Song name or Empty. Songs 7–12 appear only when an Operation 2 speaker is paired, or the **Show all 12 songs** option is on. A leftover Operation 2 id on a first-generation setup shows as Unavailable (Op.2 song). On hubs that do not qualify for the 12-slot playlist frame (radio version below 3, or firmware that does not sort after 5.7.2), slots 7–12 are unavailable |
| Music status | `sensor` | idle / playing / paused / resumed (`resumed` = playing again after a pause) |
| Firmware | `sensor` (diagnostic) | Version string (for example 5.8.3). Attributes include generation (V2, 2023, or Tower), radio version, playlist slot count, expected TCP client limit, and whether the hub is untested |
| Wi-Fi signal | `sensor` (diagnostic) | RSSI; `unknown` or unavailable on Ethernet (`ff`) |
| Paired devices | `sensor` (diagnostic) | Bound-slot count. Attributes: group, device list (product, type, slot, bound, key). Polled every 10 minutes, first refresh shortly after setup |
| Timer | `switch` | Arms the hub's daily schedule |
| Timer on time / off time | `time` | 24-hour local times |
| Bluetooth audio | `switch` | Explicit `a6 0d` |
| Danger zone unlocked | `switch` (config) | Off after restart; relocks after 120 seconds and after reset / password / Wi-Fi |
| Refresh paired devices | `button` (diagnostic) | Read the list now |
| Start pairing mode | `button` (config, disabled until unlocked) | Active RF scan |
| Scan and bind all | `button` (config, disabled until unlocked) | Scan, then bind every unbound device found |
| Reset all lights | `button` (config, disabled until unlocked) | `a6 0c` |
| Show | `select` | **None** plus every loaded show. Picking a show runs it; picking None stops it and restores the earlier state. Attributes: current step, start time, last result, show files that failed to load |
| Watchdog power cycles | `sensor` (diagnostic) | How many times the watchdog power-cycled the hub. Attributes: enabled, threshold, consecutive failed polls, last power cycle, last skip reason, queue and flash counters |
| Set &lt;name&gt; | `switch` | One per line of the **Sets** option. Mirrors and drives that set's smart plug. Not created when no plugs are configured |

Danger-zone buttons and services are not exposed to Apple Home.

## Services (`ool.*`)

Safe (no danger-zone unlock):

| Service | Fields | Notes |
|---------|--------|-------|
| `set_timer` | `enable`, `on_time`, `off_time` (each optional) | Unspecified fields keep their current values. Leave disabled if automations drive the lights |
| `set_playlist` | `songs` (required) | App numbers 1–12, or 0 for empty; padded to 6 or 12 slots depending on the hub (see Compatibility). Default order example: `[2, 1, 3, 4, 6, 5]`. Songs 7–12 are rejected unless an Operation 2 speaker is paired or **Show all 12 songs** is on, and also if the hub only supports 6 playlist slots |
| `play_song` | `song` (required) | App number 1–12 or the song name. May turn the lights on. Songs 7–12 are rejected unless an Operation 2 speaker is paired or **Show all 12 songs** is on |
| `refresh_devices` | none | Read-only list; returns the parsed devices when the service supports a response |
| `flash` | `color` or `theme` (+ `effect`), `brightness`, `count` (1–10), `on_seconds` / `off_seconds` (0.25–10), `off_mode` (`dark` / `power` / `none`), `restore`, `key`, `coalesce_seconds` | Flashes, then restores the earlier look and power. Returns `flashed`, `coalesced`, `rate_limited`, `skipped_show_running` or `expired`. See below |
| `run_show` | `show` (name) or `definition` (a show), optional `restore` | Starts a show and returns its summary. Refused if the show uses a song this setup cannot play |
| `stop_show` | `restore` (default true) | Stops the running show |
| `list_shows` | none | Response only: every show with length, songs and whether it can play here, the running show, and file errors |

Danger zone (the unlock switch must be on **and** `confirm: true`, or nothing is sent):

| Service | Fields | Notes |
|---------|--------|-------|
| `start_pairing_scan` | `confirm` | Turns Bluetooth audio off first if it is on, like the app |
| `bind_device` | `device` (hex key or list), optional `group`, `confirm` | Key must already be in the list and unbound |
| `unbind_device` | `device`, optional `group`, `confirm` | Device stops responding until paired again |
| `reset_all_lights` | `confirm` | Can unpair devices. Relocks the danger zone afterwards |
| `set_hub_password` | `new_password`, `confirm` | 6–10 characters. Forgetting it locks every client out. Avoid storing this in automations |
| `wifi_join` | `ssid`, `password`, optional `auth` (default 3 = WPA2-PSK, inferred), `confirm` | The hub may drop off while it switches network |
| `scan_and_bind_all` | optional `timeout` (5–120 s, default 30), `confirm` | App's scan + bind-all path. Bluetooth is not turned back on. Already-paired devices are left alone. Tested on a fake hub only |

Always blocked, even with the danger zone unlocked: firmware update (`a6 bb` and the older `a6 0b`), `a6 08`, group rename (`a5 03`), Wi-Fi scan (`a1 00`).

## Flashes, shows and smart plugs (0.4.0)

### One queue for everything

Every hub write (light, speaker, selects, timer, flashes, shows, danger-zone actions) goes through one queue. Sessions stay at least 1 second apart (5 seconds after a failure), and nothing bursts. A normal command sent while a show runs stops the show first and then wins; a danger-zone action stops the show and restores the earlier state before it runs. State polling pauses while a show or flash holds the hub, and the show publishes state itself.

Before a temporary action the integration saves what was showing: power, theme and effect or colour and brightness, music (playing song, paused or idle) and volume. Afterwards it puts back only what changed, in this order: volume, music, look, then power off last. Notes:

- The hub's status does not say whether a colour or a theme is showing, so the integration remembers which kind it last sent. After a restart it assumes a theme until it sends something.
- A colour or theme frame turns the lights on by itself, so restoring an "off" state briefly shows the old look before power goes off.
- The hub has no stop frame or seek. A song that was playing is restarted from the beginning; a song started by a show is paused, which the speaker reports as *paused*, not *idle*.

### `ool.flash`

```yaml
service: ool.flash
data:
  color: red            # or theme: Halloween (+ effect: Sparkle)
  count: 3
  on_seconds: 0.5
  off_seconds: 0.4
  off_mode: dark        # dark (default) | power (also stops music) | none
  restore: true
  key: doorbell         # repeats with the same key inside coalesce_seconds are merged
```

Rules: at most 6 flashes a minute (extra requests return `rate_limited`); a repeat with the same key within `coalesce_seconds` (default 5) joins the flash already queued; a flash that waited more than 10 seconds is dropped (`expired`); flashes are skipped while a show runs. Music keeps playing during a `dark` flash.

### Shows

A show holds one connection for its whole length, sends at most 4 frames a second, keeps the session alive while it waits, and re-sends the current look every 2 minutes. When it ends, or is stopped, it restores the earlier state (unless `restore: false`). Every show has a `max_duration` (default 30 minutes, at most 2 hours).

Two shows ship with the integration:

- **Demo**: about 30 seconds of themes, colours and effects with 8 seconds of song 1 at volume 5.
- **New Year's countdown**: start it at 11:55 PM on December 31 (see the example automation). Themes build to midnight, one colour a second from 11:59:50, then Colour Frenzy with song 1 at midnight and a restore about four minutes later. Started at another time it fails immediately.

Your own shows go in `<config>/ool_shows/` as `.yaml` or `.json` files; a show with the same name as a built-in replaces it. After adding or editing a file, call `ool.list_shows` (or `ool.run_show`); both reload the show files, and the Show select picks up the new list.

```yaml
# <config>/ool_shows/porch_party.yaml
name: Porch party
description: Two minutes of colour, then a song
restore: true          # put back the earlier state at the end (default)
repeat: 1              # 1-100
max_duration: 300      # seconds
steps:
  - power: true
  - theme: Rainbow Wave
  - wait: 10
  - color: purple
    brightness: 80
  - at: 20             # seconds from the start of the show (or of this repeat)
    color: "#00ff88"
  - delay: 1.5         # extra wait before this step
    theme: Red & Green
    effect: Sparkle
  - volume: 8
  - play_song: 2       # 1-12 as in the app, or the song name
  - wait: 60
  - pause: true
  - power: false
```

`at_time: "HH:MM:SS"` waits for a wall-clock time in Home Assistant's time zone (the next one, from five minutes before the show started); it must fall inside `max_duration`. The New Year's countdown uses it.

Each step has exactly one action: `power`, `theme` (+ `effect`), `color` (+ `brightness`), `brightness`, `play_song`, `pause: true`, `resume: true`, `volume`, `music_mode` (`loop` / `random`) or `wait`. Optional timing: `at`, `at_time` or `delay`, and an optional `label`. Colours are names (red, green, blue, white, warm_white, gold, yellow, orange, purple, pink, cyan, magenta, black), `#RRGGBB` or `[R, G, B]`. Themes and effects use the names in the Theme and Effect style selects, or their numbers.

Songs follow the same gate as the speaker: a show that uses a song this setup cannot play (for example songs 7–12 without an Operation 2 speaker) is refused before anything is sent.

Shows can also be passed directly:

```yaml
service: ool.run_show
data:
  definition:
    name: Quick test
    steps:
      - color: blue
      - wait: 2
      - color: green
      - wait: 2
```

### Smart plugs per set (optional)

The hub sends every command to every paired light; it cannot address one set. To switch sets separately, put each set (or its power supply) on a smart plug that Home Assistant controls, then list them in **Settings > Devices & services > Gemmy Orchestra of Lights > Configure > Light sets on smart plugs**, one per line:

```
Front yard: switch.front_yard_plug
Roof line: switch.roof_plug
```

Each line adds a **Set &lt;name&gt;** switch on the hub device. Use plugs rated for the load (LED string sets are small; check the plug's rating) and test one set first: what a set shows when its power returns has not been confirmed on every product. Nothing changes when no plugs are configured.

### Hub watchdog (optional, off by default)

A hub whose TCP port stops answering usually needs a power cycle. With a smart plug on the hub's power adapter:

1. Pick it as **Hub power switch** in the options.
2. Turn on **Hub watchdog**.
3. Optionally change **Failed polls before a power cycle** (default 3, about 90 seconds) and **Watchdog cooldown** (default 30 minutes).

When that many polls in a row fail at the connection stage (refused or timed out), the plug is turned off for 10 seconds and back on. A busy hub (for example the phone app is connected) does not count. Each cycle fires `ool_event` with `type: watchdog_power_cycle` (`phase: off`, then `phase: on`); a skipped cycle fires `type: watchdog_skipped` with the reason (`disabled`, `no_power_switch`, `cooldown`, `switch_failed`). The **Watchdog power cycles** sensor counts them. An example notification automation is in `examples/automations.yaml`.

### Examples and blueprints

`examples/automations.yaml` has doorbell, arrival, weather-alert, team-score, New Year's and watchdog-notification automations, all with `initial_state: false`. `blueprints/automation/ool/` has a generic "flash when something happens" blueprint and a team-score blueprint. Nothing is enabled for you.

## Compatibility by hub generation

The integration talks to the Ethernet / Wi-Fi ESP32 hubs over TCP 8087. Generation is inferred from the firmware version string and the radio-version byte in `a6 02`.

| Hub | Firmware | Playlist | TCP clients | Integration |
|---|---|---|---|---|
| 2024–2025 V2 (GPO883047B, model 883047) | 5.8.3 (reference unit, confirmed by label) | 12 slots (`aa 06`) | 1 | **Known** — live-tested |
| Same V2 line at exactly 5.7.2 | 5.7.2 | 6 slots (`aa 05`; the app's string compare is "after 5.7.2") | 1 | Likely; not live-tested here |
| 2023 hub (GPO883047) still on 5.5.x–5.6.3 | 5.5–5.6 | 6 slots | up to 3 (2023 manual; untested here) | Likely for lights, music, timer, and clock |
| Op. 2 hub (model 881995) | unpublished | unknown | unknown | Unknown; no public internals or firmware image |
| 2018 Tower (GPO114357) | 3.x | unknown | unknown | Untested. A 3.x version or a radio byte below 3 is logged as a warning |

Playing songs 7–12 still needs an Op. 2 speaker or projector even on a 12-slot V2 hub. Official notes allow the new songs on an Op. 2 hub or a 2024–2025 hub **and** an Op. 2 speaker (Universal Virtuoso or Merry Moves Spotlight Set). Previous-generation lights glow warm / complementary white during those tracks.

## Example automations

These are complete examples. They are **not** turned on for you: enabling them would run a real show every day. Prefer these over the hub's own timer, and leave the hub timer off so the two do not fight.

Entity ids below assume a default device name. Adjust if you renamed the hub.

```yaml
automation:
  - id: ool_lights_on_sunset
    alias: OOL lights on at sunset
    description: Turn the show on at sunset with Christmas LightShow.
    trigger:
      - platform: sun
        event: sunset
    action:
      - service: light.turn_on
        target:
          entity_id: light.orchestra_of_lights_hub
        data:
          effect: "Christmas LightShow"
          brightness_pct: 100

  - id: ool_music_show_after_sunset
    alias: OOL music show 15 minutes after sunset
    description: Set the playlist and volume, then start the first track.
    trigger:
      - platform: sun
        event: sunset
        offset: "00:15:00"
    action:
      - service: ool.set_playlist
        data:
          songs: [2, 1, 3, 4, 6, 5]
      - service: select.select_option
        target:
          entity_id: select.orchestra_of_lights_hub_music_mode
        data:
          option: Loop
      - service: media_player.volume_set
        target:
          entity_id: media_player.orchestra_of_lights_hub_speaker
        data:
          volume_level: 0.19
      - service: ool.play_song
        data:
          song: 2

  - id: ool_music_off_21
    alias: OOL music off at 9 PM
    trigger:
      - platform: time
        at: "21:00:00"
    action:
      - service: media_player.media_stop
        target:
          entity_id: media_player.orchestra_of_lights_hub_speaker

  - id: ool_all_off_23
    alias: OOL everything off at 11 PM
    trigger:
      - platform: time
        at: "23:00:00"
    action:
      - service: media_player.media_stop
        target:
          entity_id: media_player.orchestra_of_lights_hub_speaker
      - service: light.turn_off
        target:
          entity_id: light.orchestra_of_lights_hub

  - id: ool_sunrise_safety_off
    alias: OOL sunrise safety off
    description: Make sure the show is off at sunrise even if the 11 PM off was missed.
    trigger:
      - platform: sun
        event: sunrise
    action:
      - service: media_player.media_stop
        target:
          entity_id: media_player.orchestra_of_lights_hub_speaker
      - service: light.turn_off
        target:
          entity_id: light.orchestra_of_lights_hub
```

An arrival-based automation is not included; it needs a real presence sensor or phone tracker, which this integration does not provide.

## HomeKit Bridge

Use Home Assistant's built-in **HomeKit Bridge** integration and include only the Orchestra of Lights entities (the light, effect style, speaker play/pause, and any script or helper switches you create for "show on", "music show", "all off", or a favorite theme). Do **not** expose the danger-zone switch, pairing buttons, password, or Wi-Fi services.

Apple Home will show an uncertified-accessory warning; that is expected. Add the accessory anyway and pick a room.

HomeKit needs two things between Home Assistant and your Apple devices:

- TCP **port 21063** reachable on the Home Assistant instance
- A `_hap._tcp` **mDNS** advertisement that those Apple devices can see

On **Home Assistant OS** and on installs that use **host networking**, this usually just works. If Home Assistant is in a container that sits behind NAT (common on some macOS and Windows Docker setups) or on a **different VLAN** from the Apple devices, mDNS may not cross that boundary. In those cases use an mDNS reflector or repeater (for example Avahi, a router or access-point mDNS helper, or a similar tool) and publish port 21063 so it is reachable from the Apple network.

Pair from the Home app on a network that can see the bridge: **+** → **Add Accessory** → scan or enter the pairing code Home Assistant shows. That code is a secret; do not commit it.

### Optional advanced example: republishing mDNS from a NAT container

This is **not** required for Home Assistant OS or for a container with working mDNS on the LAN. If your container runtime puts Home Assistant on a private NAT network and Apple Home cannot find the bridge, you can republish the HAP advertisement on the host. `tools/homekit_mdns.py` is one example of that pattern (it uses the macOS `dns-sd` tool). Set `HOST_IP` to a host address the Apple devices can reach, and `HA_CONTAINER` to the container name. An mDNS reflector is often a cleaner long-term fix than a custom advertiser.

## Danger zone

The danger-zone switch starts off and relocks after two minutes, and after a reset, password change, or Wi-Fi join. Services still require `confirm: true`. Firmware update is never offered. These controls were tested against a simulated hub for byte-accurate frames; reset, bind, unbind, password, and Wi-Fi were not exercised on a live show as part of shipping this version. A live `a6 0c` sent during early research unpaired most devices; see [findings-log.md](findings-log.md).

## Limitations

- The official app and this integration share one TCP slot on 5.7.2+ hubs. Brief conflicts are normal; wait and retry.
- Playing music can turn the lights on. Pause, resume, and `media_stop` (which is a pause) do not turn them off. Turn the light off to silence the speaker completely.
- The hub has no stop frame. `media_player.media_stop` sends pause; `media_play` while paused sends resume.
- Songs 7–12 are hidden unless a 2024–2025 or Operation 2 hub is in use **and** a paired Operation 2 speaker or projector is present (product ids 32, 45, 46, 47, or 53 — the same check the official app uses). Turn on **Show all 12 songs** in the integration options to list them without an Operation 2 speaker; the option cannot enable them on a 2023 or Tower hub. Previous-generation Lightshow Boxes, Speakers, and Projection Sets are silent on those tracks (older lights glow warm white). If a leftover Operation 2 id is already in the playlist, the slot shows as **Unavailable (Op.2 song)**. When a song 7–12 starts and original-6 speakers are still paired, the integration fires `ool_event` with type `song_not_supported_on_some_speakers` once per play. On hubs that do not qualify for the 12-slot write, playlist slots 7–12 stay unavailable even when the option is on.
- The hub clock is set from **Home Assistant's configured time zone** on every connection, so the hub timer follows daylight saving time. Set your time zone in Home Assistant (Settings > System > General).
- Sessions are spaced at least **1 second** apart (5 seconds after a failure). A burst of rapid reconnects can lock port 8087 until the hub is power-cycled.
- Your own music on the speaker is Bluetooth from a phone, not controllable via the hub.
- Playlist editing and the timer are in the integration; the hub timer and HA automations will fight if both are enabled.
- While a show runs, the integration holds the hub's only TCP slot, so the official app cannot connect. Stop the show (Show select > None) first.
- Smart plugs give on/off per set only. Colour and theme are still the same on every set that is powered.

## Troubleshooting

| Symptom | What to try |
|---------|-------------|
| Integration cannot connect | Confirm the host, that the Home Assistant machine can open TCP 8087 to the hub, and that the official app is fully closed. Wrong password fails auth. |
| Official app will not connect | Close it fully, wait a couple of seconds for HA's session to drop, try again. |
| Port 8087 accepts no connections, ping still works | Power-cycle the hub (unplug about 10 seconds). Avoid reconnect storms. |
| Lights came on when a song started | Expected. Turn the light off separately if you only wanted audio. |
| Hub timer fires an hour off | Integration 0.3.1 and earlier used the Python process time zone. Update to 0.3.2 or later and check Home Assistant's time zone. |
| Preset theme ignores a Steady/Glimmer/Sparkle choice | Expected; those themes always use Lightshow. |
| HomeKit cannot find the bridge | Confirm port 21063 is reachable from the Apple device and that `_hap._tcp` mDNS is visible on that network. On HA OS / host networking this is usually automatic. Across VLANs or a NAT container, add an mDNS reflector (or see the optional advertiser example above). |
| Paired count dropped | Check the device-list attributes. If you ran Reset All Lights, use scan-and-bind-all or the official app, with lights close to the hub. |
| Color looks wrong at low brightness | The hub stores pre-scaled RGB; hue recovery is lossy. |
| `ool.flash` returns `rate_limited` or `coalesced` | Expected protection: at most 6 flashes a minute, and repeats with the same key inside the coalesce window are merged. |
| A show will not start | Check the service error or the Show select's `last_result` attribute: unknown show, a song this setup cannot play, a step beyond `max_duration` (for example the New Year's countdown started at the wrong time), or a file error in `load_errors`. |
| The watchdog never power-cycles | It is off by default and needs a hub power switch. Check the Watchdog sensor's `last_skip_reason`. |
