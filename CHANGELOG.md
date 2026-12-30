# Changelog

All notable changes to the Home Assistant integration are listed here.

## 0.8.3 — 2026-12-30

- **Christmas Lights leaves a music start that began just before the lights.** A song queued while the lights are still off (for example Christmas Music, then Christmas Lights in one scene) is treated as deliberate for 15 seconds, so it is not paused. A song the hub restarts by itself, with no recent integration music start, is still paused. The unset timestamp `0.0` is not treated as recent, including soon after the host boots.

## 0.8.2 — 2026-12-29

- **Christmas Lights snapshot before the lights-on send.** The last music-start timestamp is read before `async_send`, so a song started while the lights-on command is still waiting for the hub (for example Christmas Lights and Christmas Music turned on together) is not paused.
- **Reauth field label.** The reauthentication form shows **Hub password (key)** instead of an unresolved translation key.

## 0.8.1 — 2026-12-28

- **HomeKit sync removed.** The integration no longer rewrites a HomeKit Bridge it did not create. The **Keep HomeKit bridge in sync** option, `homekit_sync.py`, and the related strings are gone. Edit your own bridge and follow the include/exclude list in the Home Assistant guide.
- **Admin-only danger-zone services.** `set_hub_password`, `reset_all_lights`, `bind_device`, `unbind_device`, `scan_and_bind_all` and `start_pairing_scan` are registered with `async_register_admin_service`. Playback and light services stay available to every user. The Danger zone switch and `confirm: true` are still required.
- **Reauthentication.** A rejected hub password raises `ConfigEntryAuthFailed` instead of retrying every 30 seconds. Home Assistant prompts for the new password, the integration checks it against the hub, and the entry reloads.
- **Wi-Fi join removed from Home Assistant.** The `wifi_join` service is gone. The low-level protocol helper remains marked experimental and unused by HA. Wi-Fi join stays unexposed until it is verified on hardware.
- **Christmas Lights leaves deliberate music alone.** Every play or resume the integration sends records a timestamp. A song started from the speaker, `ool.play_song`, Christmas Music, or any other music start is not paused during the 12-second watch after the lights come on.
- New offline tests (`tests/test_review_fixes.py`) and extra Christmas-switch coverage for a speaker/`play_song` start.

## 0.8.0 — 2026-12-17

- **Christmas Lights and Christmas Music switches.** Two new switches for a simple Apple Home setup. **Christmas Lights** is the hub light's on/off as a switch. **Christmas Music** is one on/off music control: on loads the playlist with every song the paired speakers can play (songs 1–6, plus 7–12 only when an Operation 2 speaker is paired and no previous-generation speaker is) if it is not already that set, sets Random, starts the Christmas LightShow if the lights are off or not running a show, and plays or resumes, all in one hub session; off pauses. Random is always set, so shuffled playback of all playable songs is the default and a separate Shuffle tile is not needed.
- **Lights on no longer brings back stopped music.** The hub can restart a song it remembered when it is powered on again. When Christmas Lights turns the lights on and music was not playing before, it pauses that song again: right away if the status read after power-on shows it playing, otherwise within about 12 seconds (status checked every 3 seconds). Music that was playing keeps playing, and music started on purpose with Christmas Music during that time is left alone.
- **Docs.** The Home Assistant guide describes the two switches and a two-tile HomeKit Bridge filter.
- New offline tests (`tests/test_christmas_switches.py`).

## 0.7.3 — 2026-12-16

- **HACS brand check.** Removed the stray `README.md` from `custom_components/ool/brand/`. HACS and hassfest only allow the brand image files (`icon.png`, `icon@2x.png`, `logo.png`, `logo@2x.png` and their `dark_` variants) in that folder, so the extra file made the HACS review fail. The images themselves are unchanged.

## 0.7.2 — 2026-12-07

