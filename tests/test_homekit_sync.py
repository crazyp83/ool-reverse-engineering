"""Offline tests for the HomeKit include-list sync (0.5.0). No Home Assistant needed."""
import importlib.util, sys
from pathlib import Path
from types import SimpleNamespace

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "ool"
spec = importlib.util.spec_from_file_location("ool_homekit_sync", PKG / "homekit_sync.py")
hks = importlib.util.module_from_spec(spec); spec.loader.exec_module(hks)


def ok(msg): print("ok -", msg)


ool = ["light.orchestra_of_lights_hub", "media_player.orchestra_of_lights_hub_speaker",
       "switch.orchestra_of_lights_hub_danger_zone_unlocked", "switch.orchestra_of_lights_hub_timer",
       "switch.orchestra_of_lights_hub_sync_other_lights_to_music",
       "switch.orchestra_of_lights_hub_shuffle", "media_player.orchestra_of_lights_hub_shows",
       "select.orchestra_of_lights_hub_music_mode", "select.orchestra_of_lights_hub_effect_style",
       "select.orchestra_of_lights_hub_show", "select.orchestra_of_lights_hub_playlist_slot_1",
       "sensor.orchestra_of_lights_hub_holiday_theme", "time.orchestra_of_lights_hub_timer_on_time",
       "button.orchestra_of_lights_hub_refresh_paired_devices", "button.orchestra_of_lights_hub_reset_all_lights",
       "button.orchestra_of_lights_hub_start_pairing_mode", "button.orchestra_of_lights_hub_scan_and_bind_all"]
helpers = [("script.ool_party_mode", "Party Mode"), ("script.porch", "OOL Porch flash"),
           ("script.garage", "Garage door"), ("scene.ool_movie", None), ("script.ool_set_hub_password", "x")]
w = hks.wanted_entities(ool, helpers)
assert "switch.orchestra_of_lights_hub_danger_zone_unlocked" not in w
assert "button.orchestra_of_lights_hub_reset_all_lights" not in w and "script.ool_set_hub_password" not in w
assert "button.orchestra_of_lights_hub_refresh_paired_devices" not in w      # maintenance, left off the bridge
assert not {"select.orchestra_of_lights_hub_music_mode", "select.orchestra_of_lights_hub_effect_style",
            "select.orchestra_of_lights_hub_show", "select.orchestra_of_lights_hub_playlist_slot_1",
            "sensor.orchestra_of_lights_hub_holiday_theme"} & set(w)
assert {"light.orchestra_of_lights_hub", "media_player.orchestra_of_lights_hub_speaker",
        "switch.orchestra_of_lights_hub_shuffle", "media_player.orchestra_of_lights_hub_shows", "switch.orchestra_of_lights_hub_timer",
        "switch.orchestra_of_lights_hub_sync_other_lights_to_music"} <= set(w)
assert "script.ool_party_mode" not in w and "scene.ool_movie" not in w  # scripts stay in HA, not on the HomeKit list
ok(f"wanted: {len(w)} everyday entities; scripts, selects, buttons and sensors left off")

current = ["light.kitchen", "script.ool_old_removed", "light.orchestra_of_lights_hub",
           "switch.orchestra_of_lights_hub_danger_zone_unlocked"]
managed = set(ool) | {e for e, n in helpers if hks.is_ool_helper(e, n)} | {"script.ool_old_removed"}
new = hks.plan_include(current, w, managed)
assert new[0] == "light.kitchen" and "script.ool_old_removed" not in new
assert "switch.orchestra_of_lights_hub_danger_zone_unlocked" not in new and set(w) <= set(new)
assert hks.plan_include(new, w, managed) == new                               # idempotent: no reload loop
ok("plan: other entities kept in place, stale OOL entries dropped, danger switch removed, idempotent")

E1 = SimpleNamespace(title="Orchestra of Lights:21063", data={"name": "Orchestra of Lights"}, source="user")
E2 = SimpleNamespace(title="HASS Bridge:21064", data={"name": "HASS Bridge"}, source="user")
assert hks.find_bridge([E2, E1], "orchestra of lights") is E1
assert hks.find_bridge([E2, E1], "Orchestra of Lights:21063") is E1
assert hks.find_bridge([E2, E1], "nope") is None and hks.find_bridge([E1], "") is None
ok("find_bridge by name or title")
assert hks.MAX_ACCESSORIES == 149
print("\nall homekit sync tests passed")
