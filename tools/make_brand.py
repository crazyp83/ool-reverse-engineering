#!/usr/bin/env python3
"""Draw the original brand images for the integration (icon, logo, 2x and dark variants).

Pure Pillow, no outside artwork: a drooping string of lights and a musical note.
Run:  python3 tools/make_brand.py   (writes custom_components/ool/brand/*.png)
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / "custom_components" / "ool" / "brand"
NAVY, NAVY2 = (18, 21, 38), (30, 34, 62)
WIRE = (120, 128, 160)
COLORS = [(235, 64, 64), (255, 168, 0), (48, 200, 110), (60, 140, 255), (200, 90, 240)]
GOLD = (255, 214, 120)
SS = 4  # supersampling


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def glow_layer(size, pos, radius, color, alpha=170):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([pos[0]-radius, pos[1]-radius, pos[0]+radius, pos[1]+radius], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(radius * 0.55))


def catenary(p0, p1, sag, n=60):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = p0[0] + (p1[0] - p0[0]) * t
        y = p0[1] + (p1[1] - p0[1]) * t + sag * 4 * t * (1 - t)
        pts.append((x, y))
    return pts


def bulb(img, d, x, y, r, color):
    """A hanging bulb: socket, glass and a soft glow."""
    img.alpha_composite(glow_layer(img.size, (x, y + r * 1.5), r * 2.1, color))
    sw, sh = r * 0.7, r * 0.8
    d.rounded_rectangle([x - sw / 2, y - sh * 0.2, x + sw / 2, y + sh], radius=sw * 0.2, fill=(70, 76, 100))
    cy = y + sh + r * 0.55
    d.ellipse([x - r, cy - r * 1.15, x + r, cy + r * 1.15], fill=color)
    d.ellipse([x - r * 0.45, cy - r * 0.8, x - r * 0.05, cy - r * 0.35], fill=(255, 255, 255, 120))


def bezier(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        u = i / n
        out.append(tuple((1-u)**3*a + 3*(1-u)**2*u*b + 3*(1-u)*u**2*c + u**3*e
                         for a, b, c, e in zip(p0, p1, p2, p3)))
    return out


def draw_note(img, d, cx, cy, h, color):
    """An eighth note filling a box h tall, centred on (cx, cy): tilted head, stem, curved flag."""
    rx, ry = h * 0.19, h * 0.14
    hx, hy = cx - h * 0.12, cy + h * 0.34
    pad = int(rx * 2.4)
    head = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(head).ellipse([pad - rx, pad - ry, pad + rx, pad + ry], fill=color)
    head = head.rotate(22, resample=Image.BICUBIC)
    img.alpha_composite(head, (int(hx - pad), int(hy - pad)))
    sx, top = hx + rx * 0.86, cy - h * 0.5
    sw = h * 0.045
    d.rectangle([sx - sw, top, sx, hy], fill=color)
    outer = bezier((sx - sw, top), (sx + h * 0.02, top + h * 0.10), (sx + h * 0.30, top + h * 0.16), (sx + h * 0.20, top + h * 0.46))
    inner = bezier((sx + h * 0.20, top + h * 0.46), (sx + h * 0.26, top + h * 0.28), (sx + h * 0.04, top + h * 0.27), (sx - sw, top + h * 0.22))
    d.polygon(outer + inner, fill=color)


def icon(size):
    s = size * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.22, fill=NAVY)
    d.rounded_rectangle([s * 0.02, s * 0.02, s * 0.98, s * 0.98], radius=s * 0.2, outline=NAVY2, width=int(s * 0.012))
    # string of lights across the top
    pts = catenary((s * 0.06, s * 0.14), (s * 0.94, s * 0.14), s * 0.14)
    d.line(pts, fill=WIRE, width=max(2, int(s * 0.008)))
    for i, c in enumerate(COLORS):
        t = (i + 0.7) / (len(COLORS) + 0.4)
        x, y = pts[int(t * (len(pts) - 1))]
        bulb(img, d, x, y, s * 0.052, c)
    # the note, glowing warm
    img.alpha_composite(glow_layer(img.size, (s * 0.5, s * 0.66), s * 0.2, GOLD, 70))
    d = ImageDraw.Draw(img)
    draw_note(img, d, s * 0.5, s * 0.67, s * 0.46, (255, 244, 220))
    return img.resize((size, size), Image.LANCZOS)


def logo(w, h):
    s_w, s_h = w * SS, h * SS
    img = Image.new("RGBA", (s_w, s_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s_w - 1, s_h - 1], radius=s_h * 0.14, fill=NAVY)
    pts = catenary((s_w * 0.04, s_h * 0.12), (s_w * 0.96, s_h * 0.12), s_h * 0.16)
    d.line(pts, fill=WIRE, width=max(2, int(s_h * 0.012)))
    cols = COLORS * 2
    n = 9
    for i in range(n):
        t = (i + 0.6) / (n + 0.2)
        x, y = pts[int(t * (len(pts) - 1))]
        bulb(img, d, x, y, s_h * 0.05, cols[i % len(COLORS)])
    d = ImageDraw.Draw(img)
    draw_note(img, d, s_w * 0.10, s_h * 0.66, s_h * 0.40, (255, 244, 220))
    d = ImageDraw.Draw(img)
    x0, avail = s_w * 0.20, s_w * 0.76
    size = int(s_h * 0.2)
    while font(size).getlength("Orchestra of Lights") > avail:
        size -= 2
    d.text((x0, s_h * 0.56), "Orchestra of Lights", font=font(size), fill=(255, 244, 220), anchor="lm")
    sub = "UNOFFICIAL  \u00b7  FOR HOME ASSISTANT"
    size2 = int(s_h * 0.09)
    while font(size2).getlength(sub) > avail:
        size2 -= 2
    d.text((x0, s_h * 0.76), sub, font=font(size2), fill=(160, 170, 210), anchor="lm")
    return img.resize((w, h), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    icon(256).save(OUT / "icon.png", optimize=True)
    icon(512).save(OUT / "icon@2x.png", optimize=True)
    logo(512, 256).save(OUT / "logo.png", optimize=True)
    logo(1024, 512).save(OUT / "logo@2x.png", optimize=True)
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))
