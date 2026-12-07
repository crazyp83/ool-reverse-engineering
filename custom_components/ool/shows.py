"""Show picker for the HomeKit / Apple Home 'OOL Shows' tile (0.5.0).

A TV-style media player whose sources are the distinct show scripts. Pure Python so
the offline tests can load it without Home Assistant.

Sources (no duplicates):
  Christmas Show, Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange,
  Music Show, Party Mode, Movie Night, Holiday Theme, Random Frenzy (0.7.0), Christmas Frenzy (0.7.1, last so the existing inputs keep their numbers).

Left out: Show On (same as Christmas Show), Start Light Show / Start with Music
(same idea as Music Show: Christmas lights plus a song). Off uses Stop Show, not
All Off: the display stays on, music pauses, and a running timed show is stopped
with restore. All Off would turn the lights off.
"""
from __future__ import annotations

from typing import Any

# Display name -> official hub theme (as the light entity's effect).
THEME_SHOWS: dict[str, str] = {
    "Christmas Show": "Christmas LightShow",
    "Rainbow Wave": "Rainbow Wave",
    "Frozen Fire": "Frozen Fire",
    "Colour Frenzy": "Colour Frenzy",
    "Multichange": "Multichange",
}

# Order shown in the picker.
SOURCES: tuple[str, ...] = (
    "Christmas Show",
    "Rainbow Wave",
    "Frozen Fire",
    "Colour Frenzy",
    "Multichange",
    "Music Show",
    "Party Mode",
    "Movie Night",
    "Holiday Theme",
    "Random Frenzy",
    "Christmas Frenzy",
)

FRENZY = "Random Frenzy"
CHRISTMAS_FRENZY = "Christmas Frenzy"
DEFAULT_SOURCE = "Christmas Show"
MUSIC_PLAYLIST = [2, 1, 3, 4, 6, 5]   # app numbers, same as the Music Show script
MUSIC_VOLUME = 0.19


def plan_show(name: str, *, holiday_theme: str | None = None) -> list[dict[str, Any]]:
    """Actions that run `name`. `holiday_theme` is today's official theme name, or None."""
    if name not in SOURCES:
        raise ValueError(f"unknown show {name!r}")
    if name in THEME_SHOWS:
        return [_light(THEME_SHOWS[name], 255, "Lightshow")]
    if name == "Music Show":
        return [
            {"playlist": list(MUSIC_PLAYLIST)},
            {"music_mode": "Random"},
            {"volume": MUSIC_VOLUME},
            _light("Christmas LightShow", 255, "Lightshow"),
            {"play_song": 2},
        ]
    if name == "Party Mode":
        return [
            {"volume": MUSIC_VOLUME},
            _light("Colour Frenzy", 255, "Lightshow"),
            {"play_song": 3},
            {"sync": True},
        ]
    if name == FRENZY:
        return [{"frenzy": "random"}]      # a held show, started through ool.random_frenzy
    if name == CHRISTMAS_FRENZY:
        return [{"frenzy": "christmas", "interval": 0.25}]
    if name == "Movie Night":
        return [
            {"sync": False},
            {"stop_show": {"restore": False}},
            {"pause": True},
            _light("Warm White", 40, "Steady"),
        ]
    # Holiday Theme
    theme = holiday_theme or "Christmas LightShow"
    style = "Lightshow" if theme in THEME_SHOWS.values() or theme == "Christmas LightShow" else "Glimmer"
    # presets must be Lightshow; a named holiday theme (Halloween, …) uses Glimmer like apply_theme
    if theme in ("Christmas LightShow", "Rainbow Wave", "Frozen Fire", "Colour Frenzy"):
        style = "Lightshow"
    return [_light(theme, 255, style)]


def plan_off() -> list[dict[str, Any]]:
    """Stop Show: music pauses, sync stops, a timed show is restored; the lights stay on."""
    return [
        {"sync": False},
        {"stop_show": {"restore": True}},
        {"pause": True},
    ]


def infer_source(
    *,
    theme: str | None,
    brightness: int | None,
    playing: bool,
    song: int | None,
    last: str | None,
    holiday_theme: str | None,
) -> str | None:
    """Best guess at which show is active, from the hub look plus the last selection."""
    # Movie Night is a dim warm white, not a preset Lightshow.
    if theme == "Warm White" and (brightness is None or brightness <= 80) and not playing:
        return "Movie Night"
    if theme == "Colour Frenzy" and playing and song == 3:
        return "Party Mode"
    if theme == "Colour Frenzy" and not playing:
        return "Colour Frenzy"
    if theme == "Christmas LightShow" and playing:
        return "Music Show"
    # Today's non-Christmas holiday showing as itself.
    if holiday_theme and theme == holiday_theme and theme != "Christmas LightShow":
        return "Holiday Theme"
    by_theme = {v: k for k, v in THEME_SHOWS.items()}
    if theme in by_theme:
        guessed = by_theme[theme]
        if last == "Holiday Theme" and holiday_theme == theme:
            return last
        return guessed
    # Do not fall back to the last selection: a solid colour or unmatched look is not a show.
    return None


def active_source(
    *,
    lights_on: bool,
    theme: str | None,
    brightness: int | None,
    playing: bool,
    song: int | None,
    last: str | None,
    holiday_theme: str | None,
) -> str | None:
    """The picker is on only when the lights are on and the current hub look matches a show.

    `last` is only a tie-break (Holiday Theme vs Christmas Show in the Christmas window).
    """
    if not lights_on:
        return None
    return infer_source(
        theme=theme,
        brightness=brightness,
        playing=playing,
        song=song,
        last=last,
        holiday_theme=holiday_theme,
    )


def _light(effect: str, brightness: int, style: str) -> dict[str, Any]:
    return {"light": {"effect": effect, "brightness": brightness}, "style": style}
