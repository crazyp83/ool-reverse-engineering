"""Constants for the unofficial Orchestra of Lights (OOL) integration."""
from __future__ import annotations

DOMAIN = "ool"
DEFAULT_PORT = 8087
CONF_KEY = "key"
SCAN_INTERVAL_SECONDS = 30
SCAN_LISTEN_SECONDS = 26.0  # app: g() at ~97*260ms; hub RF listen is 20 s

THEMES: dict[int, str] = {
    0: "Christmas LightShow", 1: "Rainbow Wave", 2: "Frozen Fire", 3: "Multichange", 4: "Colour Frenzy",
    5: "Pure White", 6: "Warm White", 7: "Polar White", 8: "Soft White", 9: "Antique White",
    10: "Incandescent White", 11: "Gold", 12: "Red", 13: "Orange", 14: "Golden Yellow", 15: "Acid Yellow",
    16: "Chartreuse", 17: "Green", 18: "Mint", 19: "Turquoise", 20: "Blue", 21: "Royal Blue",
    22: "Lavender", 23: "Pink", 24: "Fuchsia", 25: "Purple", 26: "Valentine's Day",
    27: "St. Patrick's Day", 28: "Mardi Gras", 29: "Easter", 30: "Independence Day", 31: "Halloween",
    32: "Thanksgiving", 33: "Red & White", 34: "Red & Green", 35: "White & Blue",
    36: "Red, White & Chartreuse", 37: "Pink & Purple", 38: "Pink & Green", 39: "Red & Turquoise",
    40: "Red, Turquoise & Chartreuse", 41: "Red & Blue", 42: "Multicolor", 43: "Red, Green, Blue & Yellow",
}
EFFECTS: dict[int, str] = {0: "Steady", 1: "Glimmer", 2: "Sparkle", 3: "Starry Night", 4: "Lightshow"}
HOLIDAY_THEMES = range(26, 33)  # holidays only offer effects 0-3
PRESET_THEMES = (0, 1, 2, 4)    # preset lightshows: the app (MyApp.C) always sends effect 4 (Lightshow)

# Labels from tab_song_selection.xml (the song picker the app actually shows).
# strings.xml only has leftover names for songs 1-5 and is unused.
# IDs 0-5 are the original six (confirmed by ear on a first-generation Lightshow Box,
# 2026-12-06): 0 Jingle Bells (instrumental), 1 Classic Christmas Medley (opens with
# Joy to the World), 2 Bell Carol (Carol of the Bells), 3 Dance of the Sugar Plum Fairy,
# 4 Deck the Halls, 5 Religious Medley (opens with Away in a Manger).
# IDs 6-11 are the six Op. 2 songs. A first-generation Lightshow Box (product id 3)
# is silent on 6-10 (11 was not captured; treated as silent, matching the app's gate).
SONGS: dict[int, str] = {
    0: "Jingle Bells (Instrumental)",
    1: "Classic Christmas Medley",
    2: "Bell Carol",
    3: "Dance of the Sugar Plum Fairy",
    4: "Deck the Halls",
    5: "Religious Medley",
    6: "Jingle Bells (Vocal)",
    7: "Feliz Navidad",
    8: "Jolly Old St. Nicholas",
    9: "Magic Sleigh Ride",
    10: "Santa's Gonna Swing Tonight",
    11: "Have Yourself a Merry Little Christmas",
}
MUSIC_MODES: dict[int, str] = {0: "Loop", 1: "Random"}
PLAY_STATUS: dict[int, str] = {0: "idle", 1: "playing", 2: "paused", 3: "resumed"}  # 3 = the app's resume; there is no stop frame
EMPTY_SLOT = 255
EMPTY_OPTION = "Empty"
UNAVAILABLE_OP2 = "Unavailable (Op.2 song)"
# Product ids that unlock songs 7-12 in the official app (HomeActivity.B()), all audio-capable:
# Virtuoso Speaker, Merry Moves Projection Set, Speaker Op. 2, Premium Speaker, and unnamed 53.
OP2_AUDIO_IDS = frozenset({32, 45, 46, 47, 53})
OP2_UNLOCK_IDS = OP2_AUDIO_IDS  # alias used by the official-app gate
# Legacy speakers and projection sets: they play only the original six songs
# and are silent (lights glow warm white) during songs 7-12.
ORIGINAL6_AUDIO_IDS = frozenset({
    2,  # Speaker
    3,  # Lightshow Box (confirmed silent on ids 6-11)
    4,  # Projection Set of 5
    5,  # Projection Set of 3
})
CLASS_OP2_AUDIO = "op2_audio"
CLASS_ORIGINAL6_AUDIO = "original6_audio"
CLASS_OP2_LIGHT = "op2_light"
CLASS_LEGACY_LIGHT = "legacy_light"
SONGS_GEN1: dict[int, str] = {k: v for k, v in SONGS.items() if k < 6}
PLAYLIST_OPTIONS = [EMPTY_OPTION] + list(SONGS.values())  # all 12; entities narrow this at runtime
CONF_SHOW_ALL_SONGS = "show_all_songs"

