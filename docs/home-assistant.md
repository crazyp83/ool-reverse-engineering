# Home Assistant integration

Domain: `ool`. Version: **0.8.2**. Type: hub, local polling. HACS-declared minimum Home Assistant: **2026.3.0** (the release that loads brand images from `custom_components/ool/brand/`).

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

- **HACS** (any install type that can run HACS): add this GitHub repository as a custom integration, install **Orchestra of Lights (unofficial)**, then restart.
- **Manual copy**: place the `custom_components/ool` folder from this repository into your Home Assistant configuration directory:
  - **OS or Supervised:** `/config/custom_components/ool`
  - **Container:** the `custom_components/ool` directory inside the config folder you mount into the container
  - **Core:** `<your config dir>/custom_components/ool` (the directory you pass to Home Assistant)

Restart Home Assistant, then go to Settings → Devices & services → Add integration → **Orchestra of Lights (unofficial)**. Enter a host the HA machine can reach (IP or hostname) and the hub password you set in the official app.

Close the official Orchestra of Lights app completely before you add or reload the integration. On firmware **5.7.2 and later** (including the reference 5.8.3 hub) the hub accepts only one TCP client at a time. The 2023 manuals advertised up to three concurrent clients; treat that as untested on 5.5–5.6 hubs.

### Config flow

