#!/usr/bin/env python3
"""Orchestra of Lights (OOL) local hub client (unofficial).

Reconstructed from the official app and live testing of the TCP 8087 protocol.
See docs/protocol.md.

Wire format (TCP 8087, no TLS, no checksum):
    frame = u16le(len) + body            len = number of bytes in the body
    body  = opcode(1) + payload

Opcodes: aa=set/command, a0=auth, a6=query/power, af=keepalive.

Dangerous frames (a6 08, a6 0c, a6 0d without a payload, a6 bb, a5 bind/unbind/scan,
a1, a0 02) are refused by OOLHub.send(). The hub password must come from the
OOL_BIND_KEY environment variable; it is never hardcoded.

Safe by default: any command that talks to a hub requires --yes-send.

Offline:
    python tools/ool_client.py selftest
    python tools/ool_client.py decode <hex>

Live:
    export OOL_BIND_KEY        # 6-10 character hub password
    export OOL_HOST            # optional, otherwise pass --host
    python tools/ool_client.py --host YOUR_HUB_ADDRESS --yes-send status
"""
import argparse, os, socket, struct, sys, time, datetime

PORT = 8087
OP_SET, OP_AUTH, OP_QUERY, OP_KEEPALIVE = 0xAA, 0xA0, 0xA6, 0xAF


# ---------------------------------------------------------------- framing
def frame(body: bytes) -> bytes:
    return struct.pack('<H', len(body)) + body

def split_frames(buf: bytes):
    """Split a byte stream into (frame_bodies, leftover)."""
    out, o = [], 0
    while o + 2 <= len(buf):
        n = struct.unpack_from('<H', buf, o)[0]
        if o + 2 + n > len(buf):
            break
        out.append(buf[o + 2:o + 2 + n]); o += 2 + n
    return out, buf[o:]


# ---------------------------------------------------------------- builders
def tz_bytes(now=None):
    """Timezone tail for the clock frame: sign (1 = negative UTC offset), abs hours, 00 00."""
    off = (now or datetime.datetime.now()).astimezone().utcoffset().total_seconds() / 3600
    return bytes([1 if off < 0 else 0, int(abs(off)), 0, 0])

def b_hello(now=None, tail=None):
    """aa 00 00 e1 HH MM SS <01 05 00 00>   (clock sync; first message of a session).
    HH MM SS are wall-clock time (verified: capture 21:50:01 -> 15 32 01).
    tail = timezone sign + abs hours + 00 00 (decompiled app; capture 01 05 = UTC-5)."""
    now = now or datetime.datetime.now()
    tail = tail if tail is not None else tz_bytes(now)
    return frame(bytes([OP_SET, 0, 0, 0xE1, now.hour, now.minute, now.second]) + tail)

def b_auth_probe():            return frame(bytes([OP_AUTH, 0x00, 0x01]))
def b_auth_key(key: str):      return frame(bytes([OP_AUTH, 0x01]) + key.encode('ascii'))  # 9 ASCII chars seen
def b_version():               return frame(bytes([OP_QUERY, 0x02]))
def b_status_req():            return frame(bytes([OP_QUERY, 0x01]))
def b_power(on: bool):         return frame(bytes([OP_QUERY, 0x09, 1 if on else 0]))
def b_keepalive():             return frame(bytes([OP_KEEPALIVE, 0, 0, 0]))
THEMES = {0:'Christmas LightShow',1:'Rainbow Wave',2:'Frozen Fire',3:'Multichange',4:'Colour Frenzy',
  5:'Pure White',6:'Warm White',7:'Polar White',8:'Soft White',9:'Antique White',10:'Incandescent White',
  11:'Gold',12:'Red',13:'Orange',14:'Golden Yellow',15:'Acid Yellow',16:'Chartreuse',17:'Green',18:'Mint',
  19:'Turquoise',20:'Blue',21:'Royal Blue',22:'Lavender',23:'Pink',24:'Fuchsia',25:'Purple',
  26:"Valentine's Day",27:"St. Patrick's Day",28:'Mardi Gras',29:'Easter',30:'Independence Day',31:'Halloween',
  32:'Thanksgiving',33:'Red & White',34:'Red & Green',35:'White & Blue',36:'Red, White & Chartreuse',
  37:'Pink & Purple',38:'Pink & Green',39:'Red & Turquoise',40:'Red, Turquoise & Chartreuse',41:'Red & Blue',
  42:'Multicolor',43:'Red, Green, Blue & Yellow'}
