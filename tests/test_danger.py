"""Offline tests for the danger-zone design, using a fake hub. Never touches the real hub.

Run: python3 test_danger.py   (from /workspace/ool/ha_ool)
"""
import asyncio, importlib.util, struct, sys, time

spec = importlib.util.spec_from_file_location("p", "custom_components/ool/protocol.py")
p = importlib.util.module_from_spec(spec); sys.modules["p"] = p; spec.loader.exec_module(p)
p.SESSION_GAP = p.FAILURE_GAP = 0.0   # tests reconnect constantly; the gap itself is tested in test_danger.py

# ---------------------------------------------------------------- the app's frames, transcribed from MyApp.java
def app_unbind(group, macs):          # MyApp.T
    a = bytearray(len(macs) * 6 + 7)
    a[0] = (len(macs) * 6 + 5) & 255; a[1] = 0; a[2] = 0xA5; a[3] = 2; a[4] = len(macs)
    a[5] = (group >> 8) & 255; a[6] = group & 255
    for i, m in enumerate(macs): a[i * 6 + 7: i * 6 + 13] = bytes.fromhex(m)
    return bytes(a)

def app_bind(group, macs):            # MyApp.a
    n = len(macs); a = bytearray(n * 6 + 9)
    a[0] = (n * 6 + 7) & 255; a[1] = ((n * 6 + 7) >> 8) & 255; a[2] = 0xA5; a[3] = 1; a[4] = n
    a[5] = (group >> 8) & 255; a[6] = group & 255; a[7] = n; a[8] = 32
    for i, m in enumerate(macs): a[i * 6 + 9: i * 6 + 15] = bytes.fromhex(m)
    return bytes(a)

def app_wifi(ssid, pw, auth):         # MyApp.c / BluetoothRevThread.a  (length byte is the literal 19)
    s, w = ssid.encode(), pw.encode()
    a = bytearray(len(s) + 7 + len(w))
    a[0] = 19; a[1] = 0; a[2] = 0xA1; a[3] = 1; a[4] = len(s); a[5] = len(w); a[6] = auth & 255
    a[7:7 + len(s)] = s; a[7 + len(s):] = w
    return bytes(a)

def app_pw(s):                        # MyApp.A
    a = bytearray(len(s) + 5); a[0] = len(s) + 3; a[1] = 0; a[2] = 0xA0; a[3] = 2; a[4] = 1
    a[5:] = s.encode(); return bytes(a)

APP = {
    "list":  (p.body_devices(), bytes([3, 0, 0xA5, 0, 1])),
    "scan":  (p.body_scan(), bytes([2, 0, 0xA5, 0xFF])),
    "reset": (p.body_reset(), bytes([2, 0, 0xA6, 0x0C])),
    "bt_on": (p.body_bluetooth(True), bytes([3, 0, 0xA6, 0x0D, 1])),
    "bt_off": (p.body_bluetooth(False), bytes([3, 0, 0xA6, 0x0D, 0])),
}
K1, K2, K3 = "0200aabbccdd", "0400112233ff", "2e0001020304"
for name, (body, app) in APP.items():
    assert p.wire(body) == app, (name, p.wire(body).hex(), app.hex())
assert p.wire(p.body_bind(0x1234, [K1])) == app_bind(0x1234, [K1])
assert p.wire(p.body_bind(0x1234, [K1, K2, K3])) == app_bind(0x1234, [K1, K2, K3])
assert p.wire(p.body_unbind(0x1234, [K1])) == app_unbind(0x1234, [K1])
assert p.wire(p.body_unbind(0x0001, [K1, K2])) == app_unbind(1, [K1, K2])
assert p.wire(p.body_set_password("Abc12345")) == app_pw("Abc12345")
for ssid, pw, auth in (("ECHO", "7894561230", 3), ("MyHomeWifi", "hunter22hunter", 3), ("x", "", 0)):
    assert p.wire(p.body_wifi(ssid, pw, auth)) == app_wifi(ssid, pw, auth), ssid
assert p.wire(p.body_wifi("ECHO", "7894561230", 3))[:2] == b"\x13\x00"   # the app's literal 19
print("danger-zone frames are byte-identical to the app's frames (bind/unbind/scan/reset/bt/password/wifi/list)")