Fields: host, password. The password is stored in the config entry (Home Assistant's usual secret store for integrations) and is redacted from diagnostics. A failed login (wrong password or unreachable hub) is reported in the flow and can be retried.

If the hub later rejects the stored password, Home Assistant starts a reauthentication flow. Enter the current hub password; the integration checks it against the hub, stores it, and reloads the entry. You do not need to delete and add the integration again.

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
| Danger zone unlocked | `switch` (config) | Off after restart; relocks after 120 seconds and after reset / password |
| Refresh paired devices | `button` (diagnostic) | Read the list now |
| Start pairing mode | `button` (config, disabled until unlocked) | Active RF scan |
| Scan and bind all | `button` (config, disabled until unlocked) | Scan, then bind every unbound device found |
| Reset all lights | `button` (config, disabled until unlocked) | `a6 0c` |
| Show | `select` | **None** plus every loaded show. Picking a show runs it; picking None stops it and restores the earlier state. Attributes: current step, start time, last result, show files that failed to load |
| Watchdog power cycles | `sensor` (diagnostic) | How many times the watchdog power-cycled the hub. Attributes: enabled, threshold, consecutive failed polls, last power cycle, last skip reason, queue and flash counters |
| Set &lt;name&gt; | `switch` | One per line of the **Sets** option. Mirrors and drives that set's smart plug. Not created when no plugs are configured |
| Holiday theme | `sensor` | 0.5.0. Today's holiday theme or `none`. Attributes: `key`, `auto_holiday`, `quiet_hours_now`, `themes`, `bridge` (xLights bridge counters), `music_sync_lights` |
| Frenzy hop interval | `number` (config) | 0.7.0. Seconds between hops of Random Frenzy or Christmas Frenzy, 0.25 to 30, default 1 (Christmas Frenzy starts at 0.25). Changing it speeds up or slows down a frenzy that is already running. Not exposed to HomeKit |
| Sync other lights to music | `switch` | 0.5.0, off by default. Pulses the configured Hue/WLED lights in tempo while a song plays; does nothing with no lights configured |
| Christmas Lights | `switch` | 0.8.0. The hub light's on/off as a switch, for a simple Apple Home tile. On sends the same frames as the light's plain turn on; off sends the normal off frame (with the Off command repeats). If the hub restarts a song it remembered when the lights come back on, and music was not playing before, the switch pauses it again: right away if the status read after power-on shows it, otherwise within about 12 seconds (status is checked every 3 seconds). Music that was playing keeps playing. A song started on purpose during that window (the speaker, `ool.play_song`, Christmas Music, or any other play/resume the integration sends) is left alone |
| Christmas Music | `switch` | 0.8.0. One on/off music control. On loads the playlist with every song the paired speakers can play if it does not already hold that set (songs 1–6, plus 7–12 only when an Operation 2 speaker is paired and no previous-generation speaker is), sets Random, starts the Christmas LightShow if the lights are off or not running a show, and plays (or resumes paused music), all in one hub session. Off pauses, because the hub has no stop frame. On = playing or resumed |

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
| `apply_theme` | `theme` (key, name or `today`), `include_ool`, `include_other_lights`, `brightness` | 0.5.0. Holiday library on the display and on Hue/WLED lights; returns what it did |
| `run_countdown` | `target`, optional `name`, `theme`/`effect`/`color`, `final_theme`/`final_effect`/`final_color`, `song`, `hold_seconds` | 0.5.0. Builds and runs a countdown show; target at most 1 h 50 min away |

Danger zone (admin only; the unlock switch must be on **and** `confirm: true`, or nothing is sent). Playback and light services stay available to every user:

| Service | Fields | Notes |
|---------|--------|-------|
| `start_pairing_scan` | `confirm` | Turns Bluetooth audio off first if it is on, like the app |
| `bind_device` | `device` (hex key or list), optional `group`, `confirm` | Key must already be in the list and unbound |
| `unbind_device` | `device`, optional `group`, `confirm` | Device stops responding until paired again |
| `reset_all_lights` | `confirm` | Can unpair devices. Relocks the danger zone afterwards |
| `set_hub_password` | `new_password`, `confirm` | 6–10 characters. Forgetting it locks every client out. Avoid storing this in automations |
| `scan_and_bind_all` | optional `timeout` (5–120 s, default 30), `confirm` | App's scan + bind-all path. Bluetooth is not turned back on. Already-paired devices are left alone. Tested on a fake hub only |

Wi-Fi join is intentionally not exposed. The join frame has not been verified on a real hub (the default auth mode is inferred, and the length prefix is a fixed 19), and a bad join can take the hub off the network. Use the official app to join Wi-Fi.

Always blocked, even with the danger zone unlocked: firmware update (`a6 bb` and the older `a6 0b`), `a6 08`, group rename (`a5 03`), Wi-Fi scan (`a1 00`), and Wi-Fi join (`a1 01`) from Home Assistant.

## Flashes, shows and smart plugs (0.4.0)

### One queue for everything

Every hub write (light, speaker, selects, timer, flashes, shows, danger-zone actions) goes through one queue. Sessions stay at least 1 second apart (5 seconds after a failure), and nothing bursts. A normal command sent while a show runs stops the show first and then wins; a danger-zone action stops the show and restores the earlier state before it runs. State polling pauses while a show or flash holds the hub, and the show publishes state itself.

Before a temporary action the integration saves what was showing: power, theme and effect or colour and brightness, music (playing song, paused or idle) and volume. Afterwards it puts back only what changed, in this order: volume, music, look, then power off last. Notes:

- The hub's status does not say whether a colour or a theme is showing, so the integration remembers which kind it last sent. After a restart it assumes a theme until it sends something.
- A colour or theme frame turns the lights on by itself, so restoring an "off" state briefly shows the old look before power goes off. Since 0.7.2 that final off is repeated like any other off command, so a projector is given more than one chance to hear it.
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

The hub sends every command to every paired light; it cannot address one set. To switch sets separately, put each set (or its power supply) on a smart plug that Home Assistant controls, then list them in **Settings > Devices & services > Orchestra of Lights (unofficial) > Configure > Light sets on smart plugs**, one per line:

```
Front yard: switch.front_yard_plug
Roof line: switch.roof_plug
```

Each line adds a **Set &lt;name&gt;** switch on the hub device. Use plugs rated for the load (LED string sets are small; check the plug's rating) and test one set first: what a set shows when its power returns has not been confirmed on every product. Nothing changes when no plugs are configured.

### Random Frenzy (0.7.0)

A show that hops between random built-in theme and effect combinations until you stop it. It picks from 167 valid combinations (the four preset shows as Lightshow, Multichange, every solid colour and colour combination with all five effects, the holidays with their four effects; no plain whites) and never repeats the same combination, or even the same theme, twice in a row.

- **Start:** the **Random Frenzy** input on the **OOL Shows** tile in the Home app; `script.ool_random_frenzy` (Siri through Home Assistant: "Hey Siri, turn on Random Frenzy" once the script is shared, kept off the HomeKit bridge); or the service `ool.random_frenzy` (optional `interval`, optional `pool`: `random` or `christmas`).
- **Speed:** the **Frenzy hop interval** number (0.25 to 30 seconds, default 1; the entity is in the device's Configuration section, not on HomeKit). It is read before every hop, so changing it affects a running frenzy at once. The 2026-12-06 hop test sent 3, 2, 1, 0.5 and 0.25 second hops for 20 seconds each in one session and the hub accepted every frame on time; how fast it *looks* clean is a matter of taste, because each theme change restarts the theme's animation.
- **Brightness** is whatever the hub has stored (the last colour or brightness setting); theme frames do not carry it. Set the brightness first if you want it dimmer.
- **Stop:** Stop Show, turning OOL Shows off, picking another show, or any other command. The earlier look comes back (a command that takes over, like picking another show, skips the restore). A frenzy nobody stops ends itself after one hour.
- **How it talks to the hub:** one held session, a state frame per hop (never faster than 4 a second) and an `af` keepalive every 0.7 seconds between hops, so the connection is never quiet. While it runs the integration does not poll the hub, so the tiles show the show, not the individual hops.

### Christmas Frenzy (0.7.1)

The same hop show as Random Frenzy, limited to Christmas colours: Christmas LightShow (Lightshow only, because it is a preset), Warm White, Soft White, Antique White, Incandescent White, Gold, Red, Golden Yellow, Green, Red & White, Red & Green, and Red, White & Chartreuse, each with every effect the hub allows (56 combinations). Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange, cool whites, orange, pink/blue/turquoise combinations and the other holidays are left out.

- **Start:** the **Christmas Frenzy** input on the **OOL Shows** tile (last in the list, so the other inputs keep their numbers); `script.ool_christmas_frenzy` (kept off the HomeKit bridge); the service `ool.christmas_frenzy`; or `ool.random_frenzy` with `pool: christmas`.
- **Speed:** it shares the **Frenzy hop interval** number and defaults to 0.25 seconds when you start it without an interval. Changing the number while it runs still takes effect at the next hop.
- Stop, brightness and how it talks to the hub are the same as Random Frenzy.

### Repeated off (0.7.2)

The official app's off button sends the same global command Home Assistant always did (`a6 09 00`). The hub then sends one unacknowledged wireless off to every paired device at once, and never checks whether each one heard it. A projector (for example a Projection Set of 3) can miss that single shot and stay on while the strings go off and the hub itself reports off.

Since 0.7.2, turning the lights off sends that same normal off frame three times in one session, about a second apart, with a keepalive every 0.7 seconds in the gaps so the hub is never left quiet. Turning the lights on is still a single command. The same repeats apply to All Off (it calls `light.turn_off`), to putting a saved "off" look back after a show or flash, and to the xLights/FPP bridge off channel. Mid-flash blinks and a show step that says `power: false` stay a single frame, so their timing does not change. **OOL Shows** off is still Stop Show and leaves the lights on. The hub's own daily timer is firmware-side and is unchanged.

The repeat count is the **Off command repeats** option (default 3, range 1–5). Changing it does not reload the integration.

If the projector still stays on after a repeated off, the hub cannot turn it off reliably; a smart plug on the projector's power adapter is the fallback (see [custom-functions.md](custom-functions.md)).

### If the hub stops answering (0.7.0)

If 3 polls in a row (about 90 seconds) are refused, or connect and then go unanswered, while the hub's address itself answers, Home Assistant opens a **Repair** and a notification: close the Orchestra of Lights phone app, unplug the hub for 10 seconds and plug it back in. They clear on their own when the hub answers. A hub that is simply off or off the network (timeouts) does not trigger this. The usual cause is an idle connection plus a second client retrying (see [findings-log.md](findings-log.md) section 12). Events: `ool_event` `hub_not_serving` and `hub_serving_again`. With a smart plug on the hub, the optional watchdog below does the power cycle for you.

### Hub watchdog (optional, off by default)

A hub whose TCP port stops answering usually needs a power cycle. With a smart plug on the hub's power adapter:

1. Pick it as **Hub power switch** in the options.
2. Turn on **Hub watchdog**.
3. Optionally change **Failed polls before a power cycle** (default 3, about 90 seconds) and **Watchdog cooldown** (default 30 minutes).

When that many polls in a row fail at the connection stage (refused or timed out), the plug is turned off for 10 seconds and back on. A busy hub (for example the phone app is connected) does not count. Each cycle fires `ool_event` with `type: watchdog_power_cycle` (`phase: off`, then `phase: on`); a skipped cycle fires `type: watchdog_skipped` with the reason (`disabled`, `no_power_switch`, `cooldown`, `switch_failed`). The **Watchdog power cycles** sensor counts them. An example notification automation is in `examples/automations.yaml`.

### Examples and blueprints

`examples/automations.yaml` has doorbell, arrival, weather-alert, team-score, New Year's and watchdog-notification automations, all with `initial_state: false`. `blueprints/automation/ool/` has a generic "flash when something happens" blueprint and a team-score blueprint. Nothing is enabled for you.

## Themes, music sync, countdowns, quiet hours and the xLights bridge (0.5.0)

Everything in this section is optional. With no other lights configured and the bridge off, 0.5.0 behaves like 0.4.0 plus the new services. The options are now three pages: **Hub and plugs** (as before), **Other lights, holidays and quiet hours**, and **xLights / FPP bridge**.

### Other lights (Hue, WLED)

On the second options page pick any **Hue lights** and **WLED lights** (a Hue room or zone light counts as one). They are used by `ool.apply_theme` and by the music pulse. Leave both lists empty and nothing touches other lights.

### `ool.apply_theme` and the holiday library

| Key | Theme name | On the display | Other lights |
|---|---|---|---|
| `christmas` | Christmas | Christmas LightShow | red, green, white; WLED "Merry Christmas" |
| `new_year` | New Year | Gold, Sparkle | gold, white, silver; WLED "Fireworks" |
| `valentines` | Valentine's Day | Valentine's Day, Glimmer | red, pink, white; WLED "Colortwinkles" |
| `st_patricks` | St. Patrick's Day | St. Patrick's Day, Glimmer | two greens and gold; WLED "Twinkle" |
| `easter` | Easter | Easter, Glimmer | pastels; WLED "Colortwinkles" |
| `july_4th` | July 4th | Independence Day, Sparkle | red, white, blue; WLED "Fireworks" |
| `halloween` | Halloween | Halloween, Glimmer | orange, purple, green; WLED "Halloween" |
| `thanksgiving` | Thanksgiving | Thanksgiving, Glimmer | orange, gold, brown; WLED "Candle" |
| `game_day` | Game Day | your first team colour | your team colours; WLED "Running" |

```yaml
action: ool.apply_theme
data:
  theme: halloween        # a key, a name, or "today"
  include_ool: true
  include_other_lights: true
  brightness: 80          # percent, for the other lights
```

Colours are spread round-robin over the other lights. A WLED effect is set only if that light's effect list has it. **Game Day team colours** (options page 2) takes 1–4 colours, for example `navy, #ff6600`; empty means blue and orange. The service returns what it did.

### Holiday theme sensor and auto holiday

The **Holiday theme** sensor shows today's theme from a built-in calendar, or `none`:

| Dates | Theme |
|---|---|
| Dec 31 – Jan 1 | New Year |
| Feb 7 – 14 | Valentine's Day |
| Mar 10 – 17 | St. Patrick's Day |
| The week before Easter, through Easter Sunday | Easter |
| Jul 1 – 4 | July 4th |
| October | Halloween |
| The week before Thanksgiving, through Thanksgiving (US) | Thanksgiving |
| The day after Thanksgiving – Dec 30 | Christmas |

**Auto holiday theme** (off by default) makes show steps that say `holiday_theme: true`, and `apply_theme` with `theme: today`, use that theme, so one scheduled show follows the calendar. With it off, `holiday_theme` steps use Christmas LightShow.

### Sync other lights to music

The **Sync other lights to music** switch (off by default) pulses the Hue and WLED lights in tempo while an OOL song plays and puts them back when the music stops or the switch is turned off. The hub does not report the beat, so this is **tempo-matched, not beat-locked**: each song has an estimated BPM (in `extras.SONG_BPM_ESTIMATED`; the values are estimates) and the pulse runs on whole beats. Hue lights get at most one update a second each (and about 8 a second in total, the Hue bridge guideline); WLED at most two a second. With no lights configured the switch does nothing. The pulse starts when Home Assistant sees the song play, which can be up to one poll (30 s) late if the song was started from the phone app.

### Countdowns

`ool.run_countdown` builds a show from a target time:

```yaml
action: ool.run_countdown
data:
  target: "2026-12-31 23:59:59"   # local time, up to 1 h 50 min away
  name: New Year
  theme: Gold
  effect: Sparkle
  final_theme: Colour Frenzy
  song: 1                          # optional, 1-12; refused during quiet hours
  hold_seconds: 120
```

It holds the start look, counts the last 10 seconds down one colour per second, shows the final look at the target, optionally plays a song, then restores the earlier state. Targets in the past or more than 1 h 50 min away are refused; start it from an automation shortly before. Ready-made shows: **Christmas morning** (07:00 on Dec 25, in `shows/christmas_morning.yaml`) and a custom-date template in `examples/ool_shows/custom_countdown.yaml`; the blueprint `countdown_to_date.yaml` runs a countdown for any date.

### Quiet hours

Set **Quiet hours start** and **end** (both or neither; the window can cross midnight). During quiet hours any play or resume frame is refused, whether it comes from the speaker entity, a service, a show or a countdown; pause and volume still work and lights are unaffected. The Holiday theme sensor's `quiet_hours_now` attribute shows whether quiet hours apply.

### Smarter schedules (examples, all disabled)

`examples/automations.yaml` adds: run the show only when someone is home, stop it in rain or high wind, switch to a calmer theme after 10 PM, pause music at the start of quiet hours, Christmas morning, today's holiday theme at dusk, and Game Day. The blueprint `smart_show_schedule.yaml` combines presence, weather, maximum wind and a late-hour cut-off for any show. All use `initial_state: false`; turn on only what you want.

### xLights / FPP bridge

Optional and **off by default** (options page 3). Home Assistant listens for **DDP** (UDP 4048) or **E1.31 / sACN** (UDP 5568, one universe) and turns three channels into the whole display's colour.

| Setting | Default | Meaning |
|---|---|---|
| Protocol | DDP | DDP or E1.31 |
| Port | 4048 / 5568 | UDP port to listen on |
| Universe | 1 | E1.31 only |
| Start channel | 1 | First of three channels: R, G, B. Brightness is the brightest of the three |
| Power channel | 0 (off) | If set, a value below 128 turns the lights off |
| Theme channel | 0 (off) | If set, a value 1–44 selects that theme (value − 1); 0 means use RGB |
| Restore | on | Put the earlier look back when the sender stops |

How it behaves: the first packet opens one held session with the hub; only changes are sent, at most **4 a second**, and only the latest value counts (frames in between are dropped). When the sender is quiet for 5 seconds, or anything else in Home Assistant needs the hub, the session ends and (with Restore on) the earlier look comes back. DDP query/status packets and E1.31 preview or other universes are ignored. Counters are in the Holiday theme sensor's `bridge` attribute.

**Adding OOL to xLights:** in **Controllers** add an Ethernet controller, protocol **DDP** (or E1.31 with your universe), IP = your Home Assistant host, 3 channels. In the **Layout** add a single-node model (for example a **Single Line** with 1 node, or a custom 1×1 model), string type **RGB**, start channel = that controller's channel 1. Sequence it like any one-pixel prop. **FPP:** add an output of type DDP or E1.31 to the Home Assistant IP with 3 channels, mapped to the same model.

**Limits:** it is one colour for the whole display (the hub cannot address sets), changes are slow (4 a second at most, with the lights' own fade), there is no audio sync from xLights, and the phone app cannot connect while a session is open. Docker installs must publish the UDP port (for example `-p 4048:4048/udp`) or use host networking. `tools/ool_bridge_send.py` sends a short red/green/blue test.

### Siri and Apple Home scenes

`examples/homekit_scenes.yaml` has seven scripts with short names for Siri: **Start Light Show**, **Party Mode**, **Movie Night**, **Holiday Theme**, **Random Frenzy** (0.7.0), **Christmas Frenzy** (0.7.1) and **Stop Show**. Copy them into `scripts.yaml`, reload scripts, and expose them through your HomeKit Bridge (see below). In Apple Home they appear as switches; "Hey Siri, turn on Party Mode" runs the script. Start Light Show and Party Mode set volume 19 and start a song (refused during quiet hours; the lights still change), Movie Night stops music and dims to a steady warm white, Holiday Theme applies today's theme (Christmas LightShow when there is none), and Stop Show stops a show with restore and pauses music while leaving the lights on.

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

Use Home Assistant's built-in **HomeKit Bridge** integration. This integration does **not** create or rewrite a HomeKit Bridge. Edit the bridge yourself and include only the OOL entities you want.

**Include** (everyday set): the light, the speaker, the Shuffle switch, Bluetooth audio, the hub timer, Sync other lights to music, and the **OOL Shows** television picker (one tile for every distinct show). For a simpler two-tile setup, include only **Christmas Lights** and **Christmas Music**.

**Leave off:** playlist slots, Effect style, Show, Music mode, buttons, sensors, numbers and times. HomeKit has no dropdown, so each select becomes a "power strip" with one outlet per choice. Do **not** expose the danger-zone switch, pairing buttons, Reset all lights, or any password control. Scripts and scenes stay in Home Assistant (Siri through Home Assistant, automations); add them to the bridge only if you want those extra tiles.

Entity ids below assume the default device name. Change them if you renamed the hub.

Apple Home will show an uncertified-accessory warning; that is expected. Add the accessory anyway and pick a room.

HomeKit needs two things between Home Assistant and your Apple devices:

- TCP **port 21063** reachable on the Home Assistant instance
- A `_hap._tcp` **mDNS** advertisement that those Apple devices can see

On **Home Assistant OS** and on installs that use **host networking**, this usually just works. If Home Assistant is in a container that sits behind NAT (common on some macOS and Windows Docker setups) or on a **different VLAN** from the Apple devices, mDNS may not cross that boundary. In those cases use an mDNS reflector or repeater (for example Avahi, a router or access-point mDNS helper, or a similar tool) and publish port 21063 so it is reachable from the Apple network.

Pair from the Home app on a network that can see the bridge: **+** → **Add Accessory** → scan or enter the pairing code Home Assistant shows. That code is a secret; do not commit it.

### Two-tile setup: Christmas Lights and Christmas Music (0.8.0)

For a simpler Apple Home, expose only the two 0.8.0 switches instead of the everyday set. **Christmas Lights** turns the lights and projectors on and off. **Christmas Music** plays every song the speakers can play on a looping shuffle with the Christmas LightShow when turned on, and pauses when turned off, so shuffle is always the default and no separate Shuffle tile is needed. The speaker's Play-Pause and Play-Stop tiles are not needed either.

```yaml
homekit:
  - name: Orchestra of Lights
    port: 21063
    mode: bridge
    filter:
      include_entities:
        - switch.orchestra_of_lights_hub_christmas_lights
        - switch.orchestra_of_lights_hub_christmas_music
    entity_config:
      switch.orchestra_of_lights_hub_christmas_lights:
        name: Christmas Lights
      switch.orchestra_of_lights_hub_christmas_music:
        name: Christmas Music
```

Changing the filter does not need re-pairing. Turning the lights off also stops the music, because the hub does that itself. For a UI-configured bridge, include the same two switches in the bridge's entity filter.

### Keeping the bridge's list up to date (no re-pairing)

Adding entities to a bridge's filter never needs re-pairing: HomeKit reloads the bridge, keeps its accessory ids, and Apple Home shows the new accessories within a minute or so. Edit the bridge yourself when you want a new OOL entity on Apple Home:

- **Bridge set up in YAML:** use domain-specific globs instead of a fixed list (or a catch-all `*.orchestra_of_lights_hub*`). Home Assistant applies `include_entity_globs` before `exclude_entity_globs`, so a catch-all include would keep playlist slots even if you also excluded `select.*`. An entity listed in `exclude_entities` does win over an include glob.

  ```yaml
  homekit:
    - name: Orchestra of Lights
      port: 21063
      mode: bridge
      filter:
        include_entity_globs:
          - "light.orchestra_of_lights_hub*"
          - "media_player.orchestra_of_lights_hub*"
          - "switch.orchestra_of_lights_hub*"
        exclude_entities:
          - switch.orchestra_of_lights_hub_danger_zone_unlocked
      entity_config:
        light.orchestra_of_lights_hub:
          name: OOL Lights
        media_player.orchestra_of_lights_hub_speaker:
          name: OOL Speaker
          feature_list:
            - feature: play_pause
            - feature: play_stop
        media_player.orchestra_of_lights_hub_shows:
          name: OOL Shows
        switch.orchestra_of_lights_hub_shuffle:
          name: OOL Shuffle
        switch.orchestra_of_lights_hub_bluetooth_audio:
          name: OOL Bluetooth
        switch.orchestra_of_lights_hub_sync_other_lights_to_music:
          name: Sync to Music
        switch.orchestra_of_lights_hub_timer:
          name: OOL Daily Timer
  ```

  The **OOL Shows** tile is a Television accessory (the integration sets `device_class: tv` on `media_player.…_shows`). Pick Christmas Show, Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange, Music Show, Party Mode, Movie Night, Holiday Theme, Random Frenzy (0.7.0) or Christmas Frenzy (0.7.1, last in the list) as an input. Turning it off runs Stop Show (music pauses, a timed show is restored, the lights stay on), not All Off. If the look still on the hub is a named show, the tile stays on with that input; if the lights are off or the look is not a show (for example a solid colour), the tile is off. Turning it on starts the last show, or Christmas Show the first time. On/off and the current input follow the hub within the integration's 30-second poll (and immediately after a command sent from Home Assistant or the Home app), including changes made in the official Orchestra of Lights app or by the hub timer. Show On and Start Light Show are omitted because they duplicate Christmas Show and Music Show. The scripts themselves stay in Home Assistant for automations and for Siri through Home Assistant. Do not set `type: television` under `entity_config` — that key is only valid for switches, fans, and climate, and an invalid key stops the whole HomeKit component from loading. Home Assistant may log that a Television works best in accessory mode; it still works on this bridge and does not need a second pairing.

The **Shuffle** switch (on = Random, off = Loop) is used instead of the Music mode select: HomeKit has no dropdown, so a select appears as a power strip. Tile names are kept under about 18 characters so they are not cut off. Avoid Siri-clashing names like bare "All Off" or "Lights On".

  The speaker stays a regular play/pause accessory (`device_class` unset). Giving it Television or Receiver would also work on this bridge, but a second TV-style tile is not useful and Apple prefers those types in accessory mode. Switch tiles use the standard switch icon; in the Home app, open a tile → settings → tap the icon to pick a better one (for example string lights or a speaker). Home Assistant applies `entity_config` `name:` on reload; Apple Home sometimes keeps the name from first pairing, so rename a tile there if it does not update.

  Then run **HomeKit: Reload** (`homekit.reload`). Keep the same `name` and `port`, or Home Assistant creates a new bridge that needs a new pairing. Removed tiles disappear in the Home app within a minute or so (force-close the app if they linger). You can then make real HomeKit scenes from the show-script switches, which work with Siri and Home automations.
- **Bridge set up in the UI:** open the HomeKit Bridge, choose **Configure**, and edit the include list yourself. Add the everyday entities above (the light, speaker, Shuffle, Bluetooth audio, hub timer, Sync other lights to music, and OOL Shows) or the two Christmas switches. Leave off selects, buttons, sensors, the danger-zone switch, and pairing or reset buttons. Entities from other integrations stay as you set them; this integration never changes the bridge.

HomeKit allows **150 accessories per bridge**, the bridge itself included. The recommended everyday set is the seven hub tiles (light, speaker, Shuffle, Bluetooth audio, hub timer, Sync other lights to music, and OOL Shows), well under the limit. If an accessory looks stale after an entity changes type, use **HomeKit: Reset accessory** (`homekit.reset_accessory`) on that one entity instead of re-pairing.

### Optional advanced example: republishing mDNS from a NAT container

This is **not** required for Home Assistant OS or for a container with working mDNS on the LAN. If your container runtime puts Home Assistant on a private NAT network and Apple Home cannot find the bridge, you can republish the HAP advertisement on the host. `tools/homekit_mdns.py` is one example of that pattern (it uses the macOS `dns-sd` tool). Set `HOST_IP` to a host address the Apple devices can reach, and `HA_CONTAINER` to the container name. An mDNS reflector is often a cleaner long-term fix than a custom advertiser.

## Danger zone

The danger-zone switch starts off and relocks after two minutes, and after a reset or password change. Danger-zone services are admin-only and still require `confirm: true`. Firmware update is never offered. Wi-Fi join is intentionally not exposed until it is verified on hardware. These controls were tested against a simulated hub for byte-accurate frames; reset, bind, unbind and password were not exercised on a live show as part of shipping this version. A live `a6 0c` sent during early research unpaired most devices; see [findings-log.md](findings-log.md).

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
- There is no per-device addressing on the hub. Every command goes to every paired light.
- Colour and theme frames have a practical floor of about 20 ms each (measured in a held session). Shows in this integration are capped at 4 frames a second.

## Troubleshooting

| Symptom | What to try |
|---------|-------------|
| Integration cannot connect | Confirm the host, that the Home Assistant machine can open TCP 8087 to the hub, and that the official app is fully closed. Wrong password fails auth. If the hub password changed, use the reauthentication prompt in Settings → Devices & services. |
| Official app will not connect | Close it fully, wait a couple of seconds for HA's session to drop, try again. |
| Port 8087 accepts no connections, ping still works | Power-cycle the hub (unplug about 10 seconds). Since 0.7.0 Home Assistant raises a Repair for this after about 90 seconds. Close the phone app first and never leave a second client retrying against an idle one. |
| Lights came on when a song started | Expected. Turn the light off separately if you only wanted audio. |
| Hub timer fires an hour off | Integration 0.3.1 and earlier used the Python process time zone. Update to 0.3.2 or later and check Home Assistant's time zone. |
| Preset theme ignores a Steady/Glimmer/Sparkle choice | Expected; those themes always use Lightshow. |
| HomeKit cannot find the bridge | Confirm port 21063 is reachable from the Apple device and that `_hap._tcp` mDNS is visible on that network. On HA OS / host networking this is usually automatic. Across VLANs or a NAT container, add an mDNS reflector (or see the optional advertiser example above). |
| Paired count dropped | Check the device-list attributes. If you ran Reset All Lights, use scan-and-bind-all or the official app, with lights close to the hub. |
| Color looks wrong at low brightness | The hub stores pre-scaled RGB; hue recovery is lossy. |
| `ool.flash` returns `rate_limited` or `coalesced` | Expected protection: at most 6 flashes a minute, and repeats with the same key inside the coalesce window are merged. |
| A show will not start | Check the service error or the Show select's `last_result` attribute: unknown show, a song this setup cannot play, a step beyond `max_duration` (for example the New Year's countdown started at the wrong time), or a file error in `load_errors`. |
| The watchdog never power-cycles | It is off by default and needs a hub power switch. Check the Watchdog sensor's `last_skip_reason`. |