EFFECTS = {0:'Steady',1:'Glimmer',2:'Sparkle',3:'Starry Night',4:'Lightshow'}

def b_theme(theme: int, effect: int = 4):
    """aa 00 00 02 <theme> <effect> 00×5.  Hub stores any value; only 0-43 / 0-4 are defined by the app."""
    if theme not in THEMES or effect not in EFFECTS:
        raise ValueError('theme 0-43, effect 0-4')
    return frame(bytes([OP_SET, 0, 0, 0x02, theme, effect, 0, 0, 0, 0, 0]))
b_effect = b_theme   # backward-compatible name (old notes called these effect/param)

def b_timer(enable: bool, start_h, start_m, stop_h, stop_m):
    """aa 00 00 e0 en sH sM eH eM 00 00 (layout confirmed in status; only a same-value write was tested live)."""
    return frame(bytes([OP_SET, 0, 0, 0xE0, int(enable), start_h, start_m, stop_h, stop_m, 0, 0]))
def b_rssi():                  return frame(bytes([OP_QUERY, 0x0A]))   # reply 1 byte, ff on Ethernet
# Music — layouts from MyApp.java (4.3.7). All aa 01 frames are 11-byte bodies.
# Song IDs are 0-based (app default playlist 0..5). Live-tested 2026-12-05.
def b_music_play(song: int):
    """aa 00 00 01 01 SONG 00×5"""
    return frame(bytes([OP_SET, 0, 0, 0x01, 0x01, song & 0xFF, 0, 0, 0, 0, 0]))
def b_music_pause():
    """aa 00 00 01 02 00×6"""
    return frame(bytes([OP_SET, 0, 0, 0x01, 0x02, 0, 0, 0, 0, 0, 0]))
def b_music_stop():
    """aa 00 00 01 03 00×6"""
    return frame(bytes([OP_SET, 0, 0, 0x01, 0x03, 0, 0, 0, 0, 0, 0]))
def b_music_volume(v: int):
    """aa 00 00 01 04 VOL VOL 00×4  (volume byte is duplicated)"""
    v = max(0, min(100, int(v)))
    return frame(bytes([OP_SET, 0, 0, 0x01, 0x04, v, v, 0, 0, 0, 0]))
def b_music_mode(mode: int):
    """aa 00 00 01 00 MODE 00×5.  0=Loop (MyApp.D/OnLoopClicked), 1=Random (MyApp.F/OnRandomClicked)."""
    return frame(bytes([OP_SET, 0, 0, 0x01, 0x00, mode & 1, 0, 0, 0, 0, 0]))
def b_playlist6(songs):
    """aa 00 00 05 00 s1..s6  (pad/empty = 0xFF). Body 11 bytes."""
    slots = list(songs)[:6] + [0xFF] * 6
    return frame(bytes([OP_SET, 0, 0, 0x05, 0x00] + [s & 0xFF for s in slots[:6]]))
def b_playlist12(songs):
    """aa 00 00 06 00 s1..s12 (pad/empty = 0xFF). Body 17 bytes. Hub >= 5.7.2."""
    slots = list(songs)[:12] + [0xFF] * 12
    return frame(bytes([OP_SET, 0, 0, 0x06, 0x00] + [s & 0xFF for s in slots[:12]]))

# Never send these (decompiled app): reset, OTA, BT toggle, unknown a6 0c, bind/unbind, Wi-Fi, password.
def is_blocked(fr: bytes) -> bool:
    b = fr[2:]
    if not b: return True
    if b[0] in (0xA5, 0xA1): return True
    if b[0] == 0xA0 and len(b) > 1 and b[1] == 0x02: return True
    if b[0] == OP_QUERY and len(b) > 1 and b[1] in (0x08, 0x0C, 0x0D, 0xBB): return True
    return b[0] not in (OP_SET, OP_AUTH, OP_QUERY, OP_KEEPALIVE)
def scale_rgb(rgb, brightness):
    """The app sends RGB PRE-MULTIPLIED by brightness/100 (verified on 3 frames)."""
    return tuple(round(c * brightness / 100) for c in rgb)
def b_color_raw(r, g, b, brightness):
    """aa 00 00 03 R' G' B' 00 00 00 BR   (R'G'B' already scaled)"""
    return frame(bytes([OP_SET, 0, 0, 0x03, r, g, b, 0, 0, 0, brightness]))
def b_color(rgb, brightness=100):
    return b_color_raw(*scale_rgb(rgb, brightness), brightness)