- **Repeated power-off.** Turning the lights off (the light entity, All Off, a restore back to off, and the xLights/FPP bridge off channel) now sends the same normal off frame (`a6 09 00`) three times in one session, about a second apart, with `af` keepalives so the connection is never quiet for more than 0.7 s. The official app has no separate projector off; the hub then sends one unacknowledged wireless off to every paired device, and a projector can miss that single shot. Repeats give it more chances. Turning the lights on is still a single command. Mid-flash and show-step offs stay a single frame so their timing is unchanged. The repeat count is an option (**Off command repeats**, default 3, range 1–5) and can be changed without reloading.
- **Docs.** README and the Home Assistant guide now match 0.7.2: Frenzy, repeated off, the seven everyday HomeKit tiles, and the known limits (one client at a time, ~20 ms/frame floor, no per-device addressing).
- **About.** The README now says this is a personal hobby project, and that Grok Bot helped create and test the integration.

## 0.7.1 — 2026-12-06

- **Christmas Frenzy.** Like Random Frenzy, but only Christmas-coloured looks: Christmas LightShow (Lightshow only — it is a preset), Warm White, Soft White, Antique White, Incandescent White, Gold, Red, Golden Yellow, Green, Red & White, Red & Green, and Red, White & Chartreuse, each with every effect the hub allows for that theme (56 combinations). Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange, cool whites, orange, pink/blue/turquoise combos and the other holidays are left out. It reuses the same held-session engine (no back-to-back repeats, keepalive every 0.7 s, ends after one hour, restores on stop). Start it from the new **Christmas Frenzy** input on the OOL Shows tile (last in the list), `script.ool_christmas_frenzy` (kept off the HomeKit bridge), the service `ool.christmas_frenzy`, or `ool.random_frenzy` with `pool: christmas`. It shares the **Frenzy hop interval** number and defaults to 0.25 s.

## 0.7.0 — 2026-12-06

- **Random Frenzy.** A show that hops between random built-in theme and effect combinations (167 valid ones: the four preset shows, Multichange, every solid colour and colour combination with all five effects, and the holiday themes with their four effects; no plain whites), never the same combo or even the same theme twice in a row. It runs in one held session, keepalives every 0.7 s between hops, so the hub is never left quiet. Hop interval 0.25-30 s, default 1 s, set with the new **Frenzy hop interval** number (changes a running frenzy at the next hop) or the `interval` field of the new `ool.random_frenzy` service. Start it from the new **Random Frenzy** input on the OOL Shows tile (last in the list, so the other inputs keep their numbers) or with `script.ool_random_frenzy` (example in `examples/homekit_scenes.yaml`, for Siri through Home Assistant). Stop Show, turning OOL Shows off, picking another show or any other command stops it and puts the earlier look back; it also ends itself after one hour.
- **Idle-holder lock-up hardening.** The 2026-12-06 stress test found what wedges the hub's TCP server (an idle connection plus a second client retrying; only a power cycle clears it, see `docs/findings-log.md` section 12). A session that connects but gets no answer to the handshake is now closed after about 2 s instead of being held. After any refused or unanswered connect the next attempt waits 5 s, then 10 s, then 15 s while it keeps failing; a clean session resets that. A connected session never goes more than 0.7 s without sending a frame (checked by a test).
- **Repair when the hub stops serving.** When 3 polls in a row (about 90 s) are refused, or connect and then go unanswered, while the host itself answers, Home Assistant shows a Repair and a notification telling you to close the phone app and power-cycle the hub. Both clear by themselves once the hub answers. Timeouts (hub off or off the network) do not trigger it. New `ool_event` types `hub_not_serving` and `hub_serving_again`.
- Connection errors now carry a `kind` (`unreachable`, `refused`, `silent`, `dropped`) next to the existing `stage`.
- New offline tests (`tests/test_frenzy.py`): the frenzy pool and picker, a live frenzy against the fake hub (timing, live interval change, keepalives, stop, take-over, max duration), no-idle sessions, back-off steps and the repair logic.

## 0.6.0 — 2026-12-06

