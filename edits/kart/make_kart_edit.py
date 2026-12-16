#!/usr/bin/env python3
"""Go-Kart-Duell: zwei eigene Clips -> TikTok 1080x1920, ca. 39 s, eigener Phonk-Beat.

Aufruf:
  python3 make_kart_edit.py CLIP_POV.mov CLIP_VERTIKAL.mp4 [ausgabe.mp4] [--preview t1,t2,...]

CLIP_POV:       Fahrt aus Fahrersicht, quer (848x478)
CLIP_VERTIKAL:  9:16-Clip mit Unschaerfe-Rand, innen Helm/Boxengasse (Innenbild y 357-923)

Ablauf (130 BPM, 1 Takt = 1,85 s):
  Beat 0-3    Cold Open: Seite-an-Seite-Duell, Hook "ICH VS. MEIN KOLLEGE"
  Beat 3-4    Rewind-Effekt
  Beat 4-12   Helm, Boxengasse, Text-Karten, Beat gefiltert
  Beat 12-16  Startampel: 4 rote Lichter auf den Beat
  Beat 16     DROP: Lichter aus, GO, Schnitte im Takt
  Beat 44-52  Breakdown: Zeitlupe in die Kehre, "DANN KAM DIESE KURVE."
  Beat 52     2. DROP: Seite an Seite
  Beat 72-84  Verfolgung, Freeze-Frame "WER GEWINNT?"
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
FONT = HERE.parent.parent / "assets" / "fonts" / "Anton-Regular.ttf"
W, H, FPS, SR = 1080, 1920, 30, 44100
BPM = 130
B = 60.0 / BPM
YEL = (255, 196, 0)
CYA = (0, 229, 255)
WH = (255, 255, 255)
RED = (255, 30, 40)

# (quelle, start, ende, beats, optionen)  reverse = rueckwaerts
SHOTS = [
    ("A", 37.90, 39.20, 3, {"flash": 1, "shake": 18, "zoom": 1.08, "hook": True}),
    ("A", 39.20, 36.20, 1, {"rewind": True}),
    ("B", 0.60, 3.00, 4, {"grade": "dim", "cards": [(0, "RACE"), (2, "DAY.")]}),
    ("B", 3.00, 5.00, 4, {"grade": "dim", "whip": True, "cards": [(0, "2 FAHRER."), (2, "1 STRECKE.")]}),
    ("B", 5.00, 6.40, 4, {"grade": "dark", "lights": True}),
    ("A", 1.00, 3.00, 4, {"flash": 1, "shake": 26, "punch": 0.15, "go": True}),
    ("A", 26.00, 28.00, 4, {"whip": True, "shake": 8}),
    ("A", 44.00, 46.00, 4, {"whip": True, "flash": 0.4, "shake": 10}),
    ("A", 58.50, 60.50, 4, {"whip": True, "shake": 8}),
    ("A", 22.00, 26.00, 8, {"whip": True, "cards": [(0, "NÄHER."), (2, "NÄHER."), (4, "NÄHER."), (6, "NÄHER.")],
                             "grow": True}),
    ("A", 84.00, 86.00, 4, {"whip": True, "shake": 10}),
    ("A", 36.20, 37.90, 8, {"grade": "slow", "cards": [(0, "DANN"), (2, "KAM"), (4, "DIESE"), (6, "KURVE.")],
                            "zoomramp": 1.18}),
    ("A", 37.90, 39.40, 4, {"flash": 1, "shake": 28, "punch": 0.15, "top": "SEITE AN SEITE"}),
    ("A", 39.40, 41.20, 4, {"whip": True, "shake": 8, "top": "SEITE AN SEITE"}),
    ("A", 6.00, 8.00, 4, {"whip": True, "flash": 0.4, "shake": 10}),
    ("A", 70.00, 72.00, 4, {"whip": True}),
    ("A", 88.60, 90.40, 4, {"whip": True, "shake": 10}),
    ("A", 95.50, 99.50, 8, {"whip": True, "cards": [(4, "WER"), (6, "GEWINNT?")]}),
    ("A", 99.50, 99.50, 4, {"freeze": True}),
]

_fc = {}


def F(size):
    size = int(size)
    if size not in _fc:
        _fc[size] = ImageFont.truetype(str(FONT), size)
    return _fc[size]


def text(d, xy, s, size, fill, stroke=None, anchor="mm"):
    d.text(xy, s, font=F(size), fill=fill, anchor=anchor,
           stroke_width=int(stroke if stroke is not None else max(4, size // 14)), stroke_fill=(0, 0, 0))


# ---------------------------------------------------------------- Quellen laden

def read_frames(path, start, end, crop=None):
    s, e = min(start, end), max(start, end)
    vf = [f"fps={FPS}"]
    if crop:
        vf.append(f"crop={crop}")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    w, h = int(probe[0]), int(probe[1])
    if crop:
        w, h = [int(x) for x in crop.split(":")[:2]]
    dur = max(e - s, 1.0 / FPS)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{s:.3f}", "-t", f"{dur + 0.1:.3f}", "-i", path,
                          "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (w * h * 3)
    return np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3)


# ---------------------------------------------------------------- Bildaufbau

_yy, _xx = np.mgrid[0:H, 0:W]
VIG = (1.0 - 0.5 * np.clip(((_xx - W / 2) / (W / 2)) ** 2 * 0.5 + ((_yy - H / 2) / (H / 2)) ** 2 * 0.6, 0, 1))
VIG = VIG[..., None].astype(np.float32)


def compose(src, zoom=1.0, grade=None, dy=0):
    im = Image.fromarray(src)
    w, h = im.size
    sc = max(W / w * 0.4, H / h * 0.4) * 0.25
    small = im.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.BILINEAR)
    bg = small.filter(ImageFilter.GaussianBlur(3))
    s2 = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * s2) + 2, int(bg.height * s2) + 2), Image.BILINEAR)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    canvas = np.asarray(bg).astype(np.float32) * 0.42

    fw = int(W * (1.6 if w / h > 1.5 else 1.32) * zoom)
    fh = int(h * fw / w)
    fg = im.resize((fw, fh), Image.BICUBIC).filter(ImageFilter.UnsharpMask(2, 70, 2))
    x0 = (fw - W) // 2
    fg = fg.crop((x0, 0, x0 + W, fh))
    max_h = int(H * 0.62) if h < w else int(H * 0.60)
    if fh > max_h:
        y0 = (fh - max_h) // 2
        fg = fg.crop((0, y0, W, y0 + max_h))
        fh = max_h
    fga = np.asarray(fg).astype(np.float32)
    top = (H - fh) // 2 + dy
    t0, t1 = max(0, top), min(H, top + fh)
    canvas[t0:t1] = fga[t0 - top:t1 - top]

    a = canvas
    a = (a - 128) * 1.12 + 128
    g = a.mean(axis=2, keepdims=True)
    a = g + (a - g) * 1.25
    a[..., 2] *= 1.04
    if grade == "dim":
        a = g + (a - g) * 0.6
        a *= 0.85
    elif grade == "dark":
        a *= 0.45
    elif grade == "slow":
        a = g + (a - g) * 0.75
        a[..., 2] *= 1.1
    return a, top, fh


def whip_blur(a, amount):
    if amount <= 0:
        return a
    n = 7
    step = int(amount * 18)
    acc = np.zeros_like(a)
    for k in range(n):
        acc += np.roll(a, (k - n // 2) * step, axis=1)
    return acc / n


def chroma(a, px):
    if px <= 0:
        return a
    out = a.copy()
    out[..., 0] = np.roll(a[..., 0], -px, axis=1)
    out[..., 2] = np.roll(a[..., 2], px, axis=1)
    return out


def vhs(a, seed):
    rng = np.random.default_rng(seed)
    out = a.copy()
    for _ in range(14):
        y = int(rng.integers(0, H - 30))
        h = int(rng.integers(4, 30))
        out[y:y + h] = np.roll(a[y:y + h], int(rng.integers(-90, 90)), axis=1) * 1.15
    out += rng.normal(0, 14, (H, 1, 1)).astype(np.float32)
    return out


def draw_lights(img, n_on, top):
    d = ImageDraw.Draw(img)
    cy = top - 150 if top > 330 else 300
    for i in range(4):
        cx = W / 2 + (i - 1.5) * 190
        r = 62
        d.ellipse([cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10], fill=(18, 18, 22))
        if i < n_on:
            glow = Image.new("RGB", (W, H), (0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.ellipse([cx - r * 1.6, cy - r * 1.6, cx + r * 1.6, cy + r * 1.6], fill=(200, 0, 0))
            glow = glow.filter(ImageFilter.GaussianBlur(30))
            arr = np.clip(np.asarray(img, np.int16) + np.asarray(glow, np.int16), 0, 255).astype(np.uint8)
            img.paste(Image.fromarray(arr))
            d = ImageDraw.Draw(img)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=RED)
        else:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(45, 12, 14))
    return img


# ---------------------------------------------------------------- Zeitleiste

def build_timeline():
    tl, beat = [], 0
    for sh in SHOTS:
        tl.append((beat, sh))
        beat += sh[3]
    return tl, beat


TIMELINE, TOTAL_BEATS = build_timeline()
DUR = TOTAL_BEATS * B
NFRAMES = int(round(DUR * FPS))


def shot_at(t):
    for i, (b0, sh) in enumerate(TIMELINE):
        if t < (b0 + sh[3]) * B or i == len(TIMELINE) - 1:
            return i, b0, sh
    return len(TIMELINE) - 1, TIMELINE[-1][0], TIMELINE[-1][1]


class Sources:
    def __init__(self, a_path, b_path):
        self.paths = {"A": a_path, "B": b_path}
        self.crop = {"A": None, "B": "720:564:0:358"}
        self.cache = {}

    def frames(self, idx):
        if idx not in self.cache:
            src, s, e, _, opt = SHOTS[idx]
            if opt.get("freeze"):
                s, e = e - 0.2, e
            self.cache = {k: v for k, v in self.cache.items() if abs(k - idx) <= 1}
            self.cache[idx] = read_frames(self.paths[src], s, e, self.crop[src])
        return self.cache[idx]


def render_frame(srcs, fi):
    t = fi / FPS
    idx, b0, sh = shot_at(t)
    src, s, e, nb, opt = sh
    st = b0 * B
    lt = t - st
    sd = nb * B
    p = lt / sd
    frames = srcs.frames(idx)
    n = len(frames)
    if opt.get("freeze"):
        k = n - 1
    elif e < s:
        k = int((1 - p) * (n - 1))
    else:
        k = int(p * (n - 1))
    k = max(0, min(n - 1, k))

    zoom = opt.get("zoom", 1.0)
    if opt.get("punch"):
        zoom *= 1 + opt["punch"] * math.exp(-lt * 6)
    if opt.get("zoomramp"):
        zoom *= 1 + (opt["zoomramp"] - 1) * p
    if opt.get("freeze"):
        zoom *= 1 + 0.06 * p
    a, top, fh = compose(frames[k], zoom, opt.get("grade"))

    ca = 0
    if opt.get("rewind"):
        a = vhs(a, fi)
        a = (a - a.mean(axis=2, keepdims=True)) * 0.4 + a.mean(axis=2, keepdims=True)
        ca = 10
    if opt.get("whip") and lt < 0.13:
        a = whip_blur(a, 1 - lt / 0.13)
        ca = 6
    nxt = idx + 1 < len(TIMELINE) and TIMELINE[idx + 1][1][4].get("whip")
    if nxt and sd - lt < 0.1:
        a = whip_blur(a, 1 - (sd - lt) / 0.1)
        ca = 6
    if opt.get("flash") and lt < 0.25:
        ca = max(ca, int(14 * (1 - lt / 0.25)))

    a = chroma(a, ca)
    a *= VIG
    fl = opt.get("flash", 0) * math.exp(-lt * 12) if opt.get("flash") else 0
    if opt.get("freeze") and lt < 0.2:
        fl = max(fl, 1 - lt / 0.2)
    if fl > 0.01:
        a = a + (255 - a) * min(1, fl)
    sh_amt = opt.get("shake", 0) * math.exp(-lt * 7)
    beat_in_shot = lt / B
    if b0 >= 16 and not opt.get("grade") and not opt.get("freeze"):
        sh_amt += 4 * math.exp(-(beat_in_shot % 1) * B * 14)
    if sh_amt > 0.5:
        rng = np.random.default_rng(fi)
        a = np.roll(a, (int(rng.uniform(-sh_amt, sh_amt)), int(rng.uniform(-sh_amt, sh_amt))), axis=(0, 1))

    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    fg_top, fg_bot = (H - fh) // 2, (H - fh) // 2 + fh
    cap_y = min(fg_bot + 110, 1430)
    top_y = max(fg_top - 120, 330)

    if opt.get("hook"):
        sc = 1 + 0.2 * math.exp(-lt * 14)
        text(d, (W / 2, top_y - 40), "ICH VS.", 110 * sc, WH)
        text(d, (W / 2, top_y + 80), "MEIN KOLLEGE", 110 * sc, YEL)
    if opt.get("rewind"):
        cx, cy = W / 2 - 60, H / 2
        for k2 in range(2):
            x = cx + k2 * 90
            d.polygon([(x + 70, cy - 60), (x + 70, cy + 60), (x - 20, cy)], fill=WH)
        text(d, (W / 2, cy + 130), "VON VORN", 70, WH)
    if opt.get("top"):
        text(d, (W / 2, top_y + 20), opt["top"], 105, YEL)
    if opt.get("cards"):
        active = [c for c in opt["cards"] if c[0] <= beat_in_shot]
        if active:
            cb, word = active[-1]
            ci = opt["cards"].index((cb, word))
            dt = lt - cb * B
            size = 150 * (1 + 0.25 * math.exp(-dt * 16))
            if opt.get("grow"):
                size *= 1 + 0.18 * ci
            col = YEL if ci % 2 == 0 else CYA
            text(d, (W / 2, cap_y), word, size, col)
    if opt.get("lights"):
        n_on = min(4, int(beat_in_shot) + 1)
        img = draw_lights(img, n_on, fg_top)
        d = ImageDraw.Draw(img)
        text(d, (W / 2, cap_y), "READY?", 130, WH)
    if opt.get("go") and beat_in_shot < 1.0:
        sc = 1 + 0.4 * math.exp(-lt * 10)
        text(d, (W / 2, H / 2), "GO!", 300 * sc, (60, 255, 110), stroke=16)
    if opt.get("freeze"):
        sc = 1 + 0.25 * math.exp(-lt * 10)
        text(d, (W / 2, top_y - 40), "WER", 140 * sc, WH)
        text(d, (W / 2, top_y + 110), "GEWINNT?", 140 * sc, YEL)
        if beat_in_shot >= 1:
            text(d, (W / 2, cap_y), "SCHREIB'S IN DIE KOMMENTARE", 64, WH)

    d.rectangle([0, H - 12, int(W * t / DUR), H], fill=YEL)
    return np.asarray(img)


# ---------------------------------------------------------------- Musik (selbst erzeugt)

def bq(x, kind, f, order=2):
    return sosfilt(butter(order, f, kind, fs=SR, output="sos"), x)


rng = np.random.default_rng(9)


def env(L):
    return np.arange(int(L * SR)) / SR


def put(buf, sig, t0, g=1.0):
    i = int(t0 * SR)
    if i >= len(buf) or i < 0:
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * g


def kick():
    t = env(0.4)
    f = 48 + 140 * np.exp(-t * 35)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8)
    s[:100] += rng.normal(0, 0.5, 100) * np.linspace(1, 0, 100)
    return np.tanh(2.5 * s)


def clap():
    t = env(0.3)
    n = bq(rng.normal(0, 1, len(t)), "band", [900, 5000])
    e = np.exp(-t * 18)
    for off in (0.0, 0.011, 0.022):
        e += 0.6 * np.exp(-np.clip(t - off, 0, None) * 120) * (t >= off)
    return n * e * 0.6


def hat(L=0.045, g=0.35):
    t = env(L)
    return bq(rng.normal(0, 1, len(t)), "high", 7500) * np.exp(-t * 80) * g


def cowbell(f, L=0.28):
    t = env(L)
    s = np.sign(np.sin(2 * np.pi * f * t)) + np.sign(np.sin(2 * np.pi * f * 1.48 * t))
    s = bq(s, "band", [500, 4000])
    return s * np.exp(-t * 11) * 0.35


def b808(f, L):
    t = env(L)
    fr = f * (1 + 0.6 * np.exp(-t * 40))
    s = np.sin(2 * np.pi * np.cumsum(fr) / SR)
    s = np.tanh(3.5 * s) * np.exp(-t * 1.2) * np.minimum(1, t * 300)
    return s * 0.55


def boom(L=1.6):
    t = env(L)
    f = 30 + 40 * np.exp(-t * 3)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2)


def crash(L=1.8):
    t = env(L)
    return bq(rng.normal(0, 1, len(t)), "high", 4000) * np.exp(-t * 2.3) * 0.4


def whoosh(L=0.35):
    t = env(L)
    x = t / L
    n = rng.normal(0, 1, len(t))
    lo = bq(n, "band", [300, 1500])
    hi = bq(n, "band", [1500, 6000])
    return (lo * (1 - x) + hi * x) * np.sin(np.pi * x) ** 2 * 0.5


def beep(f=880, L=0.25):
    t = env(L)
    return np.sin(2 * np.pi * f * t) * np.minimum(1, (L - t) * 60) * 0.35


def make_music(path):
    N = int((DUR + 0.2) * SR)
    drums = np.zeros(N)
    music = np.zeros(N)
    fx = np.zeros(N)
    s16 = B / 4
    mel = {0: 554.4, 3: 554.4, 6: 493.9, 8: 440.0, 11: 440.0, 14: 370.0,
           16: 554.4, 19: 554.4, 22: 659.3, 24: 554.4, 27: 493.9, 30: 440.0}
    roots = [46.25, 46.25, 55.0, 41.2]

    def full(beat_from, beat_to, intensity=1.0):
        for b in range(beat_from, beat_to):
            bar_pos = b % 4
            t0 = b * B
            for k in range(4):
                pos16 = bar_pos * 4 + k
                tt = t0 + k * s16
                if pos16 in (0, 6, 8):
                    put(drums, kick(), tt, 0.9)
                if pos16 in (4, 12):
                    put(drums, clap(), tt, 0.8)
                if k % 2 == 0 or (b % 8 == 7):
                    put(drums, hat(), tt, 0.9 if k % 2 == 0 else 0.6)
                m = ((b % 8) * 4 + k)
                if m in mel:
                    put(music, cowbell(mel[m]), tt, intensity)
            if bar_pos == 0:
                put(music, b808(roots[(b // 4) % 4], B * 2.5), t0, 1.0)
            if bar_pos == 2:
                put(music, b808(roots[(b // 4) % 4], B * 1.4), t0 + s16 * 2, 0.8)

    # Cold Open laut
    full(0, 3)
    # Rewind: Band rueckwaerts
    t = env(B)
    fr = 900 * (1 - t / B) + 150
    rew = np.sin(2 * np.pi * np.cumsum(fr) / SR) * 0.25 + bq(rng.normal(0, 1, len(t)), "band", [800, 4000]) * 0.3
    put(fx, rew * np.linspace(1, 0.2, len(t)), 3 * B)
    # Intro gefiltert (Beat 4-12) + Startampel (12-16)
    intro = np.zeros(N)
    for b in range(4, 16):
        for k in range(4):
            m = ((b % 8) * 4 + k)
            if m in mel:
                put(intro, cowbell(mel[m]), b * B + k * s16, 1.0)
        if b % 4 == 0:
            put(intro, b808(roots[(b // 4) % 4], B * 3) * 0.6, b * B)
    i0, i1 = int(4 * B * SR), int(16 * B * SR)
    seg = bq(intro[i0:i1], "low", 900)
    seg *= np.linspace(0.6, 1.0, len(seg))
    music[i0:i1] += seg
    for b in (12, 13, 14, 15):
        put(fx, beep(660), b * B, 1.0)
    rs = np.arange(int(12 * B * SR), int(16 * B * SR))
    x = (rs - rs[0]) / len(rs)
    fx[rs] += bq(rng.normal(0, 1, len(rs)), "high", 1500) * x ** 2 * 0.25
    # DROP 1
    put(fx, boom(), 16 * B, 1.0)
    put(fx, crash(), 16 * B, 1.0)
    put(fx, beep(1320, 0.5), 16 * B, 0.8)
    full(16, 44)
    # Breakdown 44-52
    bd = np.zeros(N)
    for b in range(44, 52):
        if b % 2 == 0:
            put(bd, kick(), b * B, 0.6)
            put(bd, kick(), b * B + 0.18, 0.35)
        for k in range(4):
            m = ((b % 8) * 4 + k)
            if m in mel:
                put(bd, cowbell(mel[m] / 2), b * B + k * s16, 1.0)
    put(bd, b808(46.25, 8 * B) * 0.7, 44 * B)
    j0, j1 = int(44 * B * SR), int(52 * B * SR)
    bd[j0:j1] = bq(bd[j0:j1], "low", 700)
    music += bd
    rs = np.arange(int(48 * B * SR), int(51.5 * B * SR))
    x = (rs - rs[0]) / len(rs)
    fx[rs] += bq(rng.normal(0, 1, len(rs)), "high", 1200) * x ** 2.5 * 0.35
    fsw = 200 * (10 ** x)
    fx[rs] += np.sin(2 * np.pi * np.cumsum(fsw) / SR) * x ** 2 * 0.08
    # DROP 2
    put(fx, boom(), 52 * B, 1.1)
    put(fx, crash(), 52 * B, 1.0)
    full(52, 80)
    # Freeze: Tape-Stop + Boom
    put(fx, boom(2.0), 80 * B, 1.0)
    put(fx, crash(2.0), 80 * B, 0.8)
    t = env(0.08)
    put(fx, bq(rng.normal(0, 1, len(t)), "high", 2000) * np.exp(-t * 60) * 0.6, 80 * B)

    mix = drums * 0.85 + music * 0.8
    k0, k1 = int(78 * B * SR), int(80 * B * SR)
    seglen = k1 - k0
    v = (1 - np.linspace(0, 1, seglen)) ** 1.3
    pos = k0 + np.cumsum(v)
    mix[k0:k1] = np.interp(pos, np.arange(N), mix) * np.linspace(1, 0.4, seglen)
    mix[k1:] = 0
    mix += fx

    # Whoosh auf jeden Whip-Uebergang
    for b0, sh in TIMELINE:
        if sh[4].get("whip"):
            put(mix, whoosh(), b0 * B - 0.2, 0.7)
    mix[int(51.5 * B * SR):int(52 * B * SR)] *= 0.05

    mix = bq(mix, "high", 28)
    mix = np.tanh(mix * 1.3)
    mix = mix / np.max(np.abs(mix)) * 0.9
    fade = np.ones(N)
    fl = int(1.2 * SR)
    fade[-fl:] = np.linspace(1, 0, fl)
    mix *= fade
    st = np.stack([mix, mix], 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- Main

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    a_path, b_path = args[0], args[1]
    out = Path(args[2]) if len(args) > 2 else HERE / "kart_edit.mp4"
    srcs = Sources(a_path, b_path)
    if "--preview" in sys.argv:
        ts = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1].split(",")]
        for t in ts:
            Image.fromarray(render_frame(srcs, int(t * FPS))).save(out.parent / f"prev_{t:05.2f}.png")
        return
    wav = out.with_suffix(".wav")
    make_music(wav)
    tmp = out.with_name(out.stem + "_raw.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "12M", "-bufsize", "24M",
           "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-shortest", "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(NFRAMES):
        p.stdin.write(render_frame(srcs, fi).tobytes())
        if fi % 90 == 0:
            print(f"frame {fi}/{NFRAMES}", flush=True)
    p.stdin.close()
    p.wait()
    wav.unlink()
    if tmp.exists():
        tmp.unlink()
    print("fertig:", out, f"{DUR:.1f} s")


if __name__ == "__main__":
    main()
