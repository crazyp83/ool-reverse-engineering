<cursor_untrusted_data_1337 source="CallDynamicTool">

# Custom functions for Orchestra of Lights (OOL) hardware

Research and design notes, December 2026. The first three builds are implemented in integration **0.4.0**: `ool.flash` with a shared command queue, the show engine (`ool.run_show`, built-in Demo and New Year's countdown), and optional smart plugs per set plus a hub watchdog. See [home-assistant.md](home-assistant.md#flashes-shows-and-smart-plugs-040) for how to use them.

Reference hardware: hub GPO883047B (V2, ESP32, firmware 5.8.3), about ten paired devices (light strings, net lights, bulbs, a projection set and a first-generation Lightshow Box), alongside Home Assistant, HomeKit, Hue and WLED.

Confidence tags: [C] confirmed from code or live test, [I] inferred, [U] unknown.

---

## 1. Can we address the sets individually?

**No, not with this hub as shipped.** Every command that changes what the lights do is group-wide, and the hub has no path to aim one at a single device or slot. [C for the hub and app; U for the lights' own firmware, which we have never seen]

Evidence

| Layer | What we checked | Result |
|---|---|---|
| App 4.3.7 (decompiled) | Every `aa` command builder | Only types 01 music, 02 theme+effect, 03 colour+brightness, 05/06 playlist, e0 timer, e1 clock. No key, slot or mask in any of them. [C] |
| Cloud MQTT shadow | JSON keys the app writes | Theme, colour, music, timer, power. `device_bind_list` appears only for pairing. [C] |
| Hub firmware 5.8.3 | TCP dispatcher (the CDN 5.8.3 file is byte-identical to the image in app 4.3.7, same SHA-256) | `aa` handles only 01/02/03/05/06/e0/e1; `a6` only 01/02/09/0a/0b/0c/0d/bb; `a5` only 00/01/02/03/ff; `a0` only 00/01/02. Anything else is ignored. No unmapped sub-type exists. [C] |
| Hub firmware 5.8.3 | Colour and theme handlers | Colour copies R, G, B and brightness only. The three zero bytes (frame bytes 9-11) are never read. Theme copies theme and effect only. [C] |
| Hub RF transmit task | The 10-byte radio packets | Runtime packets are `[group id (2 bytes) | opcode | params]`: theme `02 theme effect 00 00 00 00 00`, colour `03 R G B 00 00 00 00`, music `01 ...`, off `F5`, Bluetooth `FB`. No slot or device key. [C] |
| Hub RF transmit task | Where device keys appear | Only in pairing: opcode `F1` carries a 6-byte key (and probably a slot number in byte 9) and is what `a5 01` bind sends; opcode `F9` carries a 6-byte key and is what `a5 02` unbind sends. [C for the wiring, I for the slot byte] |
| Group id | Where it comes from | One 16-bit id per hub (low 16 bits of its Wi-Fi MAC). TCP cannot change it; `a5 03` only renames. [C] |
| App group feature | "Group Smart Products", "Edit Group" strings | The strings exist in the resource table but no code or layout uses them. A feature that never shipped. [C] |
| Patent US 10,478,743 | Addressing scheme | Not disclosed. It describes a hub bridging phone and 2.4 GHz link, and a speaker generating the lighting signal. [C] |

Correction to earlier notes: `F9` is **unbind**, not bind, and bind is `F1`. The earlier table guessed from the opcode name; the docs were corrected in 0.4.0.

Workarounds, ranked

| Workaround | What it gives you | Verdict | Effort | Main risks |
|---|---|---|---|---|
| Smart plug per set | On/off per set, any colour state on the rest | **Do now.** Works for AC-powered sets (strings, bulbs via their lamp, projector plug). On/off only. | Hours, about the price of a few plugs | Unknown: what a set shows when power returns (hub only pushes state on commands). Test with one set first. Use LED-rated plugs; 120 V. |
| One hub per zone | True independent colour, theme, music and timer per zone | **Best real answer. Pilot with one extra hub.** Home Assistant supports it today (one config entry per hub). | Medium: buy a hub, move a set, measure | Moving a set means unbind, scan, bind (about 30 s plus 1.5 s per device). `a6 0c` Reset All Lights broadcasts `FF FF F2`, so it can reset every Gemmy light in radio range, including the other hub's zone. Never run it on a two-hub site. [U] whether a light bound to hub A accepts hub B's bind before being unbound. |
| Custom RF bridge (after decoding the radio) | Unlimited "virtual hubs", each with its own group id, plus fast streaming | **Later.** Per-device runtime addressing still does not exist; zones come from different group ids. | XL, needs a logic analyzer and nRF/SI24 board (about $20-30) | Rate, CRC and sync unknown. Bind/unbind frames can orphan lights (recoverable from a real hub). |
| Bind/unbind subsets ("freeze-frame" zones) | Unbound lights ignore group commands, so you could set colour A, unbind A, set colour B | **Not recommended.** Unknown what an unbound light shows. | Large | Slow (20-26 s scan, 500 ms per key), lock-up risk from repeated sessions, slot renumbering, pairing loss. |
| Generation split (accidental zones) | During Op.2 songs, older items glow warm white while Op.2 items animate | Free, but only for songs 7-12 and only with an Op.2 speaker | None | Not controllable. |

---

## 2. What the hardware can do (capability envelope)

- TCP 8087, one client, frames: power, 44 themes x 5 effect styles (preset shows 0, 1, 2, 4 are always Lightshow), steady RGB + brightness, music play/pause/resume/volume/mode, 12-slot playlist (songs 1-6 only with a gen-1 speaker or box), timer (one daily window), Bluetooth audio on/off, pair/scan/unpair.
- Colour is steady: the hub does no fades or animation. Animation means sending frames. The official app's colour picker sent 3 colour frames in 0.6 s on one session, so about 5 frames per second is already proven safe on a held session. [C, capture]
- What locks the hub up is not frame rate and not clean rapid reconnects: a 2026-12-06 ramp of clean sessions (connect, hello, status, close) from a 5 s gap down to no gap passed 100 of 100. It is **one idle connection (sending nothing) plus a second client that keeps retrying**: after about five ignored retries the hub's TCP server dies (ping still works) until a power cycle. Reproduced the same night; see [findings-log.md](findings-log.md) section "Stress test".
- The hub never emits beats. Beat sync is speaker to lights over 2.4 GHz. [I]
- State readback: `a6 01` returns theme, effect, RGB, brightness, power, music state. That makes save/flash/restore easy. [C]

---

## 3. Ideas

Feasibility and value are 1-5 (5 best). Effort is a size, not a promise.

| Rank | Idea | What it does | Path | Feas | Effort | Value | Risks |
|---|---|---|---|---|---|---|---|
| 1 | Event flashes and notifications | Doorbell, presence, sports score, weather alert or holiday trigger saves state, flashes or pulses, restores | TCP now | 5 | S (1-2 days) | 4 | Burst of triggers can lock the hub: needs a queue and rate limit. Whole display only. Official app must be closed. |
| 2 | Sequenced show engine | Timed steps of theme, colour, brightness, music and volume from a script or UI | TCP now | 4 | M (4-7 days) | 5 | Holding a session blocks the app and HA polling. Re-assert colour every few minutes (reported reverts). Disable the hub timer. |
| 3 | Per-set smart plugs | Switch each set's AC feed from HA | New hardware, HA now | 5 | S | 3 | On/off only. Power-up behaviour unknown. 120 V: LED-rated plugs. |
| 4 | Hub watchdog plug | Smart plug on the hub's 5 V adapter; HA power-cycles it when port 8087 stops answering while ping still works | New hardware, HA now | 5 | S | 4 | A 2026-12-06 live unplug (lights on, firmware 5.8.3) kept power, theme, brightness, volume, shuffle, timer, playlist, and pairings. Cycle only after several minutes of failures. |
| 5 | HomeKit and Siri scenes | Expose HA scripts (Christmas Eve, Movie night, All off) as HomeKit scenes with voice | TCP now (bridge already set up) | 5 | S | 4 | Rapid scene taps can burst the hub: share the queue from idea 1. |
| 6 | Unified scenes with non-OOL lights | One HA scene drives OOL, Hue, WLED and plugs together | TCP now | 5 | S-M | 4 | OOL themes are device-rendered; only steady colour can be mirrored exactly. |
| 7 | Custom music over Bluetooth audio | Any song through the speaker's Bluetooth; the speaker's own beat detection (if it applies to Bluetooth sources) drives the lights | TCP now plus a 10-minute test | 3 | S to test, M to productise | 4 | [U] whether lights follow a Bluetooth source. No hub risk. |
| 8 | Song-timed Hue and WLED sync | For the built-in songs, a beat/cue map per song fires Hue and WLED cues from the known play start; or WLED audio-reactive hears the speaker | TCP now | 4 | M | 4 | Start-latency and pause/resume drift (about 0.3 s); Hue bridge rate limit; not true beat sync from OOL. |
| 9 | Multi-hub zones | One extra hub per zone, each light bound to one hub | New hardware | 3 | M (pilot) | 4 | Rebinding effort; `a6 0c` can reset other zones; [U] cross-hub bind behaviour. |
| 10 | Energy-safe schedules | HA schedules replace the single daily hub timer: sunset offsets, holidays, away mode, daily hour cap, power-monitoring plugs | TCP now | 5 | S | 3 | Hub timer and HA must not both be on. DST handled since 0.3.2. |
| 11 | New Year's countdown | Scenes from 11:55 PM, last-10-seconds colour per second, midnight show and song | TCP now (first show of idea 2) | 4 | S on top of the engine | 3 (time-limited) | Needs a held session; rehearse on Dec 31 morning. |
| 12 | Party mode via HA media | HA media group plays on other speakers while a Bluetooth transmitter feeds the OOL speaker; lights follow it | TCP now plus a Bluetooth A2DP transmitter | 3 | M | 3 | Bluetooth latency of about 200 ms against other rooms. |
| 13 | Box outlets as switched loads | The 6 outlets follow the show: on with the show, off with it, flashing during music | TCP now | 5 | none | 2 | 1.25 A per outlet, 8 A fuse. Flashing is unsuitable for motors. Never open the case: triac tabs can be live. |
| 14 | xLights and FPP cue bridge | FPP or xLights cues call HA services; or a one-channel RGB bridge maps to colour frames at up to 5 per second | TCP now | 3 | M | 2 | No pixel model on OOL. Lock-up if mapped too fast. |
| 15 | ESP32 RF bridge emulating the hub | After decoding the radio: virtual hubs and zones, fast streaming, no TCP lock-ups | Needs RF decode and new hardware | 1-2 | XL (weeks) | 5 | Radio unknown (rate, CRC, sync). Transmit rules. Bind/unbind packets can orphan lights. |
| 16 | Box custom outlet chaser | Per-outlet chase patterns | Needs RF decode | 1 | XL | 3 | 120 V. A $15-30 ESPHome relay board does this today. |
| 17 | Bind/unbind subset zoning | Freeze-frame zones by unbinding sets | TCP now but slow | 2 | L | 2 | See workarounds. |

Also covered above: per-device control (section 1), adding non-OOL lights (idea 6), Siri/HomeKit (idea 5), energy-safe schedules (idea 10), countdowns (idea 11).

---

## 4. Top 10

1. Event flashes and notifications
2. Sequenced show engine (with the New Year's countdown as its first show)
3. Per-set smart plugs
4. Hub watchdog plug
5. HomeKit and Siri scenes
6. Unified scenes with Hue, WLED and plugs
7. Custom music over Bluetooth audio
8. Song-timed Hue and WLED sync
9. Multi-hub zones (pilot)
10. Energy-safe schedules

Ranked by value first, then by how soon it pays off. Ideas 3 and 4 jump ahead of the cheap schedule work because per-set control is the most requested feature and the hub's only known failure needs a power cycle.

---

## 5. Build first: three designs

### Build 1: event flashes with a shared command queue (S)

- Add one HA service, `ool.flash`: save state with `a6 01`, send a colour or theme, wait a duration, restore (power, theme or colour, brightness).
- A single queue serialises every OOL call. Rules: one session at a time, at least 1 s between sessions, 5 s after a failure, collapse duplicate triggers within 3 s, drop flashes older than 10 s.
- Triggers are plain HA automations: doorbell, presence arrival, score change, weather alert, holiday date. Ship 3 examples.
- Done when: a doorbell flash restores the previous show exactly; 20 rapid triggers cause at most a few flashes and no lock-up.
- Prerequisite: none. The queue is reused by every later idea.

### Build 2: show engine plus New Year's countdown (M)

- A show is a list of steps: `at` (offset in seconds), action (theme, colour, brightness, play song, volume, pause), optional `repeat`.
- Runner holds one TCP session for the whole show, sends `af` keepalive every 5 s of idle, caps colour steps at 4 per second, re-asserts the current colour every 2 minutes, and refuses to start if the hub timer is enabled.
- First show: the New Year's countdown. 11:55 PM to 11:59:50 PM theme steps; last 10 seconds one colour per second; at midnight Lightshow theme plus song 1.
- Guardrails: abort on two failed sends, always finish by restoring saved state, expose a stop button.
- The app itself sends about 5 colour frames a second on one session, so 0.4.0 caps shows at 4 frames a second.

### Build 3: plug-per-set control and the watchdog (S)

- Buy two or three LED-rated smart plugs. Put one on a Mini String set and test power-up behaviour: what it shows when power returns while the hub is on a colour, on a theme and off.
- Put one on the hub's 5 V adapter. HA rule: port 8087 refuses or times out for 5 minutes while the hub still answers ping, then switch the plug off for 10 s and on again. Notify the owner.
- Done when: a set can be turned off without changing the others; the watchdog recovers a simulated lock-up (simulate it by blocking port 8087).
- Optional follow-on: buy one extra hub, move one set, record the unbind, scan and bind timings, and check whether commands stay separated.

---

## 6. Short notes on the specific questions

**Custom shows over Bluetooth audio versus the built-in 12.** Built-ins have synced pre-programmed light shows. Bluetooth audio plays any track, but whether the lights react depends on the speaker's own beat detection, which the patent describes as audio-driven. A 10-minute test settles it: pair a phone to the speaker, play a song, watch the lights. If the lights react, idea 7 is nearly free. If not, shows from idea 2 plus a song timeline (idea 8) are the substitute.

**Hue and WLED on the same beat.** There is no beat signal to tap: the hub never emits beats and the speaker-to-light link is undecoded. Two practical routes: a cue map per built-in song (idea 8), or a WLED node with an audio-reactive microphone near the speaker, which needs no OOL data at all.

**Per-device control: TCP or RF?** Neither, at runtime (section 1). RF only lets you choose a group id, which is how zones could work.

**Box outlets.** Six independent triac channels, hub-switched; the box generates its own per-channel flashing during music. No per-outlet command is known. As switched loads they are a hub-slaved AC switch. Keep loads under 1.25 A each.

**xLights and FPP.** OOL has no pixel model, so the bridge is cue-based. Worth building only if xLights is already part of the plan.

**Custom RF bridge.** The only route to real streaming and virtual zones. Gear is cheap, the decode is the work. Parked until someone has the gear.

**Energy-safe schedules.** The hub has one daily window; HA can do sunset offsets, holiday windows and a daily hour cap. Power-monitoring plugs cover the 120 V side.

---

## 7. Risks and guardrails

- Hub lock-up: use one queue, one session at a time, held sessions for shows, at least 1 s between sessions. Never loop reconnects. Never leave a connected session idle: send a frame or an `af` keepalive at least every 0.7 s, or close it. After a refused or unanswered connect wait 5 s, growing to 15 s, and tell the user (0.7.0 raises a Repair after 3 such polls). Recovery is a power cycle (idea 4). Clean sessions at no gap did not wedge the hub in a 2026-12-06 test, so the 1 s gap is a safe margin; a second simultaneous client is accepted but ignored (and is what makes an idle holder dangerous).
- 120 V: only use LED-rated plugs; never open the Lightshow Box while plugged in; outlet loads under 1.25 A each.
- Firmware: `a6 bb` and `a6 0b` stay blocked. Nothing here needs firmware changes.
- Dangerous frames: `a6 0c` (broadcasts `FF FF F2`), unbind, password and Wi-Fi frames stay behind explicit confirmation. On a two-hub site `a6 0c` is worse than on one.
- The official app and HA cannot hold the hub at the same time.

## 8. Open questions and cheap tests

1. Do lights follow a Bluetooth audio source? (10 minutes at the speaker.)
2. What does a set show when power returns? (one plug, 5 minutes.)
3. Hub power-outage persistence with the lights on is done (2026-12-06; see [findings-log.md](findings-log.md)). The lock-up ramp is done too (no failure down to a 0 s gap with clean sessions), and the stress test then found the real trigger (an idle holder plus retrying clients). A random theme/effect hop test passed at 3, 2, 1, 0.5 and 0.25 s per hop. The lights-off outage case was not tested.
4. Does a light bound to one hub accept another hub's bind, and can unbind alone free it? (needs a second hub.)
5. Is byte 9 of the `F1` bind packet a slot number? (needs the logic analyzer.)
6. What do the three zero bytes in the colour frame do on the lights? The hub never reads them, so probably nothing.

---

## What 0.4.0 implemented

| Design | In 0.4.0 | Differences from the design above |
|---|---|---|
| Build 1: event flashes and a shared queue | `ool.flash`, `HubQueue` (every hub write), example automations and blueprints, all disabled | Coalesce window 5 s by default; at most 6 flashes a minute; flashes older than 10 s are dropped; skipped while a show runs |
| Build 2: show engine and New Year's countdown | `ool.run_show` / `stop_show` / `list_shows`, the **Show** select, built-in **Demo** and **New Year's countdown**, user shows in `<config>/ool_shows/` | Keepalive every 0.7 s when idle (the hub drops a quiet client after about 2 s); 4 frames a second; colour/theme re-asserted every 2 minutes; songs the setup cannot play are refused |
| Build 3: plugs per set and the watchdog | Options: hub power switch, watchdog (off by default), failed polls (3), cooldown (30 min), set-to-plug map; **Set &lt;name&gt;** switches; **Watchdog power cycles** sensor; `ool_event` | Counts only refused or timed-out connections (not a busy hub); no ping check |

## What 0.5.0 implemented

| Idea | In 0.5.0 | Notes |
|---|---|---|
| Mixed scenes with other lights | Hue and WLED light options, `ool.apply_theme` with nine themes (Christmas, New Year, Valentine's Day, St. Patrick's Day, Easter, July 4th, Halloween, Thanksgiving, Game Day) | Colours round-robin over the other lights; a WLED effect only when the light has it; Game Day uses 1–4 team colours |
| Holiday calendar | **Holiday theme** sensor; **Auto holiday theme** option (off by default); `holiday_theme: true` show step | Fixed date windows plus computed Easter and US Thanksgiving |
| Beat-synced lights | **Sync other lights to music** switch (off by default) | Tempo-matched from an estimated BPM per song, not beat-locked; Hue at most 1 update/s per light; does nothing with no lights |
| Countdowns | `ool.run_countdown`, **Christmas morning** show, custom-date template and blueprint | Built on the show engine; last 10 s count down one colour a second |
| Smarter schedules | Quiet hours option (music start refused), example automations and a blueprint for presence, weather, wind and late hours | All examples disabled |
| xLights / FPP | DDP or E1.31 receiver (off by default) mapping 3 channels to the whole display, optional power and theme channels | One held session, at most 4 changes/s, latest value wins, yields to any other command, restores the earlier look |
| Siri / Apple Home | Seven scripts (`examples/homekit_scenes.yaml`). Edit your own HomeKit Bridge and include the everyday tiles or the two Christmas switches | This integration never creates or rewrites a HomeKit Bridge; YAML bridges use `include_entity_globs` |

Still not possible: addressing one set, beat-accurate sync (the hub does not report position), and streaming faster than the hub accepts.



</cursor_untrusted_data_1337>

## What 0.7.0 implemented

| Idea | In 0.7.0 | Notes |
|---|---|---|
| Random Frenzy | `ool.random_frenzy`, the **Random Frenzy** input on the OOL Shows tile, `script.ool_random_frenzy`, the **Frenzy hop interval** number | One held session on the show engine; random valid built-in theme + effect (167 combos), never the same combo or theme twice in a row; hop 0.25-30 s, default 1 s; keepalive every 0.7 s between hops; ends on Stop Show, OOL Shows off, another show or command, or after 1 h |
| Lock-up hardening | No idle sessions, 2 s give-up on an unanswered handshake, 5/10/15 s back-off after a refused or unanswered connect, Repair after 3 such polls | Based on the idle-holder reproduction (findings log) |

## What 0.7.1 and 0.7.2 implemented

| Idea | In | Notes |
|---|---|---|
| Christmas Frenzy | 0.7.1 | `ool.christmas_frenzy` (or `ool.random_frenzy` with `pool: christmas`), the **Christmas Frenzy** input (last on the OOL Shows tile), `script.ool_christmas_frenzy`. Same engine and hop interval number as Random Frenzy; 56 Christmas-coloured combos (Christmas LightShow as Lightshow, warm whites, gold, red, green, and the red/green/white combinations); defaults to 0.25 s |
| Repeated off | 0.7.2 | The normal off frame is sent three times in one session (option **Off command repeats**, 1–5, default 3), about a second apart, so a projector is more likely to hear the hub's single unacknowledged wireless off |