# ---- Danger zone / pairing
DANGER_UNLOCK_SECONDS = 120          # the Danger zone switch relocks itself after this long
DEVICE_REFRESH_MINUTES = 10          # paired-device list poll (a5 00 01); also on demand
MAX_DEVICES_PER_FRAME = 12
PASSWORD_MIN_LEN, PASSWORD_MAX_LEN = 6, 10   # enforced by the app UI ("Enter 6-10 characters")
WIFI_DEFAULT_AUTH = 3                # INFERRED esp32 wifi_auth_mode_t WPA2_PSK; the app copies the "PW" value from the hub's own scan list
SERVICE_REFRESH_DEVICES = "refresh_devices"
SERVICE_START_PAIRING_SCAN = "start_pairing_scan"
SERVICE_BIND_DEVICE = "bind_device"
SERVICE_UNBIND_DEVICE = "unbind_device"
SERVICE_RESET_ALL_LIGHTS = "reset_all_lights"
SERVICE_SET_HUB_PASSWORD = "set_hub_password"
SERVICE_WIFI_JOIN = "wifi_join"
SERVICE_SCAN_AND_BIND_ALL = "scan_and_bind_all"

# Product id (little-endian u16 at the start of each 6-byte device key) -> name, from the app's m0/c.java
PRODUCT_NAMES: dict[int, str] = {
    1: "Lightshow Tree",
    2: "Speaker",
    3: "Lightshow Box",
    4: "Projection Set of 5",
    5: "Projection Set of 3",
    6: "SnowFlurry",
    7: "Edison Light Bulb",
    12: "TubeLights Pathway",
    14: "Lightshow Tree",
    15: "22\" Moravian Star",
    17: "Candy Cane Arch Pathway",
    18: "12' Rope Light",
    21: "36\" Snowflake",
    22: "24\" Tube Light Starburst Op. 2",
    23: "Star Tree Topper Op. 2",
    25: "Tree Kit Op. 2",
    29: "Snowflake Ornament Garland Op. 2",
    31: "Wire Frame Ornament Op. 2",
    32: "Virtuoso Speaker Op. 2",
    33: "Snowflake Pathway Op. 2",
    34: "C9 Light String Op. 2",
    35: "Curtain Light Op. 2",
    36: "Candy Cane Pathway Op. 2",
    37: "NetLight Op. 2",
    38: "TubeLights Op. 2",
    39: "Modern Angled Icicle Op. 2",
    40: "Candy Cane Lightshow Pathway Arch Op. 2",
    41: "Rope Light Op. 2",
    42: "36\" Snowflake Op. 2",
    43: "Edison Style Bulb Op. 2",
    44: "22\" Moravian Star Op. 2",
    45: "Merry Moves Projection Set Op. 2",
    46: "Speaker Op. 2",
    47: "Premium Speaker Op. 2",
    48: "Lightshow Christmas Tree Op. 2",
    49: "24' Lighted Spheres Op. 2",
    50: "Blow Mold Christmas Bulb Op. 2",
    51: "Dancing Light String Op. 2",
    54: "12' Lighted Spheres Op. 2",
    128: "Topiary Tree",
    129: "Topiary Tree",
    130: "Mini Light String",
    131: "Mini Lights",
    132: "C9 Light String",
    133: "C9 Lights",
    134: "Hanging Snowflake",
    138: "Lighted Wreath",
    139: "Wreath",
    140: "Lighted Garland",
    141: "Garland",
    142: "G100 Light String",
    143: "G100 Lights",
    144: "Faceted Icicle Light String",
    145: "Color Changing Icicle",
    146: "Dancing Icicle",
    147: "Dancing Icicle",
    148: "Candy Cane Pathway",
    149: "Candy Cane Pathway",
    151: "Snowman Pathway",
    152: "C7 Light String",
    153: "Hanging Sign",
    160: "Gift Box Pathway",
    161: "NetLight",
    162: "48\" Snowman",
    163: "36\" Gift Stack",
}