# ---------------------------------------------------------------- parsers
def parse_status(body: bytes):
    """Hub status = body a6 01 ... (41 bytes).  Offsets are into the BODY."""
    if len(body) != 41 or body[0] != OP_QUERY or body[1] != 0x01:
        return None
    return dict(   # body offsets (frame offset = body + 2)
        play_mode=body[3], play_status=body[4], play_index=body[5], volume=body[6],
        songs=list(body[7:13]) + list(body[35:41]),
        theme=body[13], theme_name=THEMES.get(body[13]), effect=body[14], effect_name=EFFECTS.get(body[14]),
        rgb=tuple(body[15:18]),
        timer=dict(enable=bool(body[18]), start=(body[19], body[20]), stop=(body[21], body[22])),
        brightness=body[32], on=bool(body[33]), bt_on=bool(body[34]))

def describe(body: bytes):
    op = body[0]
    if op == OP_SET and len(body) >= 4 and body[3] == 0xE1: return f"SET clock {body[4]:02d}:{body[5]:02d}:{body[6]:02d} tail={body[7:].hex(' ')}"
    if op == OP_SET and len(body) >= 6 and body[3] == 0x02: return f"SET theme={body[4]}({THEMES.get(body[4])}) effect={body[5]}({EFFECTS.get(body[5])})"
    if op == OP_SET and len(body) >= 9 and body[3] == 0xE0: return f"SET timer en={body[4]} {body[5]:02d}:{body[6]:02d}-{body[7]:02d}:{body[8]:02d}"
    if op == OP_SET and len(body) >= 6 and body[3] == 0x01:
        t=body[4]
        names={0:'mode',1:'play',2:'pause',3:'stop',4:'volume'}
        extra=''
        if t==0: extra=f" ({'Loop' if body[5]==0 else 'Random' if body[5]==1 else body[5]})"
        if t==1: extra=f" song={body[5]}"
        if t==4: extra=f" vol={body[5]}"
        return f"SET music {names.get(t,'?')}{extra} data={body[5:].hex(' ')}"
    if op == OP_SET and len(body) >= 5 and body[3] == 0x05:
        return f"SET playlist6 {list(body[5:])}"
    if op == OP_SET and len(body) >= 5 and body[3] == 0x06:
        return f"SET playlist12 {list(body[5:])}"
    if op == OP_SET and len(body) >= 4 and body[3] == 0x03: return f"SET colour(scaled) rgb={tuple(body[4:7])} mid={body[7:10].hex(' ')} brightness={body[10]}"
    if op == OP_SET and len(body) == 2 and body[1] == 1: return "ACK(set)"
    if op == OP_AUTH: return f"AUTH sub={body[1]:02x} data={body[2:]!r}"
    if op == OP_QUERY:
        if body[1] == 1 and len(body) == 41: return f"STATUS {parse_status(body)}"
        if body[1] == 9: return f"POWER {'-> ' if len(body)==3 else ''}{body[2:].hex()}"
        return f"QUERY/REPLY sub={body[1]:02x} data={body[2:].hex(' ')}"
    if op == OP_KEEPALIVE: return f"KEEPALIVE {body[1:].hex(' ')}"
    return f"UNKNOWN {body.hex(' ')}"


# ---------------------------------------------------------------- live session
class OOLHub:
    def __init__(self, host, key=None, port=PORT, timeout=3.0):
        self.host, self.key, self.port, self.timeout = host, key, port, timeout
        self.sock = None; self.buf = b''; self.last_tx = 0
    def connect(self):
        # The hub drops idle connections after ~2 s, so handshake immediately.
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
        self.send(b_hello()); self.recv_frames(0.5)
        self.send(b_auth_probe()); self.recv_frames(0.5)
        if self.key:
            self.send(b_auth_key(self.key)); self.recv_frames(0.5)
        self.send(b_version()); self.recv_frames(0.5)
    def send(self, data):
        if is_blocked(data): raise ValueError(f'blocked dangerous frame {data.hex(" ")}')
        self.sock.sendall(data); self.last_tx = time.time()
    def recv_frames(self, wait=1.0):
        self.sock.settimeout(wait); out = []
        try:
            while True:
                d = self.sock.recv(4096)
                if not d: break
                self.buf += d
                fr, self.buf = split_frames(self.buf); out += fr
                self.sock.settimeout(0.2)
        except (socket.timeout, TimeoutError): pass
        return out
    def status(self):
        self.send(b_status_req())
        for f in self.recv_frames(1.0):
            s = parse_status(f)
            if s: return s
    def keepalive_if_idle(self, idle=6.0):
        if time.time() - self.last_tx > idle: self.send(b_keepalive()); self.recv_frames(0.2)
    def close(self):
        if self.sock: self.sock.close()



