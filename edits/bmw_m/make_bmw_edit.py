#!/usr/bin/env python3
"""BMW-M-Edit: Motion-Graphics plus selbst erzeugter Beat, ohne fremdes Material.

Aufbau nach stile/00_GRUNDREZEPT.md:
  0-1 s    Hook: dunkle Strasse, M-Streifen blitzen 1-2 Frames auf (Vorlage 01)
  1-5 s    Drehzahlmesser-HUD, Motor dreht hoch, Gangwechsel (Vorlage 03: HUD-Linien)
  5-7 s    Text-Karten Wort fuer Wort: NICHT / NUR / EIN / AUTO. (Vorlage 01)
  7-7.5 s  Begrenzer, rot
  7.5-8 s  Stille, Lichtschlitz
  8 s      DROP: BMW M + Streifen, Farbwechsel dunkel->hell (Vorlage 02)
  9-14 s   Beat-Schnitte alle 0,5 s, Collage-Uebergang (Vorlage 03)
  14-16 s  CRT-Look mit grossem Schriftzug (Vorlage 01)
  16-17 s  Streifen-Glitch-Zerfall + Tape-Stop
  17-20 s  Schwarz mit kleiner Signatur

Aufruf: python3 make_bmw_edit.py [ausgabe.mp4] [--preview SEK]
"""
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.signal import butter, sosfilt

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent.parent / "assets" / "fonts"
W, H, FPS, DUR = 1920, 1080, 30, 20.0
SR = 44100
SIGNATURE = "DVNCLIPS100"
LOGO = HERE.parent.parent / "assets" / "brand" / "logo.png"

LB = (0, 160, 226)    # M hellblau
DB = (40, 52, 140)    # M dunkelblau
RD = (226, 26, 34)    # M rot
WH = (245, 245, 245)
BK = (0, 0, 0)
HUD = (170, 200, 225)

_fonts = {}


def F(size, kind="a"):
    key = (int(size), kind)
    if key not in _fonts:
        name = "Anton-Regular.ttf" if kind == "a" else "ShareTechMono-Regular.ttf"
        _fonts[key] = ImageFont.truetype(str(FONTS / name), int(size))
    return _fonts[key]


# ---------------------------------------------------------------- Zeitachse

def rpm(t):
    """Drehzahl in 1000/min. Bild und Ton nutzen dieselbe Kurve."""
    if t < 1.0:
        return 0.9 + 2.0 * math.exp(-((t - 0.55) / 0.10) ** 2)
    if t < 3.0:
        return 1.6 + 5.4 * ((t - 1.0) / 2.0) ** 0.85
    if t < 5.0:
        return 4.6 + 2.6 * ((t - 3.0) / 2.0) ** 0.9
    if t < 7.0:
        return 5.0 + 2.2 * ((t - 5.0) / 2.0) ** 0.9
    if t < 7.5:
        return 6.95 + 0.25 * (0.5 + 0.5 * math.sin(2 * math.pi * 9 * (t - 7.0)))
    if t < 8.0:
        return 0.0
    if t < 16.0:
        return 5.6 + 1.5 * (((t - 8.0) % 2.0) / 2.0) ** 0.9
    return 0.0


def gear(t):
    return 1 if t < 3.0 else 2 if t < 5.0 else 3


def kmh(t):
    if t < 1.0:
        return 0.0
    return 190.0 * ((min(t, 7.5) - 1.0) / 6.5) ** 0.85


IMPACTS = [(3.0, 6), (5.0, 8), (5.5, 8), (6.0, 8), (6.5, 12), (8.0, 30)] + \
    [(8.5 + 0.5 * i, 7) for i in range(11)] + [(14.0, 18), (15.0, 10), (16.0, 12)]
FLASHES = [(3.0, 0.25), (8.0, 1.0), (11.0, 0.5), (14.0, 0.6)]