def _device_rows(devices, *, bound_only: bool = True) -> list:
    if devices is None:
        return []
    rows = devices.devices if hasattr(devices, "devices") else devices
    out = []
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        if bound_only and item.get("bound") is False:
            continue
        out.append(item)
    return out


def _product_id(item: dict) -> int | None:
    try:
        return int(item.get("product_id", -1))
    except (TypeError, ValueError, AttributeError):
        return None


def classify_product(pid: int) -> str:
    """Classify a product id as Op. 2 audio, original-6 audio, or a light."""
    if pid in OP2_AUDIO_IDS:
        return CLASS_OP2_AUDIO
    if pid in ORIGINAL6_AUDIO_IDS:
        return CLASS_ORIGINAL6_AUDIO
    name = PRODUCT_NAMES.get(pid, "")
    if "Op. 2" in name or (22 <= pid <= 54):
        return CLASS_OP2_LIGHT
    return CLASS_LEGACY_LIGHT


def device_ref(item: dict) -> dict:
    """Slot number and type name, for media_player attributes."""
    pid = _product_id(item)
    typ = item.get("type") or (PRODUCT_NAMES.get(pid, f"Unknown ({pid})") if pid is not None else "Unknown")
    return {"slot": item.get("slot"), "type": typ}


def audio_devices(devices, kind: str) -> list[dict]:
    """kind is 'op2' or 'original6'. Bound devices only."""
    ids = OP2_AUDIO_IDS if kind == "op2" else ORIGINAL6_AUDIO_IDS
    return [device_ref(item) for item in _device_rows(devices) if _product_id(item) in ids]


def devices_unlock_op2(devices) -> bool:
    """True if a bound Op. 2 speaker or projector is in the paired-device list."""
    return bool(audio_devices(devices, "op2"))


def songs_unlocked(devices, show_all: bool = False, hub_allows: bool = True) -> bool:
    """True when songs 7-12 should be offered.

    Requires a 2024-2025 or Operation 2 hub (hub_allows). Then either an
    Op. 2 speaker/projector is paired, or the Show all 12 songs override is on.
    An old hub is capped at 6 even with the override.
    """
    if not hub_allows:
        return False
    return bool(show_all) or devices_unlock_op2(devices)


def visible_songs(devices, show_all: bool = False, hub_allows: bool = True) -> dict[int, str]:
    """Official short names (HomeKit-safe). Songs 7-12 are listed only when unlocked."""
    return dict(SONGS) if songs_unlocked(devices, show_all, hub_allows) else dict(SONGS_GEN1)


def song_display_name(sid: int, devices, show_all: bool = False, hub_allows: bool = True) -> str | None:
    """Label for a song id in the current playlist / source. Empty slots are None.

    Source names stay short (no 'Op.2 speakers only' suffix) so HomeKit stays clean.
    """
    if sid == EMPTY_SLOT:
        return None
    if sid in SONGS and sid >= 6 and not songs_unlocked(devices, show_all, hub_allows):
        return UNAVAILABLE_OP2
    return SONGS.get(sid, f"Song {sid + 1}")


