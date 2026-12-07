"""Offline tests for the OOL Shows picker (HomeKit television tile)."""
import importlib.util, sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "ool"
spec = importlib.util.spec_from_file_location("ool_shows", PKG / "shows.py")
sh = importlib.util.module_from_spec(spec); spec.loader.exec_module(sh)


def ok(msg): print("ok -", msg)


assert sh.SOURCES == (
    "Christmas Show", "Rainbow Wave", "Frozen Fire", "Colour Frenzy", "Multichange",
    "Music Show", "Party Mode", "Movie Night", "Holiday Theme", "Random Frenzy", "Christmas Frenzy",
)
assert "Show On" not in sh.SOURCES and "Start Light Show" not in sh.SOURCES
assert "Start with Music" not in sh.SOURCES and "Show All Off" not in sh.SOURCES
assert len(sh.SOURCES) == len(set(sh.SOURCES))
ok("source list has the 11 distinct shows (Random Frenzy then Christmas Frenzy last, so the other inputs keep their numbers); Show On and Start Light Show left out as duplicates")

light = sh.plan_show("Christmas Show")
assert light == [{"light": {"effect": "Christmas LightShow", "brightness": 255}, "style": "Lightshow"}]
assert sh.plan_show("Frozen Fire")[0]["light"]["effect"] == "Frozen Fire"
music = sh.plan_show("Music Show")
assert music[0]["playlist"] == [2, 1, 3, 4, 6, 5] and music[1]["music_mode"] == "Random"
assert music[-1] == {"play_song": 2}
party = sh.plan_show("Party Mode")
assert party[-1] == {"sync": True} and any(s.get("play_song") == 3 for s in party)
movie = sh.plan_show("Movie Night")
assert movie[0]["sync"] is False and movie[-1]["light"]["effect"] == "Warm White"
hol = sh.plan_show("Holiday Theme", holiday_theme="Halloween")
assert hol[0]["light"]["effect"] == "Halloween" and hol[0]["style"] == "Glimmer"
hol_def = sh.plan_show("Holiday Theme", holiday_theme=None)
assert hol_def[0]["light"]["effect"] == "Christmas LightShow"
try:
    sh.plan_show("Show On")
    raise SystemExit("expected unknown show")
except ValueError:
    pass
ok("plans: theme shows, Music Show playlist, Party Mode, Movie Night, Holiday fallback")

assert sh.plan_show("Random Frenzy") == [{"frenzy": "random"}]
assert sh.plan_show("Christmas Frenzy") == [{"frenzy": "christmas", "interval": 0.25}]
ok("Random Frenzy and Christmas Frenzy plan a held-show action; Christmas Frenzy defaults to 0.25 s")

off = sh.plan_off()
assert off[0] == {"sync": False} and off[1]["stop_show"]["restore"] is True and off[2] == {"pause": True}
assert not any("light" in s and s["light"].get("effect") is None for s in off)
# Off must not turn the lights off (All Off is not used)
assert all("turn_off" not in s and s.get("power") is not False for s in off)
ok("off uses Stop Show (restore, pause, sync off) and does not power the lights off")

assert sh.infer_source(theme="Warm White", brightness=40, playing=False, song=None, last=None, holiday_theme=None) == "Movie Night"
assert sh.infer_source(theme="Colour Frenzy", brightness=255, playing=True, song=3, last=None, holiday_theme=None) == "Party Mode"
assert sh.infer_source(theme="Colour Frenzy", brightness=255, playing=False, song=None, last=None, holiday_theme=None) == "Colour Frenzy"
assert sh.infer_source(theme="Christmas LightShow", brightness=255, playing=True, song=2, last=None, holiday_theme=None) == "Music Show"
assert sh.infer_source(theme="Christmas LightShow", brightness=255, playing=False, song=None, last=None, holiday_theme="Christmas LightShow") == "Christmas Show"
assert sh.infer_source(theme="Halloween", brightness=255, playing=False, song=None, last=None, holiday_theme="Halloween") == "Holiday Theme"
assert sh.infer_source(theme="Rainbow Wave", brightness=255, playing=False, song=None, last=None, holiday_theme=None) == "Rainbow Wave"
assert sh.infer_source(theme="Christmas LightShow", brightness=255, playing=False, song=None, last="Holiday Theme", holiday_theme="Christmas LightShow") == "Holiday Theme"
ok("infer: Movie Night, Party Mode vs Colour Frenzy, Music Show vs Christmas, Holiday Theme")

# Unmatched looks (solid Gold, full Warm White) are not a show, even if we last picked one.
assert sh.infer_source(theme="Gold", brightness=255, playing=False, song=None, last="Christmas Show", holiday_theme=None) is None
assert sh.infer_source(theme="Warm White", brightness=255, playing=False, song=None, last="Movie Night", holiday_theme=None) is None
ok("infer does not keep the last source when the hub look is no longer a show")

kw = dict(theme="Christmas LightShow", brightness=255, playing=False, song=None, last=None, holiday_theme="Christmas LightShow")
assert sh.active_source(lights_on=True, **kw) == "Christmas Show"
assert sh.active_source(lights_on=False, **kw) is None
assert sh.active_source(lights_on=True, theme="Frozen Fire", brightness=255, playing=False, song=None, last="Christmas Show", holiday_theme=None) == "Frozen Fire"
assert sh.active_source(lights_on=True, theme="Gold", brightness=255, playing=False, song=None, last="Christmas Show", holiday_theme=None) is None
assert sh.active_source(lights_on=True, theme="Rainbow Wave", brightness=255, playing=False, song=None, last=None, holiday_theme=None) == "Rainbow Wave"
ok("active_source follows the live hub look; off when the lights are off or the look is not a show")

print("\nall shows tests passed")