# ---------------------------------------------------------------- selftest (no capture, no secrets)
def selftest():
    """Check builders against documented, non-secret frame layouts."""
    checks = {
        "auth_probe": (b_auth_probe(), bytes.fromhex("03 00 a0 00 01")),
        "version": (b_version(), bytes.fromhex("02 00 a6 02")),
        "status_req": (b_status_req(), bytes.fromhex("02 00 a6 01")),
        "power_on": (b_power(True), bytes.fromhex("03 00 a6 09 01")),
        "power_off": (b_power(False), bytes.fromhex("03 00 a6 09 00")),
        "keepalive": (b_keepalive(), bytes.fromhex("04 00 af 00 00 00")),
        "theme(0,4)": (b_theme(0, 4), bytes.fromhex("0b 00 aa 00 00 02 00 04 00 00 00 00 00")),
        "colour (0,214,255)@100": (b_color((0, 214, 255), 100), bytes.fromhex("0b 00 aa 00 00 03 00 d6 ff 00 00 00 64")),
        "colour (0,214,255)@40": (b_color((0, 214, 255), 40), bytes.fromhex("0b 00 aa 00 00 03 00 56 66 00 00 00 28")),
        "timer off 16:00-12:00": (b_timer(False, 16, 0, 12, 0), bytes.fromhex("0b 00 aa 00 00 e0 00 10 00 0c 00 00 00")),
    }
    bad = 0
    for name, (got, want) in checks.items():
        ok = got == want
        bad += not ok
        print(f"[{'OK ' if ok else 'FAIL'}] {name}: {got.hex(' ')}" + ("" if ok else f" != {want.hex(' ')}"))
    got = b_color((0, 214, 255), 43)[6:9]
    want = bytes.fromhex("00 5b 6d")
    ok = all(abs(x - y) <= 1 for x, y in zip(got, want))
    bad += not ok
    print(f"[{'OK ' if ok else 'FAIL'}] colour@43 within +/-1 of 00 5b 6d (got {got.hex(' ')})")
    key = os.environ.get("OOL_BIND_KEY")
    if key:
        fr = b_auth_key(key)
        print(f"[OK ] auth_key builder length {len(fr)} (password taken from OOL_BIND_KEY, not printed)")
    else:
        print("[ -- ] auth_key builder skipped (set OOL_BIND_KEY to include it)")
    print("SELFTEST", "PASS" if not bad else f"{bad} check(s) failed")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=os.environ.get("OOL_HOST"),
                    help="Hub IP or hostname (or set OOL_HOST). Required for live commands.")
    ap.add_argument("--yes-send", action="store_true",
                    help="Required for anything that connects to the hub")
    ap.add_argument("cmd", choices=["selftest", "decode", "on", "off", "color", "brightness",
                                    "effect", "theme", "status", "version", "rssi"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if a.cmd == "decode":
        fr, left = split_frames(bytes.fromhex("".join(a.args)))
        for f in fr:
            print(describe(f))
        sys.exit(0)
    if not a.yes_send:
        sys.exit("refusing to contact the hub without --yes-send")
    if not a.host:
        sys.exit("pass --host or set OOL_HOST")
    key = os.environ.get("OOL_BIND_KEY")
    if not key:
        sys.exit("set OOL_BIND_KEY to the hub password")
    hub = OOLHub(a.host, key)
    hub.connect()
    st = hub.status() or {}
    cur_rgb = st.get("rgb", (255, 255, 255))
    cur_br = st.get("brightness", 100)
    if a.cmd == "on":
        hub.send(b_power(True))
    elif a.cmd == "off":
        hub.send(b_power(False))
    elif a.cmd == "color":
        hub.send(b_color(tuple(int(x) for x in a.args[:3]), cur_br))
    elif a.cmd == "brightness":
        hue = tuple(min(255, round(c * 100 / max(cur_br, 1))) for c in cur_rgb)
        hub.send(b_color(hue, int(a.args[0])))
    elif a.cmd in ("effect", "theme"):
        hub.send(b_theme(int(a.args[0]), int(a.args[1]) if len(a.args) > 1 else 4))
    elif a.cmd == "version":
        hub.send(b_version())
        print([f.hex(" ") for f in hub.recv_frames(1.0)])
    elif a.cmd == "rssi":
        hub.send(b_rssi())
        print([f.hex(" ") for f in hub.recv_frames(1.0)])
    time.sleep(0.3)
    print(hub.status())
    hub.close()
