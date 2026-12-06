"""Offline tests for Op. 2 song gating (no Home Assistant, no live hub).

Run from this folder:  python3 test_songs.py
Or from the repository root:  python3 tests/test_songs.py
"""
from __future__ import annotations

import importlib.util
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
# tests/ lives one level below the repo (or this folder, when run from ha_ool/)
if os.path.basename(HERE) == "tests":
    ROOT = os.path.dirname(HERE)
else:
    ROOT = HERE
PK = os.path.join(ROOT, "custom_components", "ool")

spec = importlib.util.spec_from_file_location("ool_const", os.path.join(PK, "const.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

fails = 0

def check(name, got, want=True):
    global fails
    ok = got == want
    fails += 0 if ok else 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  got {got!r} want {want!r}"))

# --- helpers ---
gen1 = [{"product_id": 3, "type": "Lightshow Box", "bound": True},
        {"product_id": 130, "type": "Mini Light String", "bound": True}]
op2 = gen1 + [{"product_id": 32, "type": "Virtuoso Speaker Op. 2", "bound": True}]
proj = [{"product_id": 45, "type": "Merry Moves Projection Set Op. 2"}]
unknown = [{"product_id": 53, "type": "Unknown (53)"}]
none_list = None
empty = []
obj = SimpleNamespace(devices=gen1)
obj_op2 = SimpleNamespace(devices=op2)

check("no list yet -> locked (show 6)", c.songs_unlocked(None, False), False)
check("empty list -> locked", c.songs_unlocked(empty, False), False)
check("first-generation Lightshow Box (id 3) -> locked", c.songs_unlocked(gen1, False), False)
check("coordinator-style object, gen-1", c.songs_unlocked(obj, False), False)
check("override on, no devices -> unlocked", c.songs_unlocked(None, True), True)
check("override on, gen-1 list -> unlocked", c.songs_unlocked(gen1, True), True)
check("Virtuoso 32 unlocks", c.songs_unlocked(op2, False), True)
check("Merry Moves 45 unlocks", c.songs_unlocked(proj, False), True)
check("unnamed 53 unlocks", c.songs_unlocked(unknown, False), True)
for pid, name in ((46, "Speaker Op. 2"), (47, "Premium Speaker Op. 2")):
    check(f"{name} ({pid}) unlocks", c.songs_unlocked([{"product_id": pid}], False), True)
check("plain speaker id 2 does not unlock", c.songs_unlocked([{"product_id": 2}], False), False)
check("Lightshow Box id 3 does not unlock", c.devices_unlock_op2(gen1), False)

vis = c.visible_songs(gen1, False)
check("gen-1 visible count is 6", len(vis), 6)
check("gen-1 last visible is Religious Medley (id 5)", list(vis)[-1], 5)
check("gen-1 does not include Feliz Navidad", "Feliz Navidad" in vis.values(), False)
check("override shows 12", len(c.visible_songs(gen1, True)), 12)
check("op2 list shows 12", len(c.visible_songs(op2, False)), 12)
check("id 0 name", c.song_display_name(0, gen1, False), "Jingle Bells (Instrumental)")
check("id 2 is Bell Carol (Carol of the Bells)", c.song_display_name(2, gen1, False), "Bell Carol")
check("empty slot -> None", c.song_display_name(c.EMPTY_SLOT, gen1, False), None)
check("op2 id on gen-1 is Unavailable, not a crash", c.song_display_name(6, gen1, False), c.UNAVAILABLE_OP2)
check("op2 id 11 on gen-1 is Unavailable", c.song_display_name(11, gen1, False), c.UNAVAILABLE_OP2)
check("op2 id with override shows real name", c.song_display_name(7, gen1, True), "Feliz Navidad")
check("op2 id with speaker shows real name", c.song_display_name(11, op2, False), "Have Yourself a Merry Little Christmas")
check("unknown id does not crash", c.song_display_name(99, gen1, False), "Song 100")

# --- a tiny stand-in for the coordinator method ---
class Fake:
    def __init__(self, devices, show_all=False):
        self.devices = devices
        self.show_all_songs = show_all
    @property
    def songs_unlocked(self):
        return c.songs_unlocked(self.devices, self.show_all_songs)
    def require_playable_song(self, sid):
        if sid not in c.SONGS:
            raise ValueError(f"Unknown song id {sid}")
        if sid >= 6 and not self.songs_unlocked:
            raise ValueError(c.op2_song_blocked_message())

def expect_block(name, fn):
    global fails
    try:
        fn()
    except ValueError as err:
        ok = "Operation 2" in str(err)
        fails += 0 if ok else 1
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  message {err!r}"))
        return
    fails += 1
    print("FAIL " + name + "  (no error)")

def expect_ok(name, fn):
    global fails
    try:
        fn(); print("ok   " + name)
    except Exception as err:
        fails += 1
        print("FAIL " + name + f"  {err!r}")

g = Fake(gen1)
expect_ok("gen-1 can play id 0", lambda: g.require_playable_song(0))
expect_ok("gen-1 can play id 5", lambda: g.require_playable_song(5))
expect_block("gen-1 rejects id 6", lambda: g.require_playable_song(6))
expect_block("gen-1 rejects id 11", lambda: g.require_playable_song(11))
expect_ok("override allows id 6", lambda: Fake(gen1, True).require_playable_song(6))
expect_ok("op2 speaker allows id 11", lambda: Fake(op2, False).require_playable_song(11))

# playlist: existing op2 ids are only a display problem (Unavailable), writes of new ones are rejected
check("playlist slot with id 8 on gen-1 displays Unavailable",
      c.song_display_name(8, gen1, False), c.UNAVAILABLE_OP2)

# --- 0.3.5: classify every item; mixed speakers; hub cap ---
check("id 2 Speaker is original-6 audio", c.classify_product(2), c.CLASS_ORIGINAL6_AUDIO)
check("id 3 Lightshow Box is original-6 audio", c.classify_product(3), c.CLASS_ORIGINAL6_AUDIO)
check("id 4 Projection Set of 5 is original-6 audio", c.classify_product(4), c.CLASS_ORIGINAL6_AUDIO)
check("id 5 Projection Set of 3 is original-6 audio", c.classify_product(5), c.CLASS_ORIGINAL6_AUDIO)
check("id 32 Virtuoso is Op. 2 audio", c.classify_product(32), c.CLASS_OP2_AUDIO)
check("id 45 Merry Moves is Op. 2 audio", c.classify_product(45), c.CLASS_OP2_AUDIO)
check("id 46 Speaker Op. 2 is Op. 2 audio", c.classify_product(46), c.CLASS_OP2_AUDIO)
check("id 47 Premium Speaker is Op. 2 audio", c.classify_product(47), c.CLASS_OP2_AUDIO)
check("id 53 unnamed is Op. 2 audio", c.classify_product(53), c.CLASS_OP2_AUDIO)
check("id 130 Mini Light String is legacy light", c.classify_product(130), c.CLASS_LEGACY_LIGHT)
check("id 7 Edison is legacy light", c.classify_product(7), c.CLASS_LEGACY_LIGHT)
check("id 34 C9 Op. 2 is Op. 2 light", c.classify_product(34), c.CLASS_OP2_LIGHT)
check("id 161 NetLight is legacy light", c.classify_product(161), c.CLASS_LEGACY_LIGHT)

# no audio devices
lights_only = [{"product_id": 130, "type": "Mini Light String", "slot": 1, "bound": True}]
check("no audio devices -> 6 songs", c.songs_unlocked(lights_only, False, True), False)
check("no audio original6 list empty", c.audio_devices(lights_only, "original6"), [])
check("no audio op2 list empty", c.audio_devices(lights_only, "op2"), [])

# gen-1 Box only
box = [{"product_id": 3, "type": "Lightshow Box", "slot": 10, "bound": True}]
check("Lightshow Box only -> 6 songs", c.songs_unlocked(box), False)
check("Lightshow Box only listed as original-6", c.audio_devices(box, "original6"),
      [{"slot": 10, "type": "Lightshow Box"}])

# Projection Set only
proj3 = [{"product_id": 5, "type": "Projection Set of 3", "slot": 3, "bound": True}]
check("Projection Set only -> 6 songs", c.songs_unlocked(proj3), False)
check("Projection Set only listed as original-6", c.audio_devices(proj3, "original6"),
      [{"slot": 3, "type": "Projection Set of 3"}])

# Op. 2 Virtuoso only
virt = [{"product_id": 32, "type": "Virtuoso Speaker Op. 2", "slot": 1, "bound": True}]
check("Virtuoso only -> 12 songs", c.songs_unlocked(virt), True)
check("Virtuoso source names stay short (HomeKit-safe)",
      list(c.visible_songs(virt).values())[6], "Jingle Bells (Vocal)")
check("Virtuoso listed as Op. 2 audio", c.audio_devices(virt, "op2"),
      [{"slot": 1, "type": "Virtuoso Speaker Op. 2"}])
check("Virtuoso only has no original-6 audio", c.audio_devices(virt, "original6"), [])

# Op. 2 plus gen-1 Box
mix_box = virt + box
check("Op. 2 + Box -> 12 songs", c.songs_unlocked(mix_box), True)
check("Op. 2 + Box lists the Box as original-6", c.audio_devices(mix_box, "original6"),
      [{"slot": 10, "type": "Lightshow Box"}])
check("Op. 2 + Box still lists the Virtuoso", c.audio_devices(mix_box, "op2")[0]["type"],
      "Virtuoso Speaker Op. 2")

# Op. 2 plus gen-1 projector
mix_proj = virt + proj3
check("Op. 2 + projector -> 12 songs", c.songs_unlocked(mix_proj), True)
check("Op. 2 + projector lists the projector as original-6",
      c.audio_devices(mix_proj, "original6"),
      [{"slot": 3, "type": "Projection Set of 3"}])

# Op. 2 speaker on an old (2023/Tower) hub: capped at 6, even with the override
check("Op. 2 speaker on an old hub is capped", c.songs_unlocked(virt, False, False), False)
check("old hub shows 6 names", len(c.visible_songs(virt, False, False)), 6)
check("override cannot bypass an old hub", c.songs_unlocked(virt, True, False), False)
check("old-hub error mentions 2024-2025", "2024–2025" in c.op2_song_blocked_message(hub_allows=False))

# unbound Op. 2 device does not unlock
unbound = [{"product_id": 32, "type": "Virtuoso Speaker Op. 2", "slot": None, "bound": False}]
check("unbound Virtuoso does not unlock", c.songs_unlocked(unbound), False)

# mixed original-6 audio (Box + Projection Set + lights)
mixed_gen1 = box + proj3 + lights_only + [{"product_id": 7, "type": "Edison Light Bulb", "slot": 5, "bound": True}]
check("Box + Projection Set stays on 6 songs", c.songs_unlocked(mixed_gen1), False)
check("Box + Projection Set lists both as original-6",
      [d["type"] for d in c.audio_devices(mixed_gen1, "original6")],
      ["Lightshow Box", "Projection Set of 3"])

# once-per-play event helper
check("event fires on idle->play song 7 with original-6 present",
      c.should_fire_compat_event(0, 0, 1, 6, box), True)
check("event does not fire without original-6 devices",
      c.should_fire_compat_event(0, 0, 1, 6, []), False)
check("event does not fire for song 1",
      c.should_fire_compat_event(0, 0, 1, 0, box), False)
check("event does not fire on resume of the same song",
      c.should_fire_compat_event(2, 6, 3, 6, box), False)
check("event fires when switching from song 7 to 8",
      c.should_fire_compat_event(1, 6, 1, 7, box), True)

print("FAILED" if fails else "ALL SONG GATING TESTS PASSED")
sys.exit(1 if fails else 0)
