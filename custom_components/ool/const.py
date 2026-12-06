"""Constants for the Gemmy Orchestra of Lights (OOL) integration."""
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
# IDs 0-5 are the original six; 6-11 are the six newer Op. 2 songs.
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
PLAYLIST_OPTIONS = [EMPTY_OPTION] + list(SONGS.values())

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
