<cursor_untrusted_data_1337 source="CallDynamicTool">

# Roadmap

## Open items (research)

- Capture the 2.4 GHz show link (data rate, CRC, address width, bind and beat packets). Parked; see [radio-plan.md](radio-plan.md).
- Per-outlet control of the Lightshow Box would need an RF capture; the box has separate channels but no known per-outlet command. See [hardware.md](hardware.md).
- Confirm the hub's P1 header pinout with a continuity check.
- Map songs 7–12 by ear on an Operation 2 speaker (ids 0–5 and gen-1 silence on 6–11 are already confirmed).
- Wi-Fi-only mode still needs physical access to the hub. Clean back-to-back sessions did not lock the hub up even with no gap (100 of 100, 2026-12-06), and the lock-up was reproduced on 2026-12-06: one idle connection plus a second client retrying kills the hub's TCP server until a power cycle (findings log). Integration 0.7.0 closes or keeps busy every session, backs off 5 s and more after a refused or unanswered connect, and raises a Repair; Random Frenzy ships in the same release. Power-outage persistence with the lights on is done: the 2024 V2 hub kept its show, brightness, volume, shuffle, timer, playlist, and pairings across a ~2-minute unplug on 2026-12-06 (see the findings log). The lights-off case was not tested.
- End-of-track playlist advance was not observed in short captures.
- Purpose of `a6 08` (iOS sends it on connect; one live test showed no reply and no change; always blocked here).
- Optional: a read-only UI for the full paired-device table beyond the count and attributes already exposed.
- Event-based arrival automations need a presence source; they are out of scope for this integration alone.

`scan_and_bind_all` is implemented in 0.3.0 and covered by offline fake-hub tests. It has not been run against a live hub in this snapshot.

## Path to the HACS / Home Assistant catalog

This repository is arranged as a single HACS integration (`custom_components/ool/` at the repo root) with `hacs.json`, a complete `manifest.json`, hassfest and HACS GitHub Actions, offline tests, issue templates, and in-repo brand images.

What remains before a default-catalog submission:

1. **Make the repository public** (it starts private). Re-read every file for leftover personal data first. See the review notes at the bottom of this page.
2. **Add GitHub topics and a short description** on the repository settings page (for example `home-assistant`, `hacs`, `orchestra-of-lights`, `gemmy`).
3. **Get `hassfest` and `hacs/action` green** on the default branch, with no ignored checks.
4. **Publish a full GitHub release** (a tag alone is not enough) after those actions pass.
5. **Brand icons.** Starting with Home Assistant 2026.3, custom integrations ship icons in `custom_components/<domain>/brand/` (`icon.png`, optional `logo.png` and `@2x` variants). The brands repository no longer takes new custom-integration icons. This repo already has original placeholder artwork there — not Gemmy's trademark. Replace it with stronger original art if you want, but do not copy the official app icon. If the integration is later contributed to Home Assistant Core, remove the local `brand/` folder and add images under the Core brands repository instead. Note that the HACS dashboard may still show a placeholder even when the HA UI shows the local icon; that is a known HACS issue, with a fix expected in the Marketplace work shipping around Home Assistant 2026.11.
6. **Submit a PR to [hacs/default](https://github.com/hacs/default)** adding `crazyp83/ool-reverse-engineering` alphabetically under `integration`. Only the owner or a major contributor should open that PR, from a personal fork, with the template filled in and links to the release and to passing Actions runs. The repository must be public, have issues enabled, a description, and topics.

### Domain name

The integration domain is **`ool`**. That is short and easy to type, but it is a naming risk: it is cryptic for people who do not know the product, and it might collide with an unrelated future Core integration or be rejected as too generic. A name such as **`gemmy_ool`** or **`orchestra_of_lights`** would be clearer in the catalog. **This repository does not rename the domain**; doing so later would be a breaking change for existing config entries. Check the Core domain list before a HACS default submission, and decide whether to rename before anyone depends on `ool`.

## Path to Home Assistant Core (much higher bar)

A Core inclusion is a different project, not the next HACS step:

- Split the protocol into a **separate PyPI library** with its own versioning and tests, and depend on it from the integration (`requirements` in the manifest).
- Full **pytest** coverage using Home Assistant test fixtures (config-flow tests, entity tests, regression tests), not only the stand-alone fake-hub scripts in `tests/`.
- Climb the **integration quality scale** (appropriate `quality_scale`, diagnostics, entity categories, translations, and so on).
- Pass a **Core review**.
- **Dangerous services** (reset, bind, unbind, password, Wi-Fi) would probably have to be removed or reduced to a documented developer tool; a Core integration is unlikely to ship commands that can unpair a whole show.

## Review before making the repository public

Before you flip the repo to public, walk through:

- No hub password, password hex, Home Assistant tokens, HomeKit setup codes, or Wi-Fi passwords.
- No packet captures or firmware `.bin` / app source.
- LAN IPs, MACs, and personal infrastructure names should already be placeholders. Group id examples use the clearly fake value `12 34`.
- Brand icons are original and not Gemmy's logo.
- This disclaimer and the licenses are still present.


</cursor_untrusted_data_1337>