# Hub versions — every Orchestra of Lights hub generation compared

Research date: 2026-12-06. This page compares the Gemmy Orchestra of Lights hub generations using public FCC filings, public app builds, the public update CDN, and static analysis of firmware images taken from those app builds. No firmware, manual text, or photos are included in this repository.

Labels: **[C]** confirmed (source named) · **[I]** inferred · **[U]** unknown / not found. The "reference hub" is the Ethernet ESP32 hub used for the live tests in this project. Its label was photographed on 2026-12-06 and reads **FCC ID GPO883047B, model 883047** [C]. Firmware images were obtained from public app builds and from the app's public update URL with plain HTTP requests; nothing in this analysis was sent to a hub.

---------------------------------------------------------------------

## 0. The short version

There are **three hub grants and four hub "generations" on the shelf**:

| Name used here | FCC ID | Model | Year | Main chip | Firmware line |
|---|---|---|---|---|---|
| Gen 1 "Tower" | GPO114357 | 114357 (item 1041156) | 2018 | Realtek RTL8195A-family Wi-Fi SoC module (RTL8711AM) [C] | 3.x (3.4.5 … 3.6.6) |
| Gen 2a "2023 hub" | GPO883047 | 883047 | filed 2023-04-14 | Espressif ESP32-WROOM-32 [C] | 5.x (factory 5.1.7 sticker; OTA 5.5.4 → 5.6.3 in 2023) |
| Gen 2b "2024 V2 hub" | GPO883047B | 883047 (same marketed model) | filed 2024-05-21 | ESP-WROOM-32D [C] | 5.x (5.7.2 Jan 2025, 5.8.3 Jun 2025) |
| "Op.2 hub" | none found | 881995 (item 8251727) | 2026 | not published | not published |

Most important differences:
1. **Gen 1 is a different computer.** Realtek Ameba RTL8195A firmware (Realtek SDK, own images) vs ESP32 ESP-IDF firmware. Nothing in this project's ESP32 firmware/RF analysis applies to Gen 1 [C: images].
2. **The ESP32 hubs share hardware lineage but their firmware was rebuilt between 5.6.3 (Dec 2023) and 5.7.2 (Jan 2025)**: old ESP-IDF tree → ESP-IDF v5.3.1 `ool_gen2`; NimBLE → Bluedroid; log text removed; local HTTP update from the phone → HTTPS update from a CDN; legacy AWS endpoint → ATS endpoint; frame handler restructured [C: image strings/disassembly].
3. **The 12-slot playlist (`aa 06`) does not exist in the 2023 firmware line (≤ 5.6.3)**; the app only uses it when radio-version ≥ 3 and the hub version string sorts after "5.7.2" [C: app code + 5.6.3 disassembly]. Integration **0.3.4** follows that rule and falls back to the 6-slot frame otherwise.
4. **Update channels differ per generation and per app era.** Today's app has exactly one update URL, serves only ESP32 hubs, and the file behind it is byte-identical to the 5.8.3 image bundled in app 4.3.x. Gen 1 can no longer be updated from the current app [C: app code, download].
5. **"Hub version 2" firmware = the 5.8.3 image the reference hub runs.** There is no separate, newer Op.2-hub image on the CDN or in any app build [C for the URL/app set tried; I for "Op.2 hub runs the same lineage"].


### Official Op. 2 statements (marketing and app notes)