# ---------------------------------------------------------------- guard matrix
def blocked(body, permit=None):
    try: p.guard(body, permit); return False
    except p.OOLBlockedFrame: return True

good = p.DangerPermit(time.monotonic() + 60, True)
expired = p.DangerPermit(time.monotonic() - 1, True)
unconfirmed = p.DangerPermit(time.monotonic() + 60, False)
dangerous = [p.body_reset(), p.body_scan(), p.body_bind(5, [K1]), p.body_unbind(5, [K1, K2]),
             p.body_set_password("Abc12345"), p.body_wifi("net", "secretpw", 3)]
for b in dangerous:
    assert blocked(b), b.hex()                       # locked
    assert blocked(b, expired), b.hex()              # unlock expired
    assert blocked(b, unconfirmed), b.hex()          # not confirmed
    p.guard(b, good)                                  # unlocked + confirmed
# never allowed, even with a valid permit
never = [b"\xa6\xbb", b"\xa6\xbb" + bytes([30]) + b"https://cdndraw.echo-xm.com/ool_ota.bin", b"\xa6\x0b\x09\x07RP10.0.0.10ota.bin",
         b"\xa6\x08", b"\xa5\x03\x45\x9cHub" + b"\xff" * 9, b"\xa1\x00", b"\xa6\x00", b"\xa6\xcc", b"\xab\x01\x01\x01", b""]
for b in never: assert blocked(b, good), b.hex()
# malformed dangerous frames are refused even when unlocked
mal = [b"\xa6\x0c\x00", b"\xa5\xff\x00", b"\xa5\x01\x01\x00\x01\x01\x20" + b"\0" * 5, bytes([0xa5, 1, 0, 0, 1, 0, 0x20]),
       b"\xa5\x02\x02\x00\x01" + b"\0" * 6, b"\xa0\x02\x01abc", b"\xa0\x02\x01" + b"a" * 11, b"\xa0\x02\x00abcdef",
       b"\xa1\x01\x00\x00\x03", b"\xa1\x01\x04\x05\x03ECHO", b"\xa6\x0d", b"\xa6\x0d\x02", b"\xa6\x0d\x01\x00"]
for b in mal: assert blocked(b, good), b.hex()
for b in (p.body_bluetooth(True), p.body_bluetooth(False), p.body_devices()): p.guard(b)   # no unlock needed
# blocked messages never leak Wi-Fi or password bytes
for b in (p.body_wifi("MySSID", "topsecretpw", 3), p.body_set_password("Abc12345"), b"\xa1\x01\x09bad"):
    try: p.guard(b); sys.exit("should block")
    except p.OOLBlockedFrame as e:
        msg = str(e)
        assert "secret" not in msg and "mysid" not in msg.lower() and b.hex() not in msg and "Abc12345" not in msg, msg
        assert " 61 62 63" not in msg
print("guard matrix ok: locked/expired/unconfirmed refused; firmware (a6 bb/0b), a6 08, rename, wifi-scan always refused; no secret in messages")

# ---------------------------------------------------------------- device list parsing against the app's parser layout
def make_list(group, devs, extra_unbound=()):
    recs = b"".join(bytes.fromhex(k) + bytes([slot, 0]) for k, slot in devs)
    n = len(devs)
    return bytes([0xA5, 0, n, 0]) + struct.pack(">H", group) + b"\0\0" + recs
body = make_list(0x1234, [(K1, 0), (K2, 1), (K3, 0xFF)])
res = p.parse_device_list(body)
assert res.group == 0x1234 and len(res.devices) == 3 and len(res.bound) == 2
assert res.devices[0] == {"key": K1, "product_id": 2, "type": "Speaker", "slot": 0, "bound": True}
assert res.devices[1]["product_id"] == 4 and res.devices[1]["type"] == "Projection Set of 5"
assert res.devices[2]["bound"] is False and res.devices[2]["slot"] is None and res.devices[2]["product_id"] == 0x2e
assert p.parse_device_list(body[:-1]) is None            # app requires N*8+10 bytes incl. prefix
assert p.parse_device_list(bytes([0xA5, 0, 0, 0, 0, 0, 0, 0])).devices == []
print("device list parser ok (count_a+count_b, big-endian group, 8-byte records, slot ff = unbound)")

# ---------------------------------------------------------------- fake hub
class Hub:
    def __init__(self):
        self.key = "testkey12"; self.bt = 0; self.on = 0
        self.devs = [[f"{(i % 4) + 1:02x}00aabbcc{i:02x}", i] for i in range(10)]   # 10 bound
        self.extra = [["2e0001020399", 0xFF]]
        self.group = 0x1234
        self.log = []          # (kind, body) of every frame that reached the hub
        self.conns = 0
        self.wifi_result = 1
        self.pw_reply = True

    def listing(self):
        return make_list(self.group, [(k, s) for k, s in self.devs] + [(k, s) for k, s in self.extra])

    def status(self):
        b = bytearray(41); b[0] = 0xA6; b[1] = 1; b[7:13] = bytes([1, 0, 2, 3, 5, 4]); b[14] = 4
        b[32] = 100; b[33] = self.on; b[34] = self.bt; b[35:41] = bytes([255] * 6)
        return p.frame(bytes(b))

    async def handle(self, r, w):
        self.conns += 1
        buf = b""
        authed = False
        try:
            while True:
                d = await r.read(4096)
                if not d: break
                buf += d
                while len(buf) >= 2:
                    n = struct.unpack_from("<H", buf)[0]
                    if buf[2:4] == b"\xa1\x01":          # the app's literal-19 Wi-Fi frame: parse by internal lengths
                        sl, pl = buf[4], buf[5]; n = 5 + sl + pl
                    if len(buf) < 2 + n: break
                    f, buf = buf[2:2 + n], buf[2 + n:]
                    self.log.append(f)
                    await self.on_frame(f, w)
                await w.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass

    async def on_frame(self, f, w):
        W = lambda body: w.write(p.frame(body))
        if f[:4] == bytes([0xAA, 0, 0, 0xE1]): W(b"\xaa\x01")
        elif f[:2] == b"\xa0\x00": W(f)
        elif f[:2] == b"\xa0\x01": W(b"\xa0\x01" + (b"\x01" if f[2:].decode() == self.key else b"\x00"))
        elif f[:2] == b"\xa6\x02": W(b"\xa6\x02\x05\x08\x03\x04")
        elif f[:2] == b"\xa6\x01": w.write(self.status())
        elif f[:2] == b"\xa6\x0a": W(b"\xa6\x0a\xff")
        elif f[:3] == b"\xa6\x0d\x01": self.bt = 1
        elif f[:3] == b"\xa6\x0d\x00": self.bt = 0
        elif f[:3] == b"\xa6\x09\x01": self.on = 1
        elif f[:3] == b"\xa6\x09\x00": self.on = 0
        elif f == b"\xa5\x00\x01": W(self.listing())
        elif f == b"\xa5\xff":
            # Real hub: 20 s RF listen, no unsolicited list. The app then sends a5 00 01 (g()).
            await asyncio.sleep(0.05)
            self.extra = [["2e0001020399", 0xFF], ["0500deadbeef", 0xFF]]
        elif f[:2] == b"\xa5\x01":
            n = f[2]; slot = 20
            for i in range(n):
                k = f[7 + 6 * i: 13 + 6 * i].hex()
                self.extra = [e for e in self.extra if e[0] != k]; self.devs.append([k, slot]); slot += 1
        elif f[:2] == b"\xa5\x02":
            n = f[2]
            for i in range(n):
                k = f[5 + 6 * i: 11 + 6 * i].hex()
                gone = [d for d in self.devs if d[0] == k]
                self.devs = [d for d in self.devs if d[0] != k]
                self.extra += [[k, 0xFF] for _ in gone]
        elif f == b"\xa6\x0c":
            self.devs = []; W(b"\xab\x00\x01\x01\x01")
        elif f[:3] == b"\xa0\x02\x01":
            if self.pw_reply:
                self.key = f[3:].decode(); W(b"\xa0\x02\x01")
            else:
                W(b"\xa0\x02\x00")
        elif f[:2] == b"\xa1\x01": W(b"\xa1\x01" + bytes([self.wifi_result]))

    def frames_with(self, prefix):
        return [f for f in self.log if f.startswith(prefix)]


