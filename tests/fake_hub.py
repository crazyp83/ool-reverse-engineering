"""Stateful fake OOL hub shared by the offline tests (never touches a real hub)."""
import asyncio, struct, time
import sys
p = sys.modules["p"]


class Hub:
    """Stateful fake hub: theme/colour/power/music state that the status frame reports back."""

    def __init__(self):
        self.key = "testkey12"
        self.on, self.theme, self.effect = 1, 6, 1
        self.rgb, self.bright = (0, 0, 0), 100
        self.play_status, self.play_index, self.volume, self.mode = 0, 0, 19, 0
        self.log = []            # (t, body) for every non-handshake frame
        self.conns = 0
        self.refuse = False

    def status(self):
        b = bytearray(41); b[0] = 0xA6; b[1] = 1
        b[3], b[4], b[5], b[6] = self.mode, self.play_status, self.play_index, self.volume
        b[7:13] = bytes([0, 1, 2, 3, 4, 5]); b[13], b[14] = self.theme, self.effect
        b[15:18] = bytes(self.rgb); b[32] = self.bright; b[33] = self.on; b[35:41] = bytes([255] * 6)
        return p.frame(bytes(b))

    async def handle(self, r, w):
        if self.refuse:
            w.close(); return
        self.conns += 1
        buf = b""
        try:
            while True:
                d = await r.read(4096)
                if not d: break
                buf += d
                while len(buf) >= 2:
                    n = struct.unpack_from("<H", buf)[0]
                    if len(buf) < 2 + n: break
                    f, buf = buf[2:2 + n], buf[2 + n:]
                    self.on_frame(f, w)
                await w.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass

    def on_frame(self, f, w):
        W = lambda body: w.write(p.frame(body))
        if f[:4] == bytes([0xAA, 0, 0, 0xE1]): W(b"\xaa\x01"); return
        if f[:2] == b"\xa0\x00": W(f); return
        if f[:2] == b"\xa0\x01": W(b"\xa0\x01\x01"); return
        if f[:2] == b"\xa6\x02": W(b"\xa6\x02\x05\x08\x03\x04"); return
        if f[:2] == b"\xa6\x01": w.write(self.status()); return
        if f[:2] == b"\xa6\x0a": W(b"\xa6\x0a\xff"); return     # RSSI query (sent with each status read)
        if f[:1] == b"\xaf": return
        self.log.append((time.monotonic(), f))
        if f[:4] == b"\xaa\x00\x00\x02": self.theme, self.effect, self.on = f[4], f[5], 1
        elif f[:4] == b"\xaa\x00\x00\x03": self.rgb, self.bright, self.on = tuple(f[4:7]), f[10], 1
        elif f[:3] == b"\xa6\x09\x01": self.on = 1
        elif f[:3] == b"\xa6\x09\x00": self.on, self.play_status = 0, 0
        elif f[:5] == b"\xaa\x00\x00\x01\x01": self.play_status, self.play_index = 1, f[5]
        elif f[:5] == b"\xaa\x00\x00\x01\x02": self.play_status = 2
        elif f[:5] == b"\xaa\x00\x00\x01\x03": self.play_status = 3
        elif f[:5] == b"\xaa\x00\x00\x01\x04": self.volume = f[5]

    def look(self):
        # rgb/brightness are only part of the look in colour mode; a theme frame leaves them stale
        # and the hub has no stop frame, so "paused" counts as "not playing" (idle)
        playing = self.play_status in (1, 3)
        return dict(on=self.on, theme=self.theme, effect=self.effect,
                    playing=playing, idx=self.play_index if playing else None, vol=self.volume)