def op2_song_blocked_message(*, hub_allows: bool = True) -> str:
    if not hub_allows:
        return (
            "Songs 7–12 need a 2024–2025 or Operation 2 hub. "
            "This hub generation can only play the original six songs."
        )
    return (
        "Songs 7–12 need an Operation 2 speaker or projector (Universal Virtuoso "
        "Speaker or Merry Moves Spotlight Set), or turn on “Show all 12 songs” "
        "in the integration options. Previous-generation speakers and projectors "
        "are silent on those tracks."
    )


def should_fire_compat_event(old_status: int | None, old_index: int | None,
                             new_status: int, new_index: int, silent: list) -> bool:
    """True once per new play of a song 7-12 when original-6 audio devices are paired.

    Does not fire on pause/resume of the same track, or on later polls of the same play.
    """
    if not silent or new_index < 6 or new_status not in (1, 3):
        return False
    if old_status not in (1, 2, 3):
        return True
    return old_index != new_index

# ---- 0.4.0: flashes, shows, sets and the hub watchdog
CONF_HUB_POWER_SWITCH = "hub_power_switch"
CONF_WATCHDOG_ENABLED = "watchdog_enabled"
CONF_WATCHDOG_POLLS = "watchdog_polls"
CONF_WATCHDOG_COOLDOWN = "watchdog_cooldown_minutes"
CONF_SETS = "sets"
DEFAULT_WATCHDOG_POLLS = 3
DEFAULT_WATCHDOG_COOLDOWN_MINUTES = 30
WATCHDOG_OFF_SECONDS = 10
SHOWS_DIR = "ool_shows"            # in the Home Assistant config directory
SHOW_NONE = "None"
SERVICE_FLASH = "flash"
SERVICE_RUN_SHOW = "run_show"
SERVICE_STOP_SHOW = "stop_show"
SERVICE_LIST_SHOWS = "list_shows"

# ---- 0.5.0: mixed lights, holidays, music sync, quiet hours, xLights/FPP bridge
CONF_HUE_LIGHTS = "hue_lights"
CONF_WLED_LIGHTS = "wled_lights"
CONF_TEAM_COLORS = "team_colors"
CONF_AUTO_HOLIDAY = "auto_holiday"
CONF_QUIET_START = "quiet_hours_start"
CONF_QUIET_END = "quiet_hours_end"
CONF_BRIDGE_ENABLED = "bridge_enabled"
CONF_BRIDGE_PROTOCOL = "bridge_protocol"
CONF_BRIDGE_PORT = "bridge_port"
CONF_BRIDGE_UNIVERSE = "bridge_universe"
CONF_BRIDGE_START = "bridge_start_channel"
CONF_BRIDGE_POWER = "bridge_power_channel"
CONF_BRIDGE_THEME = "bridge_theme_channel"
CONF_BRIDGE_RESTORE = "bridge_restore"
CONF_HOMEKIT_SYNC = "homekit_sync_bridge"   # HomeKit Bridge name to keep in sync ("" = off)
SERVICE_APPLY_THEME = "apply_theme"
SERVICE_RUN_COUNTDOWN = "run_countdown"

# ---- 0.7.2: repeated power-off (projector may miss a single RF off)
CONF_POWER_OFF_REPEATS = "power_off_repeats"
DEFAULT_POWER_OFF_REPEATS = 3

# ---- 0.7.0: Random Frenzy, hub-not-serving repair
SERVICE_RANDOM_FRENZY = "random_frenzy"
SERVICE_CHRISTMAS_FRENZY = "christmas_frenzy"
FRENZY_SOURCE = "Random Frenzy"          # input name on the OOL Shows tile
CHRISTMAS_FRENZY_SOURCE = "Christmas Frenzy"
REFUSED_POLLS_BEFORE_REPAIR = 3          # polls in a row that were refused or went unanswered (about 90 s)