async def main():
    hub = Hub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", 18088)
    c = p.OOLClient("127.0.0.1", hub.key, 18088)
    unlock = lambda: p.DangerPermit(time.monotonic() + 60, True)
    DANGER_PREFIXES = [b"\xa6\x0c", b"\xa5\xff", b"\xa5\x01", b"\xa5\x02", b"\xa0\x02", b"\xa1", b"\xa6\xbb"]

    # ---- 1. locked: refused, nothing reaches the hub (not even a connection)
    conns0 = hub.conns
    for body in dangerous:
        try: await c.async_command([body]); sys.exit("sent while locked")
        except p.OOLBlockedFrame: pass
    for fn, args in ((c.async_scan, (None,)), (c.async_bind, (None, [K1])), (c.async_unbind, (None, [K1])),
                     (c.async_scan_and_bind_all, (None,)),
                     (c.async_reset_all, (None,)), (c.async_set_password, (None, "Abc12345")),
                     (c.async_wifi_join, (None, "net", "pw123456", 3))):
        try: await fn(*args); sys.exit(f"{fn.__name__} ran while locked")
        except p.OOLBlockedFrame: pass
    assert hub.conns == conns0, "locked calls must not even connect"
    assert not any(hub.frames_with(x) for x in DANGER_PREFIXES)
    print("locked: 6 builders + 6 client operations refused, hub saw 0 connections and 0 dangerous frames")

    # ---- 2. read-only device list
    dl = await c.async_read_devices()
    assert len(dl.bound) == 10 and dl.group == 0x1234 and len(dl.devices) == 11, (len(dl.bound), len(dl.devices))
    assert hub.frames_with(b"\xa5")[-1] == b"\xa5\x00\x01"
    print("read-only list ok: 10 paired, 11 known")

    # ---- 3. bluetooth: explicit on/off, verified via status
    st = await c.async_get_state(); assert st.bt_on is False
    st = await c.async_command([p.body_bluetooth(True)]); assert st.bt_on is True
    st = await c.async_command([p.body_bluetooth(False)]); assert st.bt_on is False
    assert hub.frames_with(b"\xa6\x0d") == [b"\xa6\x0d\x01", b"\xa6\x0d\x00"]
    print("bluetooth on/off ok (explicit frames)")

    # ---- 4. scan (bt on -> turned off first like the app), bind, unbind
    hub.bt = 1; hub.log.clear()
    res, bt_was_on = await c.async_scan(unlock(), wait=0.5)
    assert bt_was_on and hub.bt == 0 and len(res.devices) == 12
    order = [f for f in hub.log if f[:2] in (b"\xa6\x0d", b"\xa5\xff")]
    assert order == [b"\xa6\x0d\x00", b"\xa5\xff"], order
    assert hub.frames_with(b"\xa5\xff") == [p.body_scan()]
    # the list is requested after the listen window, like the app (MyApp.g)
    i_sc = hub.log.index(b"\xa5\xff")
    i_g = next(i for i, f in enumerate(hub.log) if i > i_sc and f == b"\xa5\x00\x01")
    assert i_g > i_sc
    print("scan ok: bluetooth turned off before a5 ff, then a5 00 01 after the listen window, list returned with new devices")
    # bind: must list first, rejects unknown / already paired
    for bad in (["ffffffffffff"], [hub.devs[0][0]]):
        try: await c.async_bind(unlock(), bad); sys.exit("bind accepted bad key")
        except p.OOLError as e: assert not isinstance(e, p.OOLBlockedFrame)
    hub.log.clear()
    res = await c.async_bind(unlock(), ["0500deadbeef"])
    assert len(res.bound) == 11
    binds = hub.frames_with(b"\xa5\x01")
    assert binds == [p.body_bind(0x1234, ["0500deadbeef"])], binds
    assert hub.log[hub.log.index(binds[0]) - 1] == b"\xa5\x00\x01"  # the list is read first, as the app does (MyApp.g)
    res = await c.async_unbind(unlock(), ["0500deadbeef"])
    assert len(res.bound) == 10
    assert hub.frames_with(b"\xa5\x02") == [p.body_unbind(0x1234, ["0500deadbeef"])]
    print("bind/unbind ok: list first, exact a5 01 / a5 02 frames, hub group used, bad keys refused before sending")

    # ---- 4b. scan_and_bind_all: OnScanClicked + OnBinAllClicked2
    hub.bt = 1
    hub.log.clear()
    out = await c.async_scan_and_bind_all(unlock(), wait=0.5)
    assert out["bluetooth_was_on"] is True
    assert hub.bt == 0
    assert hub.frames_with(b"\xa5\xff") == [p.body_scan()]
    binds = hub.frames_with(b"\xa5\x01")
    assert binds == [p.body_bind(0x1234, ["2e0001020399", "0500deadbeef"])], binds
    assert p.wire(binds[0]) == app_bind(0x1234, ["2e0001020399", "0500deadbeef"])
    assert not any(f.startswith(b"\xa6\x0d\x01") for f in hub.log)
    # order: bluetooth off, then scan, then bind (no a6 0d 01 after)
    i_bt = next(i for i, f in enumerate(hub.log) if f.startswith(b"\xa6\x0d\x00"))
    i_sc = hub.log.index(b"\xa5\xff")
    i_bi = hub.log.index(binds[0])
    i_g = next(i for i, f in enumerate(hub.log) if i > i_sc and f == b"\xa5\x00\x01")
    assert i_bt < i_sc < i_g < i_bi, (i_bt, i_sc, i_g, i_bi)
    assert out["already_paired"] == 10 and out["bound_keys"] == ["2e0001020399", "0500deadbeef"]
    assert len(out["devices"].bound) == 12
    print("scan_and_bind_all (unbound) ok: bt off first, one a5 01 with both keys in list order, bytes match the app, bt not restored")

    # all already paired: scan returns no unbound, no bind frame
    orig_on = hub.on_frame
    async def on_frame_bound_only(f, w):
        if f == b"\xa5\xff":
            hub.extra = []
            return
        await orig_on(f, w)
    hub.on_frame = on_frame_bound_only
    hub.log.clear()
    out3 = await c.async_scan_and_bind_all(unlock(), wait=5)
    assert out3["bound_keys"] == [] and not hub.frames_with(b"\xa5\x01")
    hub.on_frame = orig_on
    print("scan_and_bind_all (all already paired) ok: scan only, no bind frame")

    # firmware 5.6.3 and N<=5: first key, then the rest (OnBinAllClicked2 + Y3)
    async def on_frame_old(f, w):
        if f[:2] == b"\xa6\x02":
            w.write(p.frame(b"\xa6\x02\x05\x06\x03\x00"))
            return
        if f == b"\xa5\xff":
            for k in ("2e0001020399", "0500deadbeef", "0700aaaaaaaa"):
                hub.devs = [d for d in hub.devs if d[0] != k]
            hub.extra = [["2e0001020399", 0xFF], ["0500deadbeef", 0xFF], ["0700aaaaaaaa", 0xFF]]
            return
        await orig_on(f, w)
    hub.on_frame = on_frame_old
    c.version = None
    hub.log.clear()
    out4 = await c.async_scan_and_bind_all(unlock(), wait=5)
    binds = hub.frames_with(b"\xa5\x01")
    assert binds[0] == p.body_bind(0x1234, ["2e0001020399"]), binds
    assert binds[1] == p.body_bind(0x1234, ["0500deadbeef", "0700aaaaaaaa"]), binds
    assert p.wire(binds[0]) == app_bind(0x1234, ["2e0001020399"])
    assert p.wire(binds[1]) == app_bind(0x1234, ["0500deadbeef", "0700aaaaaaaa"])
    hub.on_frame = orig_on
    print("scan_and_bind_all (firmware 5.6.3, N=3) ok: first key then the rest, bytes match the app")

    # ---- 4c. scan does not return early: even if the hub pushed a list, we still g() after the wait
    orig_on = hub.on_frame
    async def on_frame_early(f, w):
        if f == b"\xa5\xff":
            hub.extra = [["aa00ea010001", 0xFF]]
            w.write(p.frame(hub.listing()))   # unsolicited, unlike the real hub
            return
        await orig_on(f, w)
    hub.on_frame = on_frame_early
    hub.log.clear()
    res, _ = await c.async_scan(unlock(), wait=0.5)
    assert b"\xa5\x00\x01" in hub.log
    # g() runs after the listen wait, so the list we keep is the a5 00 01 reply (same contents here)
    assert any(d["key"] == "aa00ea010001" and not d["bound"] for d in res.devices)
    # order: a5 ff, then later a5 00 01
    assert hub.log.index(b"\xa5\xff") < next(i for i,f in enumerate(hub.log) if f == b"\xa5\x00\x01")
    hub.on_frame = orig_on
    # drop the synthetic extra so later tests stay clean
    hub.extra = [e for e in hub.extra if e[0] != "aa00ea010001"]
    print("scan listen ok: a5 00 01 is always requested after the wait, even if a list arrived early")



    # ---- 5. reset all lights
    hub.log.clear()
    res = await c.async_reset_all(unlock(), settle=1.0)
    assert hub.frames_with(b"\xa6\x0c") == [b"\xa6\x0c"] and res is not None and len(res.bound) == 0
    assert hub.log[-1] == b"\xa5\x00\x01" or hub.frames_with(b"\xa5\x00\x01")
    hub.devs = [[f"{(i % 4) + 1:02x}00aabbcc{i:02x}", i] for i in range(10)]
    print("reset ok: a6 0c once, devices re-listed afterwards")

    # ---- 6. set password: success path updates client key; refusal path leaves key
    new = "Newpass99"
    await c.async_set_password(unlock(), new)
    assert c.key == new and hub.key == new
    st = await c.async_get_state()          # still works with the new key
    hub.pw_reply = False
    try: await c.async_set_password(unlock(), "Another77"); sys.exit("accepted refusal")
    except p.OOLError as e: assert "refused" in str(e)
    assert c.key == new
    for bad in ("short", "waytoolongpassword", "has space1", "uni\u00e9code1"):
        try: await c.async_set_password(unlock(), bad); sys.exit("bad pw accepted")
        except p.OOLError: pass
    hub.pw_reply = True
    print("set password ok: new key verified by re-auth, refusal keeps the old key, length/charset enforced")

    # ---- 7. wifi join: exact app bytes incl. literal length 19, results mapped
    hub.log.clear()
    ok = await c.async_wifi_join(unlock(), "MyHomeWifi", "hunter22hunter", 3)
    assert ok is True and hub.frames_with(b"\xa1\x01")[0] == p.body_wifi("MyHomeWifi", "hunter22hunter", 3)
    hub.wifi_result = 0
    assert (await c.async_wifi_join(unlock(), "ECHO", "7894561230", 3, wait=3)) is False
    print("wifi ok: a1 01 frame matches the app; hub join ok / failed mapped")

    # ---- 8. expired permit mid-flight is refused before sending
    old = p.DangerPermit(time.monotonic() + 0.2, True)
    await asyncio.sleep(0.3)
    n0 = hub.conns
    try: await c.async_reset_all(old); sys.exit("expired permit worked")
    except p.OOLBlockedFrame: pass
    assert hub.conns == n0
    print("expired permit refused with no connection")

    # ---- 8b. the hub is left alone between sessions (burst protection) and longer after a failure
    p.SESSION_GAP, p.FAILURE_GAP = 0.5, 1.2
    await c.async_get_state()
    t0 = time.monotonic(); await c.async_get_state(); await c.async_get_state(); took = time.monotonic() - t0
    assert took >= 0.9, took        # two more sessions, each preceded by a 0.5 s gap
    dead = p.OOLClient("127.0.0.1", "k", 18099)       # nothing listens: refused
    t0 = time.monotonic()
    try: await dead.async_get_state(attempts=2); sys.exit("dead hub answered")
    except p.OOLConnectionError: pass
    assert time.monotonic() - t0 >= 1.1                  # failure gap applied between attempts
    p.SESSION_GAP = p.FAILURE_GAP = 0.0
    print("session gap ok: >=0.5 s between sessions, longer backoff after a refused connect")

    # ---- 9. no firmware frame was ever sent in the whole run
    assert not hub.frames_with(b"\xa6\xbb") and not hub.frames_with(b"\xa6\x0b") and not hub.frames_with(b"\xa6\x08")
    srv.close(); await srv.wait_closed()
    print("ALL FAKE-HUB DANGER TESTS PASSED")

asyncio.run(main())