Release notes for 0.6.0 include everything in 0.5.0 below (0.5.0 was never tagged on its own).

- **HomeKit "OOL Shows" picker.** A new `media_player` (`media_player.orchestra_of_lights_hub_shows`, a Television in Apple Home) folds the show scripts into one input picker: Christmas Show, Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange, Music Show, Party Mode, Movie Night, Holiday Theme. Off runs Stop Show and leaves the lights on.
- **Shuffle switch** (on = Random, off = Loop) stands in for the Music mode select on HomeKit, where a select shows up as a power strip.
- **Cleaner HomeKit bridge.** The recommended filter exposes seven tiles (light, speaker, Shows, Shuffle, Bluetooth, Sync to Music, Daily Timer) with short names; scripts, playlist slots, buttons and sensors stay off the bridge. No re-pairing is needed when the list changes.
- **Brightness sticks.** Changing brightness while a theme runs now stores the brightness and re-sends the theme, so the animation keeps going. Home Assistant had been showing the leftover colour-mode brightness.
- **Tiles update on their own.** Everything follows the 30-second hub poll and refreshes at once after a command from Home Assistant or HomeKit. The Shows tile now follows the hub's live look (theme, brightness, music), so changes made in the official app or by the hub timer show up within about 30 seconds; a look that is not one of the shows reads as off.
- **Final name and branding.** The integration is now listed as **Orchestra of Lights (unofficial)** with a clear not-affiliated-with-Gemmy note. The domain stays `ool`, so entity ids, automations and the HomeKit bridge are unchanged. New original icon and logo in `custom_components/ool/brand/` (Home Assistant 2026.3+ loads them locally), generated by `tools/make_brand.py`.
- **HACS readiness.** `hacs.json` cleaned up, manifest version, documentation and issue tracker links, and a release workflow.

## 0.5.0 — 2026-12-06

- **Mixed scenes and holidays.** New options page with **Hue lights** and **WLED lights** lists, **Game Day team colours**, **Auto holiday theme** (off by default) and **Quiet hours**. `ool.apply_theme` applies one of nine themes (Christmas, New Year, Valentine's Day, St. Patrick's Day, Easter, July 4th, Halloween, Thanksgiving, Game Day) to the display and the other lights, or `today`'s theme. New **Holiday theme** sensor and `holiday_theme: true` show step.
- **Sync other lights to music** switch (off by default): Hue/WLED lights pulse on whole beats of an estimated per-song tempo while an OOL song plays (Hue at most 1 update/s per light, WLED 2/s), then go back to how they were. Does nothing with no lights configured.
- **Countdowns.** `ool.run_countdown` (target up to 1 h 50 min away, start/final looks, optional song, hold time) on the show engine; new **Christmas morning** show, a custom-date template and a countdown blueprint.
- **Quiet hours.** Play and resume frames are refused during the window (entities, services, shows and countdowns); pause and volume still work.
- **Smarter schedules.** Example automations (only when home, stop in rain or wind, calmer after 10 PM, quiet-hours music block, Christmas morning, daily holiday theme, Game Day) and a smart-schedule blueprint, all disabled.
- **xLights / FPP bridge v1** (off by default): DDP or E1.31 receiver, configurable port, universe and start channel, optional power and theme channels. One held session, at most 4 frames/s with the latest value winning, yields to any other command and restores the earlier look after 5 s of silence. `tools/ool_bridge_send.py` test sender.
- **Siri / Apple Home.** `examples/homekit_scenes.yaml` (Start Light Show, Party Mode, Movie Night, Holiday Theme, Stop Show). The recommended HomeKit filter (and the **Keep HomeKit bridge in sync** option) exposes the everyday controls: the light, speaker, Music mode, Bluetooth audio, the hub timer, Sync other lights to music, and OOL scripts/scenes. Playlist slots, Effect style, Show, buttons and sensors are left off, because HomeKit turns each select into a power strip. YAML bridges should use domain-specific `include_entity_globs` (a catch-all include wins over `exclude_entity_globs`). No re-pairing is needed when the list changes. A **Shuffle** switch (on = Random, off = Loop) is the HomeKit-friendly stand-in for the Music mode select. Suggested short tile names are in the Home Assistant guide. An **OOL Shows** television media player folds the distinct show scripts into one source picker (off = Stop Show, lights stay on). Show scripts are left off the HomeKit bridge. The Shows tile's on/off and current input follow the hub's live look (and music), not only the last command; an unmatched look is off. Everyday tiles refresh from the 30-second hub poll and immediately after a command we send.
- **Fixes.** Unloading or reloading the entry raised `TypeError: a coroutine was expected` (unload callbacks now return coroutines). Restoring a theme after a colour flash, show or bridge session now also puts back the hub's stored colour and brightness. Changing brightness while a theme is running now stores the new brightness and re-sends the theme, so the animation keeps going and the chosen brightness sticks (a theme frame does not itself change the brightness byte; Home Assistant had been showing the leftover colour-mode brightness and a brightness-only command left the theme).
- New offline tests: themes and the holiday calendar, apply plans, tempo limits, quiet-hour windows, DDP/E1.31 parsing and the bridge over real UDP, countdown timing, the holiday show step, music sync limits and the HomeKit sync planner.

