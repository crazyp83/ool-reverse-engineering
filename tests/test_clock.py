"""Offline tests for the clock sent in the hello and for the resume/pause frames.
Run from the repository root:  python3 tests/test_clock.py"""
import datetime as dt, importlib.util, os, sys, time
from zoneinfo import ZoneInfo
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pk = os.path.join(here, "custom_components", "ool")
sys.path.insert(0, here)
import types
# load protocol.py standalone (it only needs .const)
pkg = types.ModuleType("ool"); pkg.__path__ = [pk]; sys.modules["ool"] = pkg
spec = importlib.util.spec_from_file_location("ool.protocol", os.path.join(pk, "protocol.py"))
p = importlib.util.module_from_spec(spec); sys.modules["ool.protocol"] = p; spec.loader.exec_module(p)
NY, UTC, BER, IST = ZoneInfo("America/New_York"), ZoneInfo("UTC"), ZoneInfo("Europe/Berlin"), ZoneInfo("Asia/Kolkata")
fails = 0
def check(name, got, want):
    global fails
    ok = got == want
    fails += 0 if ok else 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  got {got.hex()} want {want.hex()}"))
def hello(y, mo, d, h, mi, s, tz, fold=0):
    return p.body_hello(dt.datetime(y, mo, d, h, mi, s, tzinfo=tz, fold=fold), tz=tz)
E1 = bytes([0xAA, 0, 0, 0xE1])
check("NY winter (EST) -> sign 1, 5", hello(2026, 12, 6, 14, 30, 5, NY), E1 + bytes([14, 30, 5, 1, 5, 0, 0]))
check("NY summer (EDT) -> sign 1, 4", hello(2026, 7, 4, 9, 15, 0, NY), E1 + bytes([9, 15, 0, 1, 4, 0, 0]))
check("NY just before spring-forward 2027-03-14 01:59 -> 5", hello(2027, 3, 14, 1, 59, 59, NY), E1 + bytes([1, 59, 59, 1, 5, 0, 0]))
check("NY just after spring-forward 03:00 -> 4", hello(2027, 3, 14, 3, 0, 0, NY), E1 + bytes([3, 0, 0, 1, 4, 0, 0]))
check("NY fall-back first 01:30 EDT -> 4", hello(2026, 11, 1, 1, 30, 0, NY, 0), E1 + bytes([1, 30, 0, 1, 4, 0, 0]))
check("NY fall-back second 01:30 EST -> 5", hello(2026, 11, 1, 1, 30, 0, NY, 1), E1 + bytes([1, 30, 0, 1, 5, 0, 0]))
check("UTC -> sign 0, 0", hello(2026, 6, 1, 12, 0, 0, UTC), E1 + bytes([12, 0, 0, 0, 0, 0, 0]))
check("Berlin winter -> sign 0, 1", hello(2026, 12, 6, 20, 0, 0, BER), E1 + bytes([20, 0, 0, 0, 1, 0, 0]))
check("Berlin summer -> sign 0, 2", hello(2026, 7, 6, 20, 0, 0, BER), E1 + bytes([20, 0, 0, 0, 2, 0, 0]))
check("India +5:30 -> whole hours (5), like the app", hello(2026, 7, 6, 20, 0, 0, IST), E1 + bytes([20, 0, 0, 0, 5, 0, 0]))
# the clock fix proper: HA zone differs from the process zone, and a callable is re-read each call
os.environ["TZ"] = "Asia/Tokyo"; time.tzset()
instant = dt.datetime(2026, 7, 4, 13, 15, 0, tzinfo=UTC)          # 09:15 in New York (EDT)
check("process TZ=Tokyo but HA zone NY -> NY clock and -4", p.body_hello(instant, tz=NY), E1 + bytes([9, 15, 0, 1, 4, 0, 0]))
zone = {"z": NY}
check("callable tz (NY)", p.body_hello(instant, tz=lambda: zone["z"]), E1 + bytes([9, 15, 0, 1, 4, 0, 0]))
zone["z"] = BER
check("callable tz re-read after HA zone change (Berlin)", p.body_hello(instant, tz=lambda: zone["z"]), E1 + bytes([15, 15, 0, 0, 2, 0, 0]))
winter = dt.datetime(2026, 12, 6, 19, 30, 0, tzinfo=UTC)
check("same client-style callable, winter instant -> -5", p.body_hello(winter, tz=NY), E1 + bytes([14, 30, 0, 1, 5, 0, 0]))
c = p.OOLClient("h", "k", tz=NY)
check("OOLClient stores tz", bytes([c.tz is NY]), bytes([1]))
check("default (no tz): aware now keeps own zone", p.body_hello(dt.datetime(2026, 7, 4, 9, 15, 0, tzinfo=NY)), E1 + bytes([9, 15, 0, 1, 4, 0, 0]))
check("resume frame is aa 00 00 01 03 (not stop)", p.body_music_resume(), bytes([0xAA,0,0,1,3,0,0,0,0,0,0]))
check("pause frame is aa 00 00 01 02", p.body_music_pause(), bytes([0xAA,0,0,1,2,0,0,0,0,0,0]))
print("FAILED" if fails else "ALL CLOCK TESTS PASSED"); sys.exit(1 if fails else 0)
