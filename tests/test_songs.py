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

print("FAILED" if fails else "ALL SONG GATING TESTS PASSED")
sys.exit(1 if fails else 0)