## 0.4.0 — 2026-12-06

- **One command queue for the hub.** Every write (entities, services, flashes, shows, danger-zone actions) goes through a single serialised queue: at least 1 s between sessions, 5 s after a failure, no bursts. The queue remembers whether a colour or a theme was last sent (the hub's status cannot tell), snapshots power, look, music and volume before a temporary action, and restores only what changed (volume, music, look, power off last).
- **`ool.flash`.** Flash a colour or theme 1–10 times (on/off times 0.25–10 s, off phase dark, power or none), then restore. At most 6 flashes a minute, same-key repeats inside the coalesce window are merged, stale requests (over 10 s) are dropped, and flashes are skipped while a show runs. Returns the outcome.
- **Show engine.** `ool.run_show`, `ool.stop_show`, `ool.list_shows` and a **Show** select. A show holds one session, sends at most 4 frames a second, keeps the session alive, re-asserts the look every 2 minutes, honours `at`, `at_time`, `delay`, `wait`, `repeat` and `max_duration`, and restores the earlier state when it ends or is stopped. Shows come from the integration (**Demo**, **New Year's countdown**), from `<config>/ool_shows/*.yaml|json`, or from service data. Shows that use a song the setup cannot play are refused, and a song is checked again just before it is sent. A manual command stops a running show; danger-zone actions stop it with restore.
- **Smart plugs per set and hub watchdog (optional).** New options: hub power switch, watchdog (off by default), failed polls before a power cycle (3), cooldown (30 min), and a set-to-plug map that adds **Set &lt;name&gt;** switches. The watchdog counts only refused or timed-out connections, turns the plug off for 10 s and on again, fires `ool_event` (`watchdog_power_cycle`, `watchdog_skipped`) and is counted by a diagnostic **Watchdog power cycles** sensor. Everything works with no plugs configured.
- Example automations (doorbell, arrival, weather alert, team score, New Year's, watchdog notification) and two blueprints, all disabled. New `docs/custom-functions.md`.
- **Docs fix:** RF opcode `F1` is pair (bind, sent for `a5 01`) and `F9` is unpair (unbind, sent for `a5 02`); earlier docs and the sniffer sketch had `F9` as bind. The integration only sends the TCP `a5 01` / `a5 02` frames, which were already correct, so pairing code is unchanged.
- Connection errors now say whether the TCP connect itself failed (`stage="connect"`), which the watchdog uses.
- New offline tests: queue, restore order, flash timing/coalescing/rate limit, show timing and the 4 frames/s cap, stop and restore, gating, `at_time` across midnight, set map, and the watchdog with a fake switch.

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