Paraphrased only; sources are the [App Store version history](https://apps.apple.com/us/app/orchestra-of-lights/id1432527373) (3.1.8 on 2025-08-29 and 3.1.9 on 2026-08-26), [orchestraoflights.com](https://orchestraoflights.com/) (products, FAQ, and the Op.2 quick-start guide), and Gemmy's Op. 2 press release (PR Newswire, 2026-10-23).

- Songs 7–12 need **both** a capable hub and a capable speaker. The official notes allow an **Op. 2 hub or a 2024–2025 hub** (the reference unit, GPO883047B, is in the latter group) **and** an Op. 2 speaker item [C: App Store 3.1.9; same point in the press release].
- The named Op. 2 speaker items are the **Universal Virtuoso Speaker** (six plug-in ports; the Op. 2 successor to the Lightshow Box) and the **Illuminations Merry Moves Spotlight Set** (FCC ID GPO882350) [C: App Store 3.1.9, product pages, GPO882350 grant].
- During the six new songs, previous-generation lights are described as glowing warm / complementary white [C: App Store 3.1.9]. That matches the integration's song gate: a first-generation Lightshow Box stays on songs 1–6.
- The press release says the Op. 2 hub can control up to **60 items** and that the line is sold at Lowe's [C: PR Newswire 2026-10-23]. The same 60-item figure appears in Gemmy's FAQ for current hubs.
- 2026 items called out in the official materials include the Curtain Light (12 animated scenes), Starburst, Christmas Bulb blow mold, a 6-ft Christmas Tree, a Spheres set, C9, icicle and rope strings, and Snowflake, Candy Cane, and Arch pathway markers [C: Op.2 QSG model table; press release].
- App Store 3.1.8 (2025-08-29) lists 2025 hub enhancements: faster scanning, and faster binding and super-reset. It also says 2024-and-newer hubs can receive an over-the-air update to those enhancements. 3.1.9 (2026-08-26) is the Op. 2 app release [C: App Store version history].

### No public teardown of the Op. 2 hub (881995)

A search on 2026-12-06 found **no internal photos, board shots, or chip identifications** for model **881995**. Details and sources are in §10. Official marketing photos show only the closed case: a white top marked "Op.2", gold sides, Ethernet, a 5 V barrel jack, a reset button, an external antenna, and two status LEDs [C: orchestraoflights.com product photo `881995_LowesOOLOp2Hub`].

---------------------------------------------------------------------

## 1. Hub identification and FCC grants

Source for the list of grants: https://fccid.io/GPO (53 GPO IDs, fetched 2026-12-06). Hub grants are exactly three: **GPO114357, GPO883047, GPO883047B** [C]. No grant exists for model **881995** (Op.2 hub) [C: not in list]; the Op.2 QSG photo shows a white hub with an external antenna [C: QSG image] so reuse of the 883047B grant is likely [I].

| Item | Gen 1 Tower | Gen 2a 2023 | Gen 2b 2024 V2 | Op.2 hub |
|---|---|---|---|---|
| FCC ID | GPO114357 [C] | GPO883047 [C] | GPO883047B [C] | none found [C] |
| Grant date | 2018-07-02 [C] | 2023-04-14 [C] | 2024-05-21 [C] | – |
| Marketed model / item | 114357 / 1041156 [C: 2018 QSG] | 883047 / Lowe's 5014124659 [C] | 883047 (same marketed number) [C]; the reference unit's label is GPO883047B / 883047 [C: 2026-12-06 photo] | 881995 / 8251727 [C: Op.2 QSG] |
| Colour | – | black [C: FCC / retail photos] | black | white [C: QSG photo] |
| PCB silk | not read | SM-883047_V11, sticker "HUB 8M 5.1.7 003" [C: GPO883047 int. photos] | ECB83047 [C: GPO883047B int. photos] | unknown |
| Test lab | – | Shenzhen STS, report STS2302053 [C] | Shenzhen STS, STS2403106W01/02/03 [C] | – |
| FCC equipment class | DXT "Low Power Transceiver, Rx verified", 2420–2465 MHz [C] | composite: DSS (Wi-Fi) + BLE + SRD [C] | DXX transmitter + DTS (Wi-Fi) + DTS (BLE) [C] | – |

Note on the Rx/Tx classes: DXT vs DXX is a certification label. The 5.8.3 firmware does have a receive path (it accepts RX packets such as ACK/ID announce) [C: see firmware.md], so DXX does not mean "cannot receive" [I].

Unaccounted: Gemmy's Op.2 quick-start guide says binding works with hubs from 2021 on [C]. No 2021 hub grant exists (FCC shows 2018, 2023, 2024) [C]. A 2021 re-issue under the Tower FCC ID, or marketing counting 2023 as "2021", are both possible [U].

---------------------------------------------------------------------

## 2. Hardware side by side

| Item | Gen 1 Tower | Gen 2a 2023 | Gen 2b 2024 V2 | Op.2 hub |
|---|---|---|---|---|
| Main SoC / module | Realtek RTL8711AM module `AM87M03_1V0` / `ITM1100-B 1625` (Ameba RTL8195A family) [C: GPO114357 int. photos; firmware strings `RTL8195A`, `D:\_RTK\Ameba_Project`] | ESP32-WROOM-32 (non-D), shield marking readable [C: GPO883047 int. photo p.2] | ESP-WROOM-32D [C: GPO883047B int. photos] | unknown |
| Wi-Fi | 802.11 b/g/n 2.4 GHz; ch 12/13 disabled by declaration letter; peak conducted 0.092 W [C] | 802.11 b/g/n, conducted 0.0438 W [C: grant] | 802.11 b/g/n20, 2412–2462, grant 0.02366 W conducted; PCB antenna −1.2 dBi [C] | 2.4 GHz, WEP/WPA/WPA2 per QSG [C]; no WPA3/5 GHz claim |
| Bluetooth LE | none in grant [C] | BLE in grant [C] | BLE 1M PHY, 2402–2480, 0.00199 W [C] | unknown |
| BLE used for | – | Wi-Fi provisioning (firmware strings "BLE Wifi SSID/PWD", NimBLE host, 5.5.x–5.6.x) [C: image strings] | same family (Bluedroid host in 5.7.x+) [C: strings] | unknown |
| Ethernet | none ("Wi-Fi only", Lowe's page + manual) [C] | yes, HanRun HR911103A [C]; PHY RTL8201F strings in firmware [C] | yes, HanRun HR911103C + RTL8201F @25 MHz [C] | "choose Hub type: Ethernet or Wi-Fi" in app [C: QSG] |
| Proprietary 2.4 GHz radio | yellow SPI module, red-boxed "RF Module", own antenna; ZXH11-family inferred [C: photo / I: family] | on-board; QFN in matching network + SOP-16; external right-angle SMA rubber-duck via U.FL [C: photos] | on-board; `8206L` QFN in the antenna path, unmarked SOP-16, 24C02; SMA-reverse 3 dBi [C: photos + report] | external antenna in QSG photo [C]; chip unknown |
| SRD channels | 2420–2465 MHz (grant range; 3 channels family) [C range / I channels] | grant 2420–2465 [C] | exactly 3: 2420, 2443, 2465 MHz, GFSK, non-hopping [C: report W03] | unknown |
| Hub radio version byte (`a6 02` 4th byte) | absent/0 → app treats as "old" [I: no `24g_ver` in Gen 1 reply path, app code] | 5.6.3 firmware tracks "New Hub OOL 2.4g" vs "old Hub OOL 2.4g" and "2.4G Ver:(%d)" [C: strings] | 4 on the reference hub (5.8.3) [C: live] | unknown |
| Antenna notes | internal Wi-Fi; no external antenna; community antenna mod does not work [C: video] | removable external SRD antenna; mod video needs an adapter [C: video] | removable external SRD antenna; direct fit for amplifier cable [C: video] | external [C] |
| Power supply | 5 V 1 A [C: manual] | 5 V 1000 mA / 5 W, in 100–240 V [C: manual] | RICO RKP-UL0501000IP20-1F, 5 V 1 A [C: test report] | unknown |
| Indoor/outdoor | indoor [C] | indoor only [C: manual] | indoor [C] | indoor [C: QSG/FAQ] |
| Range hub→lights | – | ≤ 45 ft [C: 2023 manual] | "longer range" marketing for 2024 [C: FAQ "what's new"] | ≤ 60 ft recommended [C: QSG] |
| Physical controls | reset button [C: manual] | button (reset, hold 3 s) [C: manual]; blue LED steady = connected [C] | reset button — "bottom" (2024 FAQ) vs "back" (2026 FAQ) [C: FAQ text, conflicting] | blue LED [C] |
| Debug header | not documented [U] | small unlabeled header [C] | 5-pin P1, no silk; likely UART0 115200 [I: firmware] | unknown |
| Flash / security | unknown [U] | sticker "8M" (flash size, inferred) [I] | no flash encryption/secure boot in 5.8.3 image (`secure_version` 0, plaintext) [C: image] | unknown |

---------------------------------------------------------------------

## 3. Firmware lines

### 3.1 Images analysed (extracted from public app builds; not redistributed here)

Gen 1 (Realtek Ameba; `ota.bin` / `oldota.bin` inside old apps):

(SHA-256 values for the images are listed in §3.4 so others can check they have the same files.)

| Version | Build date (in image) | App that bundled it | Size | Note |
|---|---|---|---|---|
| 3.4.5 | 2022-01-21 | 2.0.8 | 393 868 | OTA-image format (header: length + load address 0x10006000) |
| 3.5.7 | 2022-11-03 | 2.1.1 | 439 700 | same format. A reviewer blamed "3.5" for a bricked hub |
| 3.6.1 | 2022-12-08 | 2.1.3 | 440 776 | same |
| 3.6.3 | 2023-08-31 | 3.1.0 | 441 916 | same |
| 3.6.4 | 2023-09-21 | 3.1.2 / 3.1.3 | 441 648 | same |
| 3.6.5 | 2023-12-15 | 3.1.5 | 486 672 | **different packaging**: file begins with the Ameba boot-image signature (`99 99 96 96 3f cc 66 fc`), not the OTA header used by every other Gen-1 file [C]. Possibly a full-flash/boot image rather than an OTA image [I] |
| 3.6.6 | 2023-12-22 | 3.1.6 | 441 620 | OTA format again. This is the version named in the "Tower hubs bricked during update to 3.6.6" video (2025-10-03, now unavailable) |

Gen 2 (ESP32):

| Version | Build date | ESP-IDF tree | App | Size | Note |
|---|---|---|---|---|---|
| 5.5.4 | 2023-08-24 | `K:/OOL/ESP32_OOL_2024/esp-idf` (IDF 4.x, git f19e7ae4-dirty) | 3.1.0 | 1 032 032 | first ESP32 image shipped in an app |
| 5.5.5 | 2023-09-21 | same | 3.1.2 | 1 031 920 | |
| 5.6.0 | 2023-11-21 | same | 3.1.3 | 1 033 152 | |
| 5.6.3 | 2023-12-18 | same | 3.1.5 / 3.1.6 | 1 032 352 | last of the 2023 line; reports `v5.6.3` |
| 5.7.2 | 2025-01-04 | `/IDF/examples/ool_gen2`, ESP-IDF v5.3.1-638-ga0f798cfc4-dirty | 3.9.8 | 1 564 928 | rebuilt firmware; no 12-slot per app gate |
| 5.8.3 | 2025-06-25 | same as 5.7.2 | 4.3.6, 4.3.7, and the live CDN file (2026-12-06) | 1 568 064 | newest available; reference hub runs it |

No images for 3.7.6 (Sep 2024; its APK bundles no hub image) and nothing in between 5.6.3 and 5.7.2 [C]. Hub update versions in app resources match the bundled images (3.1.6 resources: Gen-1 target 03.06.06, ESP32 target 05.06.03) [C].

### 3.2 What changed, ESP32 5.6.3 → 5.7.2 → 5.8.3 [C unless marked]

| Area | 5.5.x–5.6.3 (2023) | 5.7.2 (Jan 2025) | 5.8.3 (Jun 2025) |
|---|---|---|---|
| ESP-IDF | 4.x tree, 1.0 MB | v5.3.1, 1.56 MB | same as 5.7.2 |
| Logging | verbose `[%s] …` text (≈250 strings: bind, scan, password, alarm, BLE, STC light check …) | stripped | stripped |
| BLE stack | NimBLE (BLE Wi-Fi SSID/PWD provisioning) | Bluedroid (GATT strings ×189) | same |
| Update path | hub fetches from the phone: strings `ota_ip`, `ota_port`, `ota_bin_name`, `ota_url`; app serves `ota.bin` over HTTP and sends `a6 0b` (new-hub frame: `00 a6 0b <ip-len> <name-len> "RP" <ip> <file> 00`) | HTTPS via `esp_https_ota`; app sends `a6 bb` + URL | same |
| AWS IoT endpoint | non-ATS `a9bt9m72hzndo.iot.us-east-2.amazonaws.com` | ATS `a9bt9m72hzndo-ats…` + embedded GoDaddy/DigiCert roots | same |
| `aa` command handler | sub-types 1, 2, 3, 5, `e0` timer, `e1` clock; unknown type → "Command 0xaa Error" [C: disassembly 0x400dd0cc] | restructured: length-prefixed frames processed in a loop (several frames per TCP read) | same; live: `aa 06` accepted |
| 12-slot playlist (`aa 06`) | **absent** [C: dispatcher has no case 6] | not isolated; app gate says no (`> "5.7.2"`) [I] | present [C live] |
| Extra tasks | `TestLine` task, ping check task, SNTP 60-min check, "STC" light-state check | n/a (names stripped) | n/a |
| Password set | "Set Password Error, lenght less than 6" ([sic]; min 6 chars on set) | not checked | not checked |
| Code size | – | 5.8.3 is +2.4 KB of code vs 5.7.2 overall; the app-code region is almost the same size (18 221 vs 18 216 disassembly lines); no new strings; the DRAM growth is Wi-Fi PHY-library layout [C] | – |

The 5.7.2 → 5.8.3 delta is small: no new strings, no new opcodes visible at string level; a function-level diff needs a decompiled 5.7.2 (not done) [U].

Unchanged across all ESP32 images [C]: SPI bit-bang to the RF module, 10-byte payloads, RF opcodes (ACK `EF`, `F0` ID announce, `F1` pair, `F9` unpair, `FB` BT flag …), `$aws/things/<mac>/{cmd/hub,cmd/app,request,pw,name,rssi,state,heartbeat,devicelist}` topic set, NTP pool servers `0/1.us.pool.ntp.org`.

### 3.3 Gen 1 Tower firmware (3.6.6 reading) [C: strings]

- Realtek SDK build, trees `Z:\OOL_2022_2`, `D:\_RTK\Ameba_Project`; no BLE.
- Same cloud shape: `$aws/things/<mac>/cmd/hub`, fields `hub_cmd hub_pw hub_scandevicelist hub_name hub_rssi hub_superreset hub_ver hub_ip hub_state hub_unbindall`; **legacy non-ATS AWS endpoint**.
- Also tracks timezone, playlist (`playlist_length`, `playlist_index`, `flag_playlistSet`, `playStatus`), unbind with device live-check.
- Updates by plain HTTP GET from the phone (`update_ota_http_connect_server`, `http_update_ota`, "OTA redirect host/port/resource", checksum verify).
- Whether Gen 1 listens on TCP 8087 with the same opcode set: **not verified** — the strings carry cloud topic names only; port/opcode disassembly not done [U].

### 3.4 SHA-256 of the analysed images

```
e19a3b1396bd5b3dc7697d2b53035201be75cb6d784a93a0e41b17ba858e4137  esp32_v5.5.4_app3.1.0.bin
cb2ac392416a950a2169c863c46f70906403244a4c7d0881efcd617e2fd36b83  esp32_v5.5.5_app3.1.2.bin
ff514b58e31ce7c30a7ffda6ce6d612bb3dbcedcb2edad796a963f330e2912c0  esp32_v5.6.0_app3.1.3.bin
d53f898ed05c93c4bd8facfa17997f29ff4bff0381ec0032716db29e7ca550e4  esp32_v5.6.3_app3.1.5.bin
de264cb9ca4dc3a7da720d582545ecb64655c75d4b3334bba7c449f64de30415  esp32_v5.7.2_app3.9.8.bin
e27df0206765392a10b310e3ee13818c63d534c2a199847b5ae66ea21511b78a  esp32_v5.8.3_cdn_and_app4.3.x.bin
7419eca38051ffc18f9352b66668f5345a118010eeedb378d80b97cf5dc0ad55  rtl8195_v3.4.5_app2.0.8.bin
3734278b9745fb7e80a069745ac5b18669173a9ceafe3dae0a36c543b8ecfabb  rtl8195_v3.5.7_app2.1.1.bin
fe6f4ac946c241dab3e08dd661aacd5eb7c36ba01f541564c867f84acc8e7882  rtl8195_v3.6.1_app2.1.3.bin
fe9df07f4f13ff4882c8945b68e65b4d9bfd32de0d136505745f63f385a31914  rtl8195_v3.6.3_app3.1.0.bin
b68de030c15059b42285deed1b8e502bce9e6203faaf4f8b69526465af09271b  rtl8195_v3.6.4_app3.1.2.bin
c50b45a1cc0d224125537c3ccea8b0fb55c8e6802a2252eb1f0fcbb32ddf41bf  rtl8195_v3.6.5_app3.1.5.bin
3a85bcef9a1cc16f224cb3965aeed7ba6b6e24d6dff9020189bda4850dd2febc  rtl8195_v3.6.6_app3.1.6.bin
```

---------------------------------------------------------------------

## 4. Update channels per hub and app era

| App era | How the hub is updated | Hubs served | Evidence |
|---|---|---|---|
| 2.0.x – 2.1.x (2021–22) | app bundles `ota.bin` (Gen-1 image, ~0.4 MB) | Gen 1 only | APK contents [C] |
| 3.1.0 – 3.1.6 (2023) | app bundles `ota.bin` (ESP32) and `oldota.bin` (Gen 1); NanoHTTPD server on the phone serves the right one; hub told by `a6 0b` (hub version hex > 03.02.02) or `a6 04` (older), payload "RP"+phone IP+filename; ESP32 chosen when version > 05.00.00 | Gen 1 + Gen 2a | `TitleBar.java`, `HttpSever.java`, `OOLUtils.isESP32OOL` in 3.1.6 [C] |
| 3.7.6 (Sep 2024) | no hub image in the APK | – | APK contents [C] |
| 3.9.8 | bundles ESP32 `ota.bin` = 5.7.2; no `oldota.bin` | ESP32 hubs | APK + image [C] |
| 4.3.6 / 4.3.7 (2026) | bundles 5.8.3 (unused path) and updates over HTTPS from **`https://cdndraw.echo-xm.com/ool_ota.bin`** (frame `a6 bb`) | ESP32 hubs only | decompiled app [C] |

Prompt logic in 4.3.x: the update dialog shows only if `24g_ver ≥ 3` ("new_version") **and** version string < "5.8.3" **and** not already offered today. A Gen-1 hub (version "3.x", radio byte 0) is never prompted and the app has no Gen-1 image any more [C: `HomeActivity`]. iOS 3.1.8 release notes: the notes say 2024-and-newer hubs can now receive over-the-air updates for the 2025 hub enhancements [C: App Store] — i.e. 2024 hubs were meant to move from 5.6.x to 5.7.x+.

Only **one** update URL exists. There are no per-hub or per-model channels in the app [C]. Public CDN probe (plain GET/HEAD, ≥1.5 s apart, 2026-12-06):

| URL | Result |
|---|---|
| `https://cdndraw.echo-xm.com/ool_ota.bin` | **200**, 1 568 064 bytes, Aliyun OSS, ETag/MD5 `23c141ac77daa7ff298c764b9422c496`, Last-Modified 2026-03-03; SHA-256 `e27df020…b78a` = identical to the 5.8.3 image bundled in app 4.3.x [C] |
| `/` | 403 AccessDenied ("bucket does not belong to you"; no listing) [C] |
| `ool_ota_v2.bin`, `ool_ota2.bin`, `ool_ota_op2.bin`, `ool_ota_gen2.bin`, `ool_ota_gen1.bin`, `ool_ota_new.bin`, `ool_ota_old.bin`, `ool_ota_881995.bin`, `ool_ota_883047.bin`, `ool_ota_tower.bin`, `ool_ota_hub2.bin`, `ool_ota_3.bin`, `ool_ota_5.8.3.bin`, `ool_ota_5.9.0.bin`, `ool_ota.json`, `ota.json`, `version.json` | all 404 [C] |

Older APKs came from APKPure's version download endpoint (public). 3.7.6 and a second 3.9.8 download returned a web page instead; 3.9.8 was already on the box.

---------------------------------------------------------------------

## 5. App support and protocol surface

| Item | Gen 1 Tower | Gen 2a/2b ESP32 | Op.2 hub |
|---|---|---|---|
| App detection | `version` string starts with "3" → `gen1_hub` [C: `MyApp`] | other | – |
| Radio byte rule | `24g_ver == 0` → `old_version`; `≥3` → `new_version` [C] | 4 on 5.8.3 [C live] | – |
| Local TCP 8087 + UDP discovery | not verified on Gen 1 [U]; HomeLab-jay README claims "Gen 1 & Gen 2" with no test [C: README / I: claim] | yes [C live] | likely [I] |
| Cloud (AWS IoT MQTT, same topic set) | yes, legacy endpoint [C] | yes; ATS from 5.7.x [C] | likely [I] |
| Concurrency | manual: "up to 3 users" [C] | 2023 manual: up to 3; 2024+ FAQ: one device at a time; reference hub: one TCP client at a time [C] | one device at a time [C: FAQ] |
| Bind / scan (`a5`) | the Op.2 quick-start guide says binding is not available or needed on previous hub versions [C]; Gen-1 firmware nonetheless handles unbind [C: strings] | yes (`a5 ff/00/01/02/03`) [C] | yes |
| App min versions | Android 4.3+/iOS 9+ (2018) → Android 5.0+/iOS 12+ (current FAQ); iOS 3.1.9 needs iOS 13+ [C] | same | same |
| Op.2 songs 7–12 | not offered ("Op.2 hub or 2024-2025 hub required") [C] | needs 2024/2025 hub; hub itself is unaware of songs — plays any id 0–11 and echoes it [C live]; the app unlocks 7–12 when the device list holds an Op.2 speaker/projector id (32/45/46/47/53) [C: app] | works |
| 12-slot playlist | n/a (app: gen1 → no) | `aa 06` when radio ≥ 3 and version > "5.7.2" (string compare) [C] | yes |

Caveat found in the app: the version check is a **string compare** (`compareToIgnoreCase`). "5.10.0" would sort before "5.7.2" and be treated as old [C: code; hypothetical]. Gemmy's own version values are single digits so far.

Op.2 quick start guide statements [C]: Op.2 hub = model 881995, "works with 2024–2025 hubs", up to 60 items, Ethernet or Wi-Fi, hub icon states Connected / Pairing / Disconnected.

---------------------------------------------------------------------

## 6. Capacity, devices, features

| Item | Gen 1 Tower | Gen 2a 2023 | Gen 2b 2024 V2 | Op.2 hub |
|---|---|---|---|---|
| Items per hub | "approximately 20–25" (old store text) [C] | 60 (FAQ) [C] | 60 [C] | 60 [C: press release] |
| Daisy-chain | 216 W / 1.8 A (shared guidance) [C] | same | same | same |
| Light generations | all 2018+ items ("works with all items, Wi-Fi only") [C] | all, incl. Op.2 per FAQ | all | all ("previous generation fully compatible") |
| Playlist | Gen-1 firmware has playlist fields [C: strings]; app does not expose 12 slots | 6-slot only ≤5.6.3 [C] | 12-slot from > 5.7.2 [C] | 12-slot |
| Timer | hub timer exists in cloud/app; reliability complaints across all [C: reviews] | `aa e0` single daily timer [C] | same | same |
| Bluetooth audio toggle (`a6 0d`) | not verified [U] | present (strings "bluetooth turn on/off") [C] | present [C] | present |
| Outlet box (Lightshow Box) | works with the shared 2.4 GHz link [I] | same | same | same |
| Bluetooth pairing of hub itself | none (grant has no BLE) [C] | BLE only for setup provisioning [C strings] | same | unknown |

---------------------------------------------------------------------

## 7. Known issues by generation

| Issue | Gen | Evidence |
|---|---|---|
| Updates to 3.5 and 3.6.6 reported to brick Tower hubs ("will not reset"); video "Tower Hubs Bricked During Update to 3.6.6" (2025-10-03, now private/removed) | Gen 1 | App Store review text; video title [C: reported, not reproduced]. Observation: the 3.6.5 file in app 3.1.5 is packaged differently from every other Gen-1 image [C], which could explain a bad rollout [I] |
| After an app-driven update, hub must be re-paired to Wi-Fi | all in the 3.x era | Op.2 QSG screenshot [C] |
| New hub ships "not fully updated, can't connect to the internet"; needs Internet at first setup | Gen 2 | YouTube report, support reply [C: single report] |
| Hub weak for large yards; range mods (external amplifier) void warranty | Gen 2 | videos/reviews [C] |
| Only one client at a time; app holding the socket blocks others | Gen 2 | FAQ + live [C] |
| An idle connection plus a second client retrying locks the hub's TCP server until power-cycle (clean rapid reconnects do not) | Gen 2 (reference hub, 5.8.3) | live [C], 2026-12-06; other versions [U] |
| Timer fires at random times / ignores schedule; hub timer settings need redoing after power loss; some speakers don't restart on timer | all | App Store reviews 3.1.7–3.1.9 [C: reports] |
| Colours revert after minutes/hours (hub re-sync) | Gen 2 | reviews 2024-12, 2026-01 [C: reports] |
| "Can't pass the hub login screen" with correct password | 3.1.9 (iOS) | review 2026-12-02 [C: report] |
| Hub password: wrong password does not block commands; min length 6 when set (5.6.3) | Gen 2 | firmware [C] |
| Wi-Fi: no WPA3 / 5 GHz | all | QSG [C] |
| Reset button location documented inconsistently (bottom / back / on the device) | Gen 2 | 2023 / 2024 / 2026 text [C] |

---------------------------------------------------------------------

## 8. Our firmware vs the others — what we could and could not compare

Done: strings, version lines, build dates, ESP-IDF version, BLE stack, AWS endpoints, OTA path, text-level feature list, `aa`-handler dispatcher of 5.6.3 vs the known 5.8.3 handler list, code-size delta 5.7.2 → 5.8.3.

Not done / needs more: function-level diff of 5.7.2 vs 5.8.3 (needs a Ghidra pass of 5.7.2 — the flat disassembly drifts on literal pools); partition table (OTA images carry none; needs a flash dump of a live hub); RF driver diff between 5.6.3 and 5.8.3 (SPI pins/commands unchanged by string evidence only; not disassembled); Gen-1 opcode set and TCP port.

---------------------------------------------------------------------

## 9. Does our Home Assistant integration work?

| Hub | Verdict | Why |
|---|---|---|
| Gen 2b on **5.8.3** (reference hub, Ethernet, label GPO883047B) | **known** | live-tested end to end |
| Gen 2 on **5.7.2** | likely | same rebuilt firmware lineage. Since 0.3.4 the integration uses the 6-slot playlist frame, matching the app (`> "5.7.2"`) |
| Gen 2a on **5.5.x–5.6.3** (2023 hub not yet updated) | likely for power/colour/theme/music/timer/clock/status (`aa` 1,2,3,5,e0,e1 and `a6`/`a5`/`a0`/`a1` families exist in 5.6.3). Playlist editing uses the 6-slot frame from 0.3.4 | disassembly of 5.6.3; integration fix |
| **Op.2 hub 881995** | unknown, likely | no separate firmware image or internals; official notes treat it as able to play the new songs when an Op. 2 speaker is present |
| Gen 1 **Tower 3.x** | unknown / untested | different SoC; port/opcodes unverified. Since 0.3.4 the integration logs a warning and marks it untested if one is detected |

---------------------------------------------------------------------

## 10. Open unknowns

1. Op.2 hub (881995): FCC grant, board, chip, and the firmware version it ships with. A 2026-12-06 search found no grant and no teardown (see below).
2. The reference hub is GPO883047B / 883047 by its label [C]. Other units sold as 883047 may still be the 2023 non-B board; check the label.
3. GPO883047B user manual and GPO114357 user manual not downloaded (manual text of 883047B could differ in range/user limits).
4. Gen-1: TCP 8087 / opcode set / timer behaviour; whether `a6 02` carries a radio byte.
5. What exactly 5.7.2 → 5.8.3 changed (function diff); what shipped between 5.6.3 and 5.7.2 (no images).
6. Whether 3.6.5 is a mis-packaged OTA file and what a Gen-1 hub does when fed it; real cause of the 3.5/3.6.6 bricking.
7. Partition layout, secure-boot/flash-encryption bits on live hubs.
8. Meaning of the radio byte values (0, ≥3, 4) beyond the app's gating.
9. A 2021 hub, if it exists (Op.2 QSG "Hubs 2021 and newer").
10. Whether the iOS app uses a different update channel (not downloadable here).


### Op. 2 hub 881995 — teardown search (2026-12-06)

No internal photos or chip identifications were found. Sources checked:

| Source | Result |
|---|---|
| [fccid.io/GPO](https://fccid.io/GPO) (all 53 GPO grants, including 2025–2026) | Hub grants remain only GPO114357, GPO883047, and GPO883047B. No GPO881995, and no 2025–2026 grant titled as a hub. 2026 GPO filings found were GPO882350 (Merry Moves projector) and GPO888552 (Hollygram), plus GPO885452 (AppLights, 2025) |
| Direct queries for "881995" + FCC ID, and fcc.report | No matching grant. HomeLab-jay's README attributes model 881995 to GPO883047/B; that is unverified and is not a filing for 881995 |
| ISED Canada Radio Equipment List | The public search UI returned HTTP 503 on this date (Sunday maintenance window). No IC number for 881995 was found in earlier notes or in web search |
| YouTube (official help channel, range-mod / unboxing videos, queries for teardown / "inside the hub" / PCB / 881995) | Official setup videos and community range-mod videos of the **2023/2024** black hubs. No Op. 2 hub board shots. A video of opening a 2023/2024 hub to fit an antenna adapter is not a 881995 teardown |
| Reddit (r/ChristmasLights, r/homeassistant, r/esp32 and general queries) | No OOL hub teardown threads found |
| Lowe's | The 883047 black hub page (item 5014124659) is the 2024-era listing and was out of stock / no longer sold. No internals in that Q&A. A live page for item 8251727 (881995) was not retrieved in this pass |
| GitHub, Hackaday, Facebook, image-style queries ("Orchestra of Lights hub teardown", "inside", "PCB", "881995") | No board photos. Official site product shots only |
| Official marketing photos (`881995_LowesOOLOp2Hub` on orchestraoflights.com) | Closed-case pack shot only: white "Op.2" lid, gold sides, Ethernet, 5 V barrel, reset, external antenna, two LEDs. No chips visible |
| App / CDN firmware | iOS latest is **3.1.9** (2026-08-26); no 3.2.x build was listed. Android latest in public mirrors is **4.3.6 / 4.3.7**, whose bundled `ota.bin` and the live CDN file `https://cdndraw.echo-xm.com/ool_ota.bin` are both hub firmware **5.8.3**. No newer Op. 2-only image was found, so the 881995 firmware is still unknown |

---------------------------------------------------------------------

## 11. Sources

Project notes: [hardware.md](hardware.md), [firmware.md](firmware.md), [app.md](app.md), [protocol.md](protocol.md), [network-and-cloud.md](network-and-cloud.md).

Public: https://fccid.io/GPO , https://fccid.io/GPO883047B , FCC exhibits for GPO114357 / GPO883047 / GPO883047B; Gemmy FAQ https://orchestraoflights.com/faqs/ ; Op.2 quick-start guide on https://orchestraoflights.com/setup-resources/ ; Gemmy help center https://gemmy.kb.help/orchestra-of-lights/ ; App Store listing https://apps.apple.com/us/app/orchestra-of-lights/id1432527373 ; Op.2 press release (PR Newswire, 2026-10-23); APKPure version list https://apkpure.com/orchestra-of-lights/com.gemmy.orchestraoflights/versions ; HomeLab-jay/orchestra-of-lights-ha README; Rainbow Yoshi YouTube videos (range mod, hub issues).
