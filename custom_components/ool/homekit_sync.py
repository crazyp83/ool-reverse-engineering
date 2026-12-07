"""Keep a UI-configured HomeKit Bridge's include list in step with this integration's entities (0.5.0).

Option **Keep HomeKit bridge in sync** names a HomeKit Bridge (its title, for example
"Orchestra of Lights:21063", or its name "Orchestra of Lights"). On start-up and whenever entities
are added, removed or renamed, that bridge's `filter.include_entities` is rewritten to:

  * everyday entities of this integration (the light, speaker, Shuffle, Bluetooth audio,
    the hub timer, and Sync other lights to music), except the danger-zone switch and anything
    that could pair, unpair, reset or rewrite the hub, plus
  * plus whatever non-OOL entities were already on the list (they are left alone).

OOL scripts and scenes stay in Home Assistant (Siri via HA, automations) but are not
added to HomeKit; the Shows media player is the one picker tile for those.

Selects (playlist slots, Effect style, Show, Music mode), buttons, sensors and timer times are left off: HomeKit has no
dropdown control, so each select becomes a "power strip" with one outlet per choice.

Only the include list is touched; the bridge keeps its entry, its accessory ids and its pairing,
and Home Assistant reloads it by itself, so Apple Home picks up the change without re-pairing.

YAML-configured bridges (source "import") cannot be changed from here: Home Assistant re-imports the
YAML filter at every start. Use `include_entity_globs` in YAML instead (see docs/home-assistant.md).
"""
from __future__ import annotations

import fnmatch
import logging
from typing import Iterable

_LOGGER = logging.getLogger(__name__)

MAX_ACCESSORIES = 149          # HomeKit allows 150 per bridge, including the bridge itself
# Never put these on a bridge, even if they match (danger zone, pairing, resets, password, Wi-Fi).
NEVER_EXPOSE_GLOBS = ("*danger_zone*", "*pairing*", "*pair_*", "*unpair*", "*unbind*", "*bind_*",
                      "*reset*", "*password*", "*wifi*", "*firmware_update*")
HELPER_DOMAINS = ("script", "scene")
# HomeKit has no dropdown: these would appear as "power strips" or as maintenance tiles.
SKIP_DOMAINS = ("button", "sensor", "time", "number", "event")


def is_never_exposed(entity_id: str) -> bool:
    return any(fnmatch.fnmatch(entity_id, g) for g in NEVER_EXPOSE_GLOBS)


def is_homekit_clutter(entity_id: str) -> bool:
    """True for entities that work in HA but make a poor HomeKit accessory."""
    domain, _, obj = entity_id.partition(".")
    if domain in SKIP_DOMAINS:
        return True
    if domain == "select":
        return True   # HomeKit turns each select into a power strip; Music mode is a Shuffle switch
    return False


def is_ool_helper(entity_id: str, name: str | None) -> bool:
    """Scripts and scenes that belong with the display: id `script.ool_*` / `scene.ool_*`, or a name starting with OOL."""
    domain, _, obj = entity_id.partition(".")
    if domain not in HELPER_DOMAINS:
        return False
    return obj.startswith("ool_") or (name or "").strip().upper().startswith("OOL")


def wanted_entities(ool_entities: Iterable[str], helpers: Iterable[tuple[str, str | None]]) -> list[str]:
    out = {e for e in ool_entities if not is_never_exposed(e) and not is_homekit_clutter(e)}
    # scripts/scenes are not added; they stay in HA. Including them here would put 13 switches back on the bridge.
    return sorted(out)


def plan_include(current: Iterable[str], wanted: Iterable[str], managed: Iterable[str]) -> list[str]:
    """New include list: keep entries we do not manage, drop managed ones no longer wanted, add wanted.

    `managed` = every entity id this sync may own (all OOL entities and OOL helpers, wanted or not,
    including ones that have since been removed); everything else on the list is left alone."""
    wanted = set(wanted)
    managed = set(managed) | wanted
    keep = [e for e in current if e not in managed or e in wanted]
    for e in sorted(wanted):
        if e not in keep:
            keep.append(e)
    return [e for e in keep if not is_never_exposed(e)]


def find_bridge(entries, name: str):
    """HomeKit entry whose title or configured name matches `name` (case-insensitive)."""
    want = (name or "").strip().lower()
    if not want:
        return None
    for e in entries:
        title = (e.title or "").lower()
        conf_name = str(e.data.get("name", "")).lower()
        if want in (title, conf_name) or title.split(":")[0] == want:
            return e
    return None


async def async_sync(hass, ool_entry_id: str, bridge_name: str) -> dict:
    """Update the bridge's include list once. Returns a small status dict (also used by diagnostics)."""
    from homeassistant.config_entries import SOURCE_IMPORT
    from homeassistant.helpers import entity_registry as er

    status: dict = {"bridge": bridge_name, "changed": False, "error": None}
    entries = hass.config_entries.async_entries("homekit")
    entry = find_bridge(entries, bridge_name)
    if entry is None:
        status["error"] = "no HomeKit Bridge with that name"
        return status
    status["bridge"] = entry.title
    if entry.source == SOURCE_IMPORT:
        status["error"] = ("this bridge is configured in YAML; add include_entity_globs there instead "
                           "(Home Assistant re-imports the YAML filter at every start)")
        return status
    if entry.options.get("mode", "bridge") != "bridge":
        status["error"] = "that HomeKit entry is in accessory mode, not bridge mode"
        return status

    reg = er.async_get(hass)
    ool = [e.entity_id for e in er.async_entries_for_config_entry(reg, ool_entry_id)]
    helpers = [(e.entity_id, e.name or e.original_name) for e in reg.entities.values()
               if e.domain in HELPER_DOMAINS]
    for st in hass.states.async_all(HELPER_DOMAINS):       # YAML scripts/scenes without a unique id
        helpers.append((st.entity_id, st.attributes.get("friendly_name")))
    wanted = wanted_entities(ool, helpers)
    managed = set(ool) | {e for e, n in helpers if is_ool_helper(e, n)}
    opts = dict(entry.options)
    filt = dict(opts.get("filter") or {})
    current = list(filt.get("include_entities") or [])
    # keep managed ids that vanished from the registry out of the list too
    managed |= {e for e in current if e.split(".", 1)[-1].startswith(("orchestra_of_lights", "ool_"))
                and e not in wanted}
    new = plan_include(current, wanted, managed)
    status.update(entities=len(new), wanted=len(wanted))
    if len(new) > MAX_ACCESSORIES:
        status["error"] = f"{len(new)} entities is over the HomeKit limit of {MAX_ACCESSORIES}; not changed"
        return status
    if new == current:
        return status
    filt["include_entities"] = new
    opts["filter"] = filt
    hass.config_entries.async_update_entry(entry, options=opts)   # HomeKit reloads itself (same entry, same pairing)
    status["changed"] = True
    _LOGGER.info("OOL: HomeKit Bridge %s now includes %d entities (%+d)", entry.title, len(new), len(new) - len(current))
    return status
