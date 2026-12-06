"""Offline protocol tests. Run from the repository root:

    python3 tests/test_protocol.py
"""
import asyncio, importlib.util, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("p", ROOT / "custom_components/ool/protocol.py")
p = importlib.util.module_from_spec(spec); sys.modules["p"] = p; spec.loader.exec_module(p)
p.SESSION_GAP = p.FAILURE_GAP = 0.0   # tests reconnect constantly; the gap itself is tested in test_danger.py

bad = [b"\xa6\x08", b"\xa6\x0c", b"\xa6\x0d", b"\xa6\xbb", b"\xa5\x01", b"\xa5\x02", b"\xa5\xff", b"\xa0\x02\x01k", b"\xa1\x01x", b"\xa6\x00", b"\xab", b"",
       bytes([0xaa,0,0,0x05,0,1,2,3]),  # short playlist
       bytes([0xaa,0,0,0xe0,1,16,0])]   # short timer
for b in bad:
    try: p.guard(b); print("NOT BLOCKED", b.hex()); sys.exit(1)
    except p.OOLBlockedFrame: pass
good = [p.body_hello(), p.body_auth_probe(), p.body_auth_key("k"), p.body_version(), p.body_status(), p.body_rssi(), p.body_power(True),
        p.body_theme(0,4), p.body_color((0,214,255),100), p.body_music_play(3), p.body_music_pause(), p.body_music_resume(), p.body_music_volume(19), p.body_music_mode(1),
        p.body_timer(False, 16, 0, 12, 0), p.body_playlist6([1,0,2,3,5,4]), p.body_playlist12([1,0,2,3,5,4]),
        bytes([0xaf,0,0,0]), b"\xa5\x00\x01", b"\xa6\x0d\x01", b"\xa6\x0d\x00"]
for b in good: p.guard(b)
assert p.body_color((0,214,255),100).hex()=="aa00000300d6ff00000064"
assert p.body_theme(0,4).hex()=="aa00000200040000000000"
assert p.body_timer(False, 16, 0, 12, 0).hex()=="aa0000e00010000c000000", p.body_timer(False,16,0,12,0).hex()
assert p.body_timer(True, 3, 0, 4, 0).hex()=="aa0000e001030004000000"
assert p.body_playlist6([5,4,3,2,1,0]).hex()=="aa00000500050403020100"
assert p.body_playlist12([1,0,2,3,5,4]).hex()=="aa00000600"+"010002030504"+"ff"*6
assert p.body_playlist12([]).hex().endswith("ff"*12)
print("guard ok; builders match captured frames")

# parse status including timer
body=bytearray(41); body[0]=0xa6; body[1]=1
body[7:13]=bytes([1,0,2,3,5,4]); body[13]=0; body[14]=4; body[15:18]=bytes([0,214,255])
body[18]=0; body[19]=16; body[20]=0; body[21]=12; body[22]=0
body[32]=100; body[33]=0; body[34]=0; body[35:41]=bytes([255]*6)
st=p.parse_status(bytes(body))
assert st.timer_enabled is False and st.timer_start==(16,0) and st.timer_stop==(12,0)
assert st.songs==[1,0,2,3,5,4,255,255,255,255,255,255]
assert st.rgb==(0,214,255) and st.brightness==100 and not st.on
print("parse_status timer+playlist ok")

hub_state={"on":0,"en":0,"sh":16,"sm":0,"eh":12,"em":0,"songs":[1,0,2,3,5,4]+[255]*6}
received=[]
async def hub(r, w):
    buf=b""
    try:
        while True:
            d=await r.read(4096)
            if not d: break
            fr, buf = p.split_frames(buf+d)
            for f in fr:
                received.append(f)
                if f[:4]==bytes([0xaa,0,0,0xe1]): w.write(p.frame(b"\xaa\x01"))
                elif f[:2]==b"\xa0\x00": w.write(p.frame(f))
                elif f[:2]==b"\xa0\x01": w.write(p.frame(b"\xa0\x01\x01"))
                elif f[:2]==b"\xa6\x02": w.write(p.frame(b"\xa6\x02\x05\x08\x03\x04"))
                elif f[:3]==b"\xa6\x09\x01": hub_state["on"]=1
                elif f[:3]==b"\xa6\x09\x00": hub_state["on"]=0
                elif f[:4]==bytes([0xaa,0,0,0xe0]) and len(f)>=11:
                    hub_state.update(en=f[4], sh=f[5], sm=f[6], eh=f[7], em=f[8])
                elif f[:4]==bytes([0xaa,0,0,0x06]) and len(f)>=17:
                    hub_state["songs"]=list(f[5:17])
                elif f[:4]==bytes([0xaa,0,0,0x05]) and len(f)>=11:
                    hub_state["songs"]=list(f[5:11])+hub_state["songs"][6:]
                elif f[:2]==b"\xa6\x01":
                    b=bytearray(41); b[0]=0xa6; b[1]=1
                    b[7:13]=bytes(hub_state["songs"][:6]); b[13]=0; b[14]=4; b[15:18]=bytes([0,86,102])
                    b[18]=hub_state["en"]; b[19]=hub_state["sh"]; b[20]=hub_state["sm"]; b[21]=hub_state["eh"]; b[22]=hub_state["em"]
                    b[32]=40; b[33]=hub_state["on"]; b[35:41]=bytes(hub_state["songs"][6:])
                    w.write(p.frame(bytes(b)))
                elif f[:2]==b"\xa6\x0a": w.write(p.frame(b"\xa6\x0a\xff"))
            await w.drain()
    except Exception as e: print("hub err", e)

async def main():
    srv=await asyncio.start_server(hub,"127.0.0.1",18087)
    c=p.OOLClient("127.0.0.1","testkey",18087)
    st=await c.async_get_state()
    assert st.timer_enabled is False and st.timer_start==(16,0) and st.timer_stop==(12,0)
    st=await c.async_command([p.body_timer(True,3,0,4,0)])
    assert st.timer_enabled and st.timer_start==(3,0) and st.timer_stop==(4,0)
    st=await c.async_command([p.body_timer(False,16,0,12,0)])
    assert (not st.timer_enabled) and st.timer_start==(16,0) and st.timer_stop==(12,0)
    st=await c.async_command([p.body_playlist12([5,4,3,2,1,0])])
    assert st.songs==[5,4,3,2,3 and 2,1,0] or st.songs[:6]==[5,4,3,2,1,0]
    assert st.songs==[5,4,3,2,1,0]+[255]*6, st.songs
    st=await c.async_command([p.body_playlist12([1,0,2,3,5,4]+[255]*6)])
    assert st.songs==[1,0,2,3,5,4]+[255]*6
    try: await c.async_command([b"\xa6\x0c"]); sys.exit("fail")
    except p.OOLBlockedFrame: print("blocked before network OK")
    srv.close(); await srv.wait_closed()
    print("fake-hub timer+playlist OK")
asyncio.run(main())
