"""Offline checks for the 0.8.1 / 0.8.2 HACS review fixes. No Home Assistant needed.

Run from the repository root:  python3 tests/test_review_fixes.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "ool"


def ok(msg: str) -> None:
    print("ok -", msg)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# 1. HomeKit sync is gone
assert not (PKG / "homekit_sync.py").exists()
init_src = (PKG / "__init__.py").read_text(encoding="utf-8")
flow_src = (PKG / "config_flow.py").read_text(encoding="utf-8")
const_src = (PKG / "const.py").read_text(encoding="utf-8")
assert "homekit_sync" not in init_src
assert "CONF_HOMEKIT_SYNC" not in const_src
assert "from .homekit_sync" not in flow_src
strings = _load_json(PKG / "strings.json")
en = _load_json(PKG / "translations" / "en.json")
assert "homekit_sync_bridge" not in json.dumps(strings)
assert "homekit_sync_bridge" not in json.dumps(en)
ok("HomeKit sync module, option, and strings are removed")

# 2. Admin-only hub-mutating services
assert "async_register_admin_service" in init_src
assert "_ADMIN_SERVICES" in init_src
for const_name in (
    "SERVICE_SET_HUB_PASSWORD", "SERVICE_RESET_ALL_LIGHTS", "SERVICE_BIND_DEVICE",
    "SERVICE_UNBIND_DEVICE", "SERVICE_SCAN_AND_BIND_ALL", "SERVICE_START_PAIRING_SCAN",
):
    assert const_name in init_src.split("_ADMIN_SERVICES", 1)[1].split(")", 1)[0]
assert "hass.services.async_register(DOMAIN, name, handler" in init_src
# playback / light services stay regular
admin_block = init_src.split("_ADMIN_SERVICES", 1)[1].split(")", 1)[0]
for name in ("SERVICE_PLAY_SONG", "SERVICE_SET_TIMER", "SERVICE_SET_PLAYLIST", "SERVICE_FLASH", "SERVICE_RUN_SHOW"):
    assert name not in admin_block
ok("danger-zone services are admin-only; playback/light services stay regular")

# 3. Reauth flow and ConfigEntryAuthFailed
assert "ConfigEntryAuthFailed" in init_src
assert "except OOLAuthError" in init_src
assert "async def async_step_reauth(" in flow_src
assert "async def async_step_reauth_confirm(" in flow_src
assert "async_update_reload_and_abort" in flow_src
assert "reauth_confirm" in strings["config"]["step"]
assert strings["config"]["abort"]["reauth_successful"]
assert strings["config"]["error"]["invalid_auth"]
assert en["config"]["step"]["reauth_confirm"]["data"]["key"] == "Hub password (key)"
assert strings["config"]["step"]["reauth_confirm"]["data"]["key"] == "Hub password (key)"
assert en["config"]["abort"]["reauth_successful"]
assert "[%key:" not in json.dumps(strings)
assert "[%key:" not in json.dumps(en)
ok("reauth steps, ConfigEntryAuthFailed, and translation keys are present")

# 4. wifi_join is not a Home Assistant service
services_yaml = (PKG / "services.yaml").read_text(encoding="utf-8")
assert "wifi_join" not in services_yaml
assert "wifi_join" not in strings.get("services", {})
assert "wifi_join" not in en.get("services", {})
assert "SERVICE_WIFI_JOIN" not in const_src
assert "SERVICE_WIFI_JOIN" not in init_src
proto = (PKG / "protocol.py").read_text(encoding="utf-8")
assert "EXPERIMENTAL" in proto and "unused by" in proto
docs = (ROOT / "docs" / "home-assistant.md").read_text(encoding="utf-8")
assert "Wi-Fi join is intentionally not exposed" in docs
ok("wifi_join is removed from HA; protocol helper is marked experimental")

# 5. Music-start timestamp
assert "self.last_music_start = monotonic()" in init_src
assert "ex.is_music_start" in init_src
switch_src = (PKG / "switch.py").read_text(encoding="utf-8")
assert "last_music_start" in switch_src
assert "_ool_music_requests" not in switch_src
lights = switch_src.split("class OOLChristmasLightsSwitch", 1)[1].split("class OOLChristmasMusicSwitch", 1)[0]
turn_on = lights.split("async def async_turn_on", 1)[1].split("async def _pause_unwanted", 1)[0]
assert turn_on.index("seq = music_requests(c)") < turn_on.index("await c.async_send(bodies)")
assert "music_started_recently(c)" in turn_on
assert "from time import monotonic" in switch_src
ok("Christmas Lights consults the coordinator music-start timestamp")

# brand/ only contains allowed images
allowed = {
    "dark_icon.png", "dark_icon@2x.png", "dark_logo.png", "dark_logo@2x.png",
    "icon.png", "icon@2x.png", "logo.png", "logo@2x.png",
}
brand = PKG / "brand"
extra = sorted(p.name for p in brand.iterdir() if p.name not in allowed)
assert not extra, extra
ok("brand/ contains only allowed image files")

manifest = _load_json(PKG / "manifest.json")
assert manifest["version"] == "0.8.3"
ok("manifest version is 0.8.3")

print("\nall review-fix checks passed")
