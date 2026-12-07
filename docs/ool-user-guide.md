# Orchestra of Lights (unofficial) user guide

This is a short, original guide for people who want to use the Home Assistant integration in this repository. It is **not** a copy of Gemmy's manuals. For official instructions, videos, and product lists, use the links at the end.

This project is not affiliated with Gemmy Industries.

## What you need

Orchestra of Lights is a holiday lighting system. One **hub** talks to a mix of lights, projectors, and speakers over a short-range 2.4 GHz radio. You configure the system first in the official **Orchestra of Lights** app, then point Home Assistant at the same hub.

You need:

- An Orchestra of Lights **hub**
- At least one compatible light, projector, or other show item
- The official app, on a phone or tablet that can reach the hub
- For built-in show music, a compatible **speaker** item (a projection set with speaker, a Virtuoso / light-show box with speaker, or a later Operation 2 speaker)

The 2024 "V2" hub studied here is model **883047** (FCC ID [GPO883047B](https://fccid.io/GPO883047B)). It has both **Ethernet** and **2.4 GHz Wi-Fi**. Earlier indoor hubs and the newer Operation 2 hub are part of the same product family; this integration was tested against firmware **5.8.3** (radio version 4) on the 2024 V2 hub. A 2024–2025 or Operation 2 hub is what Gemmy documents for the six newer songs.

### Operation 1 vs Operation 2

Gemmy sells a later "Op. 2" / "Opus 2" collection alongside the earlier items (sometimes called Operation 1 or simply the original collection).

- One hub can run a mix of items. Official materials say a current hub can control a large number of products (on the order of 60).
- There are **12** built-in songs in the current app. The first six work with the original speakers. Songs 7–12 are the Operation 2 tracks and need an Operation 2 speaker (for example a Universal Virtuoso Speaker or a Merry Moves spotlight set with speaker), plus a 2024–2025 or Op. 2 hub.
- Many light and décor items now have an Op. 2 variant (trees, pathway lights, curtain lights, rope and net lights, and so on). Product names and type codes used by this integration are listed in [app.md](app.md) and in `custom_components/ool/const.py`.

Current product photos and names are on the official [products](https://orchestraoflights.com/products/) page. Relevant FCC filings, including user-manual exhibits, are public: [GPO883047B](https://fccid.io/GPO883047B) (2024 hub), [GPO113687](https://fccid.io/GPO113687) (light strings), [GPO883104B](https://fccid.io/GPO883104B) (projection), and [GPO883103B](https://fccid.io/GPO883103B) (speaker / light-show box).

## First-time setup in the official app

Do this in the official app **before** you add the Home Assistant integration. The app's own setup screens and Gemmy's [setup resources](https://orchestraoflights.com/setup-resources/) walk through the details; the outline below is only what the integration depends on.

1. Install the official app from the [App Store](https://apps.apple.com/us/app/orchestra-of-lights/id1432527373) or [Google Play](https://play.google.com/store/apps/details?id=com.gemmy.orchestraoflights).
2. Power the hub. If you use Ethernet, plug that in; if you use Wi-Fi, you will give the hub your home network during setup. Either is fine for Home Assistant later, as long as the Home Assistant host can reach the hub (see [Finding the hub's address](#finding-the-hubs-address)).
3. Follow the app's hub setup. On a Wi-Fi-first setup the phone may join a temporary hub network (often named like "Hub-Orchestra of Lights") so the app can hand the hub your home Wi-Fi settings, then you rejoin your own network. Newer hubs may also be set up while Ethernet is already connected.
4. When the hub is on your network, **set a hub password** if the app offers it (or set one under the app's hub/settings screens). This is a **password you choose**, 6–10 characters. It is not derived from the serial number or MAC address, and it is not a hidden factory key. Home Assistant needs this same password. If you later forget it, you can change it in the official app — or, as a last resort, use the hardware reset on the hub (see [Reset and re-pair](#reset-and-re-pair)) and set a new one, which also means pairing lights again.
5. Power the lights, projectors, and speakers you want in the show, reasonably close to the hub, and let the app find them.

### Pairing lights and speakers

OOL accessories generally **do not have a separate pairing-mode button**. The hub scans for powered-on devices that are not already paired. Plug the item in near the hub and use the app's scan or "manage items" flow (the official app shows a connected indicator when a product is bound).

If a scan misses a device:

- Unplug it, move it closer, and plug it back in while the app is scanning. The hub only listens for a short window.
- If the item was previously paired to a **different** hub, the usual recovery is to unplug and replug it several times (the official guidance is three times) to reset it, then scan again.

The Home Assistant integration can also list, scan, and bind devices, but those controls are behind a danger-zone lock because a mistake can unpair a whole show. For the first setup, the official app is the safer path.

## Finding the hub's address

Home Assistant needs a host it can reach on **TCP port 8087**. That can be an IPv4 address or a hostname.

How you look the address up depends on your network, not on any particular router brand. Common options:

- The client list or DHCP leases page in your router
- A network scanner on a computer or phone that is already on the same network
- The official app, if it shows the hub's address or a hub ID you can match to a DHCP lease (the app stores a saved address after setup)

The 2024 V2 hub can be on **Ethernet, Wi-Fi, or both**. Use whichever connection is actually up. If both are connected, pick the address you can reach from the Home Assistant host and, if you can, give that interface a **DHCP reservation** in your router so the address does not change. A reservation is convenient, not mandatory, if you already have a stable hostname.

The Home Assistant host and the hub typically share a LAN or VLAN. If they do not, allow TCP 8087 from Home Assistant to the hub. You do not need to expose 8087 to the internet.

## Closing the official app before Home Assistant connects

The hub accepts **only one TCP client at a time**. Home Assistant opens a short session and then disconnects, about every 30 seconds.

Before you add the integration, and whenever the official app and Home Assistant seem to fight:

1. Fully close the Orchestra of Lights app (do not leave it sitting in the background).
2. Wait a couple of seconds.
3. Let Home Assistant connect.

If you need the official app again, that is fine — wait for Home Assistant's current session to drop, or reload later. If port 8087 stops accepting connections entirely (the hub still pings, but nothing can connect), power-cycle the hub.

## Themes, effects, and songs

These names are what the official app's pickers use, and what the integration shows.

**Preset shows:** Christmas LightShow, Rainbow Wave, Frozen Fire, Multichange, Colour Frenzy.

**Effect styles:** Steady, Glimmer, Sparkle, Starry Night, Lightshow. The four main preset shows (all except Multichange) are always sent with Lightshow, matching the app.

**Single colors, holidays, and color combinations** are the remaining official themes (pure and warm whites, a full color set, Valentine's Day through Thanksgiving, and combinations such as Red & Green). The complete table is in [protocol.md](protocol.md).

**Built-in songs** (app numbers 1–12):

1. Jingle Bells (Instrumental) — confirmed by ear
2. Classic Christmas Medley — confirmed; opens with Joy to the World
3. Bell Carol — confirmed; this is Carol of the Bells
4. Dance of the Sugar Plum Fairy — confirmed by ear
5. Deck the Halls — confirmed by ear
6. Religious Medley — confirmed; opens with Away in a Manger
7. Jingle Bells (Vocal)
8. Feliz Navidad
9. Jolly Old St. Nicholas
10. Magic Sleigh Ride
11. Santa's Gonna Swing Tonight
12. Have Yourself a Merry Little Christmas

### Which songs will my setup play?

Songs 7–12 need two things: a **2024–2025 or Operation 2 hub**, and an **Operation 2 speaker or projector** (the Universal Virtuoso Speaker, or the Merry Moves Spotlight Set). Previous-generation speakers and projectors play only the original six songs; during songs 7–12 they stay silent and older lights glow warm white.

| Your hardware | Songs you will hear |
|---------------|---------------------|
| 2018 Tower hub, or 2023 Ethernet hub (firmware 5.5–5.6) | Songs 1–6 only |
| 2024–2025 or Operation 2 hub, with only a first-generation Lightshow Box, Speaker, or Projection Set | Songs 1–6. The hub can send 7–12, but those speakers are silent |
| 2024–2025 or Operation 2 hub, with an Operation 2 Virtuoso or Merry Moves set | All 12 |
| A mix of Operation 2 and original speakers/projectors on a 2024–2025 or Operation 2 hub | All 12 play on the Operation 2 items. Original speakers and projectors are silent on 7–12, and older lights glow warm white |

The official app hides songs 7–12 unless an Operation 2 speaker or projector is paired. The Home Assistant integration does the same, and also hides them on a 2023 or Tower hub. There is a **Show all 12 songs** option if you want them listed anyway; it cannot enable them on an older hub. Playing a built-in song can turn the lights on; pausing the music does not turn them off. The hub has a resume frame but no stop frame (the app's stop is pause); resume after pause was confirmed by ear.

## Bluetooth: your own audio

The speakers can play **your own music over Bluetooth from a phone**, separately from the hub's built-in tracks. Pair the speaker in the phone's Bluetooth settings, then play audio from any app on the phone.

That path does not go through the hub, so Home Assistant cannot start, stop, or change that playlist. The integration's speaker entity only controls the **built-in** show songs, volume, and loop/random mode. There is also a Bluetooth-audio switch that follows the official app's Bluetooth on/off command for the show hardware.


## Lightshow Box outlets

You can plug ordinary (non-smart) lights into the Lightshow Box and they will follow the show: steady when the show is on, off when the show is off, and flashing with the music. Keep each outlet within **1.25 A**, the rating marked on the four side outlets. All six outlets on the box (the four rated ones and the two corner outlets) behave this way. You cannot switch one outlet independently of the others from the app or from Home Assistant.

## Controlling sets separately

The hub sends every command to every paired light at once. Neither the official app nor the hub can address a single set, so different colours on different sets are not possible with one hub. Two practical options:

- **A smart plug per set.** Home Assistant can switch each set's power on or off on its own (integration 0.4.0, **Light sets on smart plugs** option). Colour and theme stay the same on every powered set.
- **A second hub.** Each hub drives the lights paired to it. Moving a set means unpairing it from one hub and pairing it to the other. Never run Reset All Lights on a two-hub site: it can reset lights paired to either hub.

A smart plug on the hub's own power adapter also lets Home Assistant restart a hub that stopped answering (the optional hub watchdog).

## Holidays, other lights and Siri (Home Assistant 0.5.0 and later)

With the Home Assistant integration you can also:

- Put a holiday theme on the display and on Hue or WLED lights in one step (**Apply theme**), or let a scheduled show pick today's holiday by itself (**Auto holiday theme**).
- Make Hue or WLED lights pulse in time with the built-in songs (**Sync other lights to music**). It follows each song's tempo; the hub does not report the exact beat.
- Run a countdown to Christmas morning, New Year or any time you pick.
- Set quiet hours, during which songs will not start (lights still work).
- Say "Hey Siri, turn on Party Mode" (or Start Light Show, Movie Night, Holiday Theme, Random Frenzy, Christmas Frenzy, Stop Show) once the example scripts are shared with Apple Home. The recommended everyday set in the Home app is seven tiles: the light, the speaker, Shuffle, Bluetooth audio, the hub timer, Sync other lights to music, and the **OOL Shows** picker. Open **OOL Shows** and pick **Random Frenzy** or **Christmas Frenzy** (Christmas colours only, defaults to a hop every 0.25 s); turning the tile off (or picking another show) stops it.
- Drive the display's colour from xLights or Falcon Player as a single RGB prop. The whole display changes together and only a few times a second.

The official app cannot connect while Home Assistant is running a show, a countdown, or an xLights session; it can again a few seconds after it ends.

## Reset and re-pair

If a device will not join, or you need to start the show over:

- In the official app, use **Reset All Lights** only when you mean it. It can unpair every light and speaker. The app is then supposed to scan and bind them again, with the items powered and close to the hub.
- The official FAQ also describes a **reset button on the bottom of the hub**. Holding it for several seconds resets the hub itself (network and password included). You will need to run first-time setup again.
- Individual accessories that were bound to another hub may need the unplug/replug cycle described above, then a new scan.

The Home Assistant "Reset all lights" and "Scan and bind all" actions send the same kind of commands, behind a confirm switch. Prefer the official app unless you already know those tools.

## Firmware updates and internet access

If you want this local integration to keep working as tested against firmware 5.8.3:

- **Be cautious about official firmware updates.** An update can change the local protocol. This project's clients never send a firmware-update command, but the official app or the hub's cloud connection still can, if the hub can reach the update server.
- **Blocking the hub's internet access is optional.** Local power, themes, color, music, playlist, timer, and the device list do not need a WAN connection. If you isolate the hub, the official app's remote (off-home) features will stop; control from the same local network and from Home Assistant should continue.

You can isolate the hub with whatever you already use: a per-device firewall rule, parental controls, or a DNS sinkhole. There is no requirement for a particular router brand or VLAN layout. Details and the cloud host names are in [network-and-cloud.md](network-and-cloud.md).

Then go on to [home-assistant.md](home-assistant.md) to install the integration.

## Official links

These are Gemmy's own pages and public regulatory filings. They were checked as live in December 2026 (fccid.io is known to block some automated clients but the filings are public, not missing).

| What | Link |
|------|------|
| Product site | [orchestraoflights.com](https://orchestraoflights.com/) |
| Product list | [Products](https://orchestraoflights.com/products/) |
| Official FAQ | [FAQs](https://orchestraoflights.com/faqs/) |
| Setup resources (including official quick-start material) | [Setup resources](https://orchestraoflights.com/setup-resources/) |
| App information | [Free app](https://orchestraoflights.com/free-app/) |
| Gemmy | [gemmy.com](https://www.gemmy.com/) and [contact](https://www.gemmy.com/contact/) |
| Gemmy help center | [Orchestra of Lights help](https://gemmy.kb.help/orchestra-of-lights/), [setup resources](https://gemmy.kb.help/orchestra-of-lights-setup-resources/), [overview video](https://gemmy.kb.help/orchestra-of-lights-video/) |
| iOS app | [App Store](https://apps.apple.com/us/app/orchestra-of-lights/id1432527373) |
| Android app | [Google Play](https://play.google.com/store/apps/details?id=com.gemmy.orchestraoflights) |
| FCC, 2024 hub (user-manual exhibit is on this filing) | [GPO883047B](https://fccid.io/GPO883047B) |
| FCC, light strings | [GPO113687](https://fccid.io/GPO113687) |
| FCC, projection | [GPO883104B](https://fccid.io/GPO883104B) |
| FCC, speaker / light-show box | [GPO883103B](https://fccid.io/GPO883103B) |

Do not copy those manuals or PDFs into this repository. They remain Gemmy's copyrighted materials.