def shake_amp(t):
    return sum(a * math.exp(-(t - ti) * 14) for ti, a in IMPACTS if 0 <= t - ti < 0.5)


def flash_amt(t):
    return min(1.0, sum(a * math.exp(-(t - ti) * 9) for ti, a in FLASHES if 0 <= t - ti < 0.6))


# ---------------------------------------------------------------- Zeichnen

def text_c(d, xy, txt, size, fill, kind="a", anchor="mm"):
    d.text(xy, txt, font=F(size, kind), fill=fill, anchor=anchor)


def punch(t, t0, k=0.18):
    if t < t0:
        return 1.0
    return 1.0 + k * math.exp(-(t - t0) * 18)


def road(img, dist, line=(120, 140, 170), side=(60, 80, 110), streaks=None, horizon=0.52):
    d = ImageDraw.Draw(img)
    vx, hy = W / 2, H * horizon
    d.line([(0, hy), (W, hy)], fill=tuple(c // 3 for c in side), width=1)
    d.line([(vx, hy), (-W * 0.35, H)], fill=side, width=4)
    d.line([(vx, hy), (W * 1.35, H)], fill=side, width=4)
    for i in range(40):
        z = ((i * 1.5 - dist) % 60.0) + 0.6
        z2 = z + 0.75
        y1, y2 = hy + (H - hy) * 1.2 / z, hy + (H - hy) * 1.2 / z2
        if y1 > H * 1.5:
            continue
        w1, w2 = 46 / z, 46 / z2
        d.polygon([(vx - w1, y1), (vx + w1, y1), (vx + w2, y2), (vx - w2, y2)], fill=line)
    if streaks:
        rng = np.random.default_rng(7)
        for j in range(70):
            ang = rng.uniform(0, 2 * math.pi)
            ph = (rng.uniform(0, 1) + dist * 0.05 * rng.uniform(0.6, 1.4)) % 1.0
            r1 = 80 + (ph ** 2) * W
            r2 = r1 + 40 + 400 * ph ** 2
            col = streaks[j % len(streaks)]
            d.line([(vx + math.cos(ang) * r1, hy + math.sin(ang) * r1 * 0.6),
                    (vx + math.cos(ang) * r2, hy + math.sin(ang) * r2 * 0.6)],
                   fill=col, width=max(1, int(1 + 4 * ph)))
    return img


def hud(img, t, prog=1.0, accent=HUD):
    d = ImageDraw.Draw(img)
    m, L = 60, 70
    for (x, y, sx, sy) in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([(x, y), (x + sx * L, y)], fill=accent, width=2)
        d.line([(x, y), (x, y + sy * L)], fill=accent, width=2)
    p = max(0.0, min(1.0, prog))
    d.line([(m, 150), (m + (W - 2 * m) * p, 150)], fill=tuple(c // 2 for c in accent), width=1)
    d.line([(W - m, H - 150), (W - m - (W - 2 * m) * p, H - 150)], fill=tuple(c // 2 for c in accent), width=1)
    for gx in range(1, 12):
        x = gx * W / 12
        if gx / 12 < p:
            d.line([(x, 150), (x, 160)], fill=accent, width=1)
    text_c(d, (m + 10, 110), "M // PROJECT 01", 26, accent, "m", "lm")
    f = int(t * FPS)
    tc = f"00:00:{int(t):02d}:{f % FPS:02d}"
    text_c(d, (W - m - 10, 110), tc, 26, accent, "m", "rm")
    if int(t * 2) % 2 == 0:
        d.ellipse([W - m - 210, 98, W - m - 186, 122], fill=RD)
    text_c(d, (m + 10, H - 110), "S58 // 3,0 L // TWIN TURBO", 26, accent, "m", "lm")
    text_c(d, (W - m - 10, H - 110), f"GEAR {gear(t)}  ·  SPORT+", 26, accent, "m", "rm")


def tacho(img, t, red_mode=False):
    r_now = rpm(t)
    cx, cy, R = W / 2, H * 0.60, 360
    base = ImageDraw.Draw(img)
    glow = Image.new("RGB", (W, H), BK)
    g = ImageDraw.Draw(glow)

    def ang(r):
        return math.radians(150 + r / 8.0 * 240)

    ring = RD if red_mode else (90, 110, 140)
    base.arc([cx - R, cy - R, cx + R, cy + R], 150, 390, fill=ring, width=4)
    g.arc([cx - R, cy - R, cx + R, cy + R], 150 + 7.2 / 8 * 240, 390, fill=RD, width=18)
    base.arc([cx - R, cy - R, cx + R, cy + R], 150 + 7.2 / 8 * 240, 390, fill=RD, width=14)
    for k in range(0, 17):
        r = k * 0.5
        a = ang(r)
        major = k % 2 == 0
        r_in = R - (46 if major else 26)
        col = RD if r >= 7.2 else WH
        base.line([(cx + math.cos(a) * r_in, cy + math.sin(a) * r_in),
                   (cx + math.cos(a) * (R - 6), cy + math.sin(a) * (R - 6))], fill=col, width=5 if major else 2)
        if major:
            text_c(base, (cx + math.cos(a) * (R - 90), cy + math.sin(a) * (R - 90)), str(k // 2), 44, col, "a")
    a = ang(min(r_now, 8.0))
    tip = (cx + math.cos(a) * (R - 20), cy + math.sin(a) * (R - 20))
    tail = (cx - math.cos(a) * 40, cy - math.sin(a) * 40)
    pa = a + math.pi / 2
    w = 7
    poly = [(tail[0] + math.cos(pa) * w, tail[1] + math.sin(pa) * w), tip,
            (tail[0] - math.cos(pa) * w, tail[1] - math.sin(pa) * w)]
    needle_col = (255, 70, 40)
    g.polygon(poly, fill=needle_col)
    base.polygon(poly, fill=needle_col)
    base.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=(20, 20, 26), outline=WH, width=3)
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    out = Image.fromarray(np.clip(np.asarray(img, np.int16) + np.asarray(glow, np.int16), 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(out)
    text_c(d, (cx, cy + 120), f"{int(kmh(t)):3d}", 120, WH, "a")
    text_c(d, (cx, cy + 205), "KM/H", 30, HUD, "m")
    text_c(d, (cx, cy - 140), "x1000 /min", 26, HUD, "m")
    text_c(d, (cx + 250, cy + 150), str(gear(t)), 90, LB, "a")
    return out


def card(txt, size, fg, bg, t, t0, label=None, stripes=True):
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    text_c(d, (W / 2, H / 2), txt, size * punch(t, t0), fg, "a")
    if label:
        text_c(d, (90, 100), label, 26, fg if bg != BK else HUD, "m", "lm")
    if stripes:
        y = H - 120
        for i, c in enumerate([LB, DB, RD]):
            if c == bg:
                c = WH
            d.rectangle([W / 2 - 90 + i * 60, y, W / 2 - 40 + i * 60, y + 10], fill=c)
    return img


def m_stripes(img, prog, slant=0.55, width=150, x0=None):
    d = ImageDraw.Draw(img)
    dx = H * slant
    start = -3 * width - dx + prog * (W + 3 * width + dx) if x0 is None else x0
    for i, c in enumerate([LB, DB, RD]):
        x = start + i * width
        d.polygon([(x, H), (x + width, H), (x + width + dx, 0), (x + dx, 0)], fill=c)
    return img


_thumbs = None


def thumbs():
    global _thumbs
    if _thumbs is None:
        srcs = [card("6 ZYLINDER", 260, WH, DB, 99, 0), card("2 TURBOS", 260, LB, BK, 99, 0),
                card("1 GEFÜHL.", 260, WH, RD, 99, 0), tacho(Image.new("RGB", (W, H), BK), 6.9),
                road(Image.new("RGB", (W, H), BK), 33, WH, (200, 200, 200), [WH])]
        _thumbs = [s.convert("L").resize((300, 169)).convert("RGB") for s in srcs]
    return _thumbs


def collage(t, t0):
    rng = np.random.default_rng(3)
    paper = np.full((H, W, 3), 222, np.int16) + rng.integers(-10, 10, (H, W, 1))
    img = Image.fromarray(np.clip(paper, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    n = int((t - t0) * FPS / 2) + 1
    tiles = [(560, 250, 0), (880, 250, 1), (880, 440, 2), (1200, 440, 3), (560, 630, 4), (880, 630, -1), (1200, 630, -2)]
    lbl = ["ENGINE", "S58", "TURBO", "7200 /MIN", "TRACK", "", ""]
    for k, (x, y, src) in enumerate(tiles[:n]):
        if src >= 0:
            img.paste(thumbs()[src], (x, y))
        elif src == -1:
            d.rectangle([x, y, x + 300, y + 169], fill=BK)
        else:
            d.polygon([(x, y + 169), (x + 300, y + 169), (x + 300, y)], fill=BK)
            d.rectangle([x, y, x + 300, y + 169], outline=BK, width=3)
        if lbl[k]:
            d.line([(x + 300, y + 20), (x + 380, y + 20), (x + 420, y - 30), (x + 520, y - 30)], fill=(60, 60, 60), width=1)
            text_c(d, (x + 525, y - 30), lbl[k], 20, (40, 40, 40), "m", "lm")
    d.line([(300, 860), (520, 860), (560, 820), (1600, 820)], fill=(80, 80, 80), width=1)
    text_c(d, (420, 330), "M", 230, RD, "a")
    return img


def crt_content(t):
    k = int((t - 14.0) / 0.25) % 4
    img = Image.new("RGB", (W, H), BK)
    if k == 0:
        road(img, t * 40, WH, LB, [LB, WH, DB])
    elif k == 1:
        m_stripes(img, 0, x0=W * 0.25 + (t - 14) * 120)
    elif k == 2:
        img = tacho(img, 7.1, True)
    else:
        road(img, t * 40, WH, RD, [RD, WH])
    d = ImageDraw.Draw(img)
    text_c(d, (W / 2 + 6, H / 2 + 6), "BMW M", 330, BK, "a")
    text_c(d, (W / 2, H / 2), "BMW M", 330 * punch(t, 14.0 + 0.5 * int((t - 14.0) / 0.5), 0.06), WH, "a")
    return img


# ---------------------------------------------------------------- Effekte (numpy)

_yy, _xx = np.mgrid[0:H, 0:W]
_nx, _ny = (_xx - W / 2) / (W / 2), (_yy - H / 2) / (H / 2)
VIGNETTE = (1.0 - 0.45 * np.clip(_nx ** 2 * 0.6 + _ny ** 2 * 0.8, 0, 1))[..., None].astype(np.float32)
_se = np.abs(_nx / 0.93) ** 5 + np.abs(_ny / 0.88) ** 5
CRT_MASK = np.clip((1.0 - _se) * 12, 0, 1)[..., None].astype(np.float32)
SCAN = (1.0 - 0.28 * ((_yy % 4) < 2))[..., None].astype(np.float32)
_grng = np.random.default_rng(11)
GRAIN = [_grng.normal(0, 4, (H, W, 1)).astype(np.float32) for _ in range(6)]


def chroma(a, px):
    if px <= 0:
        return a
    out = a.copy()
    out[..., 0] = np.roll(a[..., 0], -px, axis=1)
    out[..., 2] = np.roll(a[..., 2], px, axis=1)
    return out


def block_glitch(a, seed, n=10, maxshift=120):
    rng = np.random.default_rng(seed)
    out = a.copy()
    for _ in range(n):
        y = rng.integers(0, H - 40)
        h = rng.integers(8, 70)
        out[y:y + h] = np.roll(a[y:y + h], int(rng.integers(-maxshift, maxshift)), axis=1)
    return out


def breakup(a, t):
    p = (t - 16.0)
    rng = np.random.default_rng(int(t * FPS / 2))
    out = np.zeros_like(a)
    band = 36
    for y in range(0, H, band):
        if rng.random() < p * 1.15:
            continue
        sh = int(rng.uniform(-1, 1) * p * 700)
        out[y:y + band] = np.roll(a[y:y + band], sh, axis=1)
    return out


# ---------------------------------------------------------------- Frame

def frame(t):
    fidx = int(round(t * FPS))
    img = Image.new("RGB", (W, H), BK)
    grade = None
    ca = 0
    post = None

    if t < 1.0:
        road(img, t * 3, (40, 55, 80), (25, 35, 55))
        d = ImageDraw.Draw(img)
        if t > 0.1:
            text_c(d, (W / 2, H * 0.82), "M // PROJECT 01", 26, (90, 110, 140), "m")
        for (a0, a1, x, y) in [(0.20, 0.267, 0.35, 0.40), (0.47, 0.50, 0.68, 0.55), (0.73, 0.80, 0.50, 0.45)]:
            if a0 <= t < a1:
                ov = Image.new("RGB", (W, H), BK)
                m_stripes(ov, 0, width=60, x0=W * x - 120)
                dd = ImageDraw.Draw(ov)
                text_c(dd, (W * x + 60, H * y), "M", 260, WH, "a")
                a = np.maximum(np.asarray(img), np.asarray(ov))
                post = ("glitch", fidx)
                img = Image.fromarray(a)
                ca = 10
        grade = (0.75, 0.85, 1.15)
    elif t < 5.0:
        road(img, (t - 1.0) ** 1.6 * 4, (50, 70, 100), (30, 45, 70))
        img = tacho(img, t)
        hud(img, t, (t - 1.0) / 1.5)
        grade = (0.85, 0.95, 1.1)
    elif t < 7.0:
        words = [("NICHT", WH), ("NUR", WH), ("EIN", WH), ("AUTO.", LB)]
        i = min(3, int((t - 5.0) / 0.5))
        txt, col = words[i]
        img = card(txt, 300, col, BK, t, 5.0 + i * 0.5, stripes=False)
    elif t < 7.5:
        road(img, 40 + (t - 7) * 30, (90, 30, 30), (70, 20, 20))
        img = tacho(img, t, True)
        hud(img, t, 1.0, accent=(240, 120, 110))
        if int(t * 18) % 2 == 0:
            a = np.asarray(img).astype(np.float32)
            a[..., 0] = np.minimum(255, a[..., 0] * 1.0 + 60)
            img = Image.fromarray(a.astype(np.uint8))
        ca = 6
    elif t < 8.0:
        p = (t - 7.5) / 0.5
        d = ImageDraw.Draw(img)
        half = W / 2 * p ** 2
        th = 1 + int(6 * max(0, p - 0.8) / 0.2)
        d.rectangle([W / 2 - half, H / 2 - th, W / 2 + half, H / 2 + th], fill=WH)
    elif t < 9.0:
        p = min(1.0, (t - 8.0) / 0.25)
        m_stripes(img, 0, width=170, x0=-900 + p * (W * 0.42 + 900))
        d = ImageDraw.Draw(img)
        s = punch(t, 8.0, 0.25) * punch(t, 8.5, 0.08)
        text_c(d, (W / 2 + 8, H / 2 + 8), "BMW M", 300 * s, BK, "a")
        text_c(d, (W / 2, H / 2), "BMW M", 300 * s, WH, "a")
        ca = int(14 * math.exp(-(t - 8.0) * 6))
    elif t < 10.5:
        cards = [("6 ZYLINDER", WH, DB, "ENGINE // S58"), ("2 TURBOS", LB, BK, "TWIN SCROLL"),
                 ("1 GEFÜHL.", WH, RD, "M")]
        i = int((t - 9.0) / 0.5)
        txt, fg, bg, lab = cards[i]
        img = card(txt, 260, fg, bg, t, 9.0 + i * 0.5, lab)
    elif t < 11.0:
        road(img, t * 30, WH, LB, [LB, WH, RD])
        d = ImageDraw.Draw(img)
        text_c(d, (W / 2, H * 0.22), "S58  ·  3,0 L  ·  REIHENSECHS", 64 * punch(t, 10.5, 0.1), WH, "a")
        ca = 4
    elif t < 11.5:
        img = collage(t, 11.0)
    elif t < 13.0:
        cards = [("FREUDE", BK, LB), ("AM", WH, BK), ("FAHREN.", WH, RD)]
        i = int((t - 11.5) / 0.5)
        txt, fg, bg = cards[i]
        img = card(txt, 320, fg, bg, t, 11.5 + i * 0.5)
    elif t < 14.0:
        road(img, t * 45, WH, LB, [LB, WH, DB, RD])
        d = ImageDraw.Draw(img)
        v = 190 + (250 - 190) * min(1.0, (t - 13.0) / 0.8)
        text_c(d, (W - 120, H - 300), f"{int(v)}", 170, WH, "a", "rm")
        text_c(d, (W - 120, H - 195), "KM/H", 34, LB, "m", "rm")
        hud(img, t, 1.0, accent=LB)
        ca = 5
    elif t < 16.0:
        img = crt_content(t)
        post = ("crt", None)
        ca = 9
    elif t < 17.0:
        img = crt_content(15.99 - (int(t * FPS) % 4) * 0.26)
        post = ("breakup", None)
        ca = 12
    else:
        d = ImageDraw.Draw(img)
        a = max(0.0, min(1.0, (t - 17.3) / 0.5)) * max(0.0, min(1.0, (20.0 - t) / 0.6))
        col = tuple(int(c * a) for c in WH)
        logo = Image.open(LOGO).convert("RGBA")
        lh = 520
        logo = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
        la = np.asarray(logo).astype(np.float32)
        la[..., 3] *= a
        img.paste(Image.fromarray(la.astype(np.uint8), "RGBA"), (int(W / 2 - logo.width / 2), int(H / 2 - 360)),
                  Image.fromarray(la[..., 3].astype(np.uint8)))
        d = ImageDraw.Draw(img)
        text_c(d, (W / 2, H / 2 + 250), SIGNATURE, 90, col, "a")
        for i, c in enumerate([LB, DB, RD]):
            cc = tuple(int(x * a) for x in c)
            d.rectangle([W / 2 - 75 + i * 52, H / 2 + 320, W / 2 - 35 + i * 52, H / 2 + 326], fill=cc)

    a = np.asarray(img).astype(np.float32)
    if post and post[0] == "glitch":
        a = block_glitch(a, post[1])
    if grade:
        a *= np.array(grade, np.float32)
    if post and post[0] in ("crt", "breakup"):
        a = chroma(a, ca)
        a *= SCAN
        a *= CRT_MASK
        if post[0] == "breakup":
            a = breakup(a, t)
        ca = 0
    a = chroma(a, ca)
    fl = flash_amt(t)
    if fl > 0:
        a = a + (255 - a) * fl
    a *= VIGNETTE
    a += GRAIN[fidx % len(GRAIN)]
    sa = shake_amp(t)
    if sa > 0.5:
        rng = np.random.default_rng(fidx)
        a = np.roll(a, (int(rng.uniform(-sa, sa)), int(rng.uniform(-sa, sa))), axis=(0, 1))
    return np.clip(a, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- Ton

def lp(x, fc, order=2):
    return sosfilt(butter(order, fc, "low", fs=SR, output="sos"), x)


def hp(x, fc, order=2):
    return sosfilt(butter(order, fc, "high", fs=SR, output="sos"), x)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], "band", fs=SR, output="sos"), x)


def place(buf, sig, t0, gain=1.0):
    i = int(t0 * SR)
    j = min(len(buf), i + len(sig))
    if i < len(buf):
        buf[i:j] += sig[: j - i] * gain


def envt(L):
    return np.arange(int(L * SR)) / SR


rng_a = np.random.default_rng(5)


def kick():
    t = envt(0.5)
    f = 45 + 120 * np.exp(-t * 32)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    s[:120] += rng_a.normal(0, 0.4, 120) * np.linspace(1, 0, 120)
    return np.tanh(1.6 * s)


def snare():
    t = envt(0.25)
    n = bp(rng_a.normal(0, 1, len(t)), 1200, 6000) * np.exp(-t * 20)
    return n * 0.9 + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30)


def hat(L=0.05):
    t = envt(L)
    return hp(rng_a.normal(0, 1, len(t)), 7000) * np.exp(-t * 90) * 0.5


def boom(L=1.4, f1=55, f2=32):
    t = envt(L)
    f = f2 + (f1 - f2) * np.exp(-t * 3)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.2)


def bass(f, L=0.48):
    t = envt(L)
    return np.tanh(2.2 * np.sin(2 * np.pi * f * t)) * np.exp(-t * 2.5) * np.minimum(1, t * 200)


def crash(L=2.2):
    t = envt(L)
    return hp(rng_a.normal(0, 1, len(t)), 3500) * np.exp(-t * 2.4)


def glitch_click():
    t = envt(0.05)
    return (np.sign(np.sin(2 * np.pi * 1300 * t)) * 0.5 + rng_a.normal(0, 0.5, len(t))) * np.exp(-t * 40)


def pop():
    t = envt(0.12)
    s = np.zeros(len(t))
    for _ in range(5):
        k = rng_a.integers(0, len(t) - 400)
        s[k:k + 400] += rng_a.normal(0, 1, 400) * np.exp(-np.arange(400) / 60)
    return lp(s, 3000)


def engine(tt):
    r = np.array([rpm(x) for x in tt[::64]])
    r = np.interp(np.arange(len(tt)), np.arange(0, len(tt), 64)[: len(r)], r)
    f0 = r * 1000 / 60 * 3
    ph = 2 * np.pi * np.cumsum(f0) / SR
    s = sum((1 / k ** 0.8) * np.sin(k * ph + 0.7 * k) for k in range(1, 11))
    s += 0.6 * np.sin(ph / 3) + 0.3 * np.sin(ph * 1.5)
    s = np.tanh(1.6 * s)
    noise = lp(rng_a.normal(0, 1, len(tt)), 1800) * 0.35
    s = lp(s + noise * (r / 7.2), 2600)
    amp = np.where(r > 0, 0.15 + 0.85 * (r / 7.2) ** 1.3, 0.0)
    for ts in (3.0, 5.0, 10.0, 12.0, 14.0):  # Gaswegnehmen vor dem Schalten
        m = (tt > ts - 0.06) & (tt < ts)
        amp[m] *= 0.25
    lim = (tt >= 7.0) & (tt < 7.5)
    amp[lim] *= (np.sin(2 * np.pi * 14 * tt[lim]) > -0.2)
    return s * amp


def make_audio(path):
    N = int(DUR * SR)
    tt = np.arange(N) / SR
    mix = np.zeros(N)

    eng = engine(tt)
    eng_gain = np.where(tt < 7.5, 0.16, 0.22)
    mix += eng * eng_gain

    pad = np.zeros(N)
    m = tt < 7.5
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * tt)
    for f, g in ((55, 1.0), (82.41, 0.6), (110, 0.35)):
        pad += g * np.sin(2 * np.pi * f * tt)
    pad *= (0.025 + 0.025 * lfo) * np.minimum(1, tt / 1.0)
    mix += np.where(m, pad, 0)

    for ts in (0.20, 0.47, 0.73):
        place(mix, glitch_click(), ts, 0.5)
    for ts in (3.0, 5.0):
        place(mix, pop(), ts - 0.04, 0.5)
    for ts in (5.0, 5.5, 6.0, 6.5):
        place(mix, boom(0.45, 70, 40), ts, 0.3)
        place(mix, hat(0.02), ts, 1.0)

    rs = (tt >= 5.0) & (tt < 7.5)
    x = (tt[rs] - 5.0) / 2.5
    riser = hp(rng_a.normal(0, 1, rs.sum()), 2000) * x ** 2 * 0.12
    fsw = 200 * (8 ** x)
    riser += np.sin(2 * np.pi * np.cumsum(fsw) / SR) * x ** 2 * 0.04
    mix[rs] += riser

    sw = (tt >= 7.8) & (tt < 8.0)
    xs = (tt[sw] - 7.8) / 0.2
    mix[sw] += hp(rng_a.normal(0, 1, sw.sum()), 1500) * xs ** 3 * 0.3

    beat = np.zeros(N)
    place(beat, crash(), 8.0, 0.5)
    place(beat, boom(1.8, 60, 30), 8.0, 1.0)
    notes = [55.0, 55.0, 65.41, 49.0]
    for i in range(18):
        tb = 8.0 + 0.5 * i
        place(beat, kick(), tb, 0.9)
        place(beat, bass(notes[i % 4]), tb, 0.45)
        if i % 2 == 1:
            place(beat, snare(), tb, 0.55)
        if tb >= 9.0:
            place(beat, hat(), tb + 0.25, 0.8)
        if tb >= 14.0:
            place(beat, hat(0.03), tb + 0.125, 0.5)
            place(beat, hat(0.03), tb + 0.375, 0.5)
    for ts in (9.0, 9.5, 10.0, 11.5, 12.0, 12.5):
        place(beat, boom(0.3, 90, 50), ts, 0.35)
    place(beat, crash(1.2), 11.0, 0.35)
    place(beat, crash(1.5), 14.0, 0.45)
    for ts in (10.0, 12.0, 14.0):
        place(beat, pop(), ts - 0.04, 0.35)
    beat += np.where(tt >= 7.5, eng * 0.22, 0)

    i16, i17 = int(16.0 * SR), int(17.0 * SR)
    seg_len = i17 - i16
    v = (1 - np.linspace(0, 1, seg_len)) ** 1.4
    pos = i16 + np.cumsum(v)
    tape = np.interp(pos, np.arange(N), beat) * np.linspace(1, 0.3, seg_len)
    beat[i16:i17] = tape
    beat[i17:] = 0
    mix += np.where(tt >= 8.0, beat, 0)
    mix[(tt >= 7.5) & (tt < 7.8)] *= 0.0

    place(mix, boom(2.5, 50, 28), 17.0, 0.7)
    tail = tt >= 17.0
    mix[tail] += (0.06 * np.sin(2 * np.pi * 55 * tt[tail]) * np.exp(-(tt[tail] - 17.0) * 0.9))
    mix *= np.minimum(1, (DUR - tt) / 1.0)

    mix = hp(mix, 25)
    mix = np.tanh(mix * 1.4)
    mix = mix / np.max(np.abs(mix)) * 0.93
    st = np.stack([mix, mix], axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- Main

def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else HERE / "bmw_m_edit.mp4"
    preview = None
    if "--preview" in sys.argv:
        preview = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1].split(",")]
    if preview:
        for t in preview:
            Image.fromarray(frame(t)).save(out.parent / f"preview_{t:05.2f}.png")
        return
    wav = out.with_suffix(".wav")
    make_audio(wav)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "14M", "-bufsize", "28M",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(DUR * FPS)
    for i in range(n):
        p.stdin.write(frame(i / FPS).tobytes())
        if i % 60 == 0:
            print(f"frame {i}/{n}", flush=True)
    p.stdin.close()
    p.wait()
    wav.unlink()
    print("fertig:", out)


if __name__ == "__main__":
    main()
