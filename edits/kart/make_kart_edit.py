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


SHOW_TEXT = False  # Wunsch: keine Texte, nur der Edit


BRAND = "DVNCLIPS100"
LOGO = HERE.parent.parent / "assets" / "brand" / "logo.png"
_logo = None


def brand_card(img, a):
    """Abspann: Bild abdunkeln, Logo + Name einblenden."""
    global _logo
    if _logo is None:
        lg = Image.open(LOGO).convert("RGBA")
        lh = 620
        _logo = lg.resize((int(lg.width * lh / lg.height), lh), Image.LANCZOS)
    arr = np.asarray(img).astype(np.float32) * (1 - 0.85 * a)
    img = Image.fromarray(arr.astype(np.uint8))
    la = np.asarray(_logo).astype(np.float32).copy()
    la[..., 3] *= a
    img.paste(Image.fromarray(la[..., :3].astype(np.uint8)), (W // 2 - _logo.width // 2, 560),
              Image.fromarray(la[..., 3].astype(np.uint8)))
    d = ImageDraw.Draw(img)
    c = int(255 * a)
    d.text((W / 2, 1290), BRAND, font=F(120), fill=(c, c, c), anchor="mm")
    return img


def text(d, xy, s, size, fill, stroke=None, anchor="mm"):
    if not SHOW_TEXT:
        return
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


_grng = np.random.default_rng(21)
GRAIN = [_grng.normal(0, 3.2, (H, W, 1)).astype(np.float32) for _ in range(8)]


def _glow(lum_img, factor, radius):
    sm = lum_img.resize((W // factor, H // factor), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(sm.resize((W, H), Image.BILINEAR)).astype(np.float32)


def cinema(a):
    """Kino-Look: Bloom auf Lichtern, filmische S-Kurve, Teal/Orange, leicht angehobene Schwarzwerte."""
    x = np.clip(a, 0, 255) / 255.0
    L = x.mean(axis=2, keepdims=True)
    hi = np.clip((L - 0.62) / 0.38, 0, 1) ** 1.5 * x
    hi_img = Image.fromarray((hi * 255).astype(np.uint8))
    bloom = _glow(hi_img, 6, 5) * 0.7 + _glow(hi_img, 16, 6) * 0.55
    x = x + bloom / 255.0
    x = np.clip(x, 0, 1)
    x = x * 0.6 + (x * x * (3 - 2 * x)) * 0.4
    L = x.mean(axis=2, keepdims=True)
    sh, hl = (1 - L) ** 2, L ** 2
    x = x + sh * np.array([-0.035, 0.012, 0.05], np.float32) + hl * np.array([0.05, 0.018, -0.04], np.float32)
    x = x * 0.965 + 0.018
    return np.clip(x, 0, 1) * 255.0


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
    sharp = ImageFilter.UnsharpMask(1.4, 45, 2) if w >= 1200 else ImageFilter.UnsharpMask(2, 70, 2)
    fg = im.resize((fw, fh), Image.LANCZOS).filter(sharp)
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
    a = g + (a - g) * 1.15
    a = cinema(a)
    g = a.mean(axis=2, keepdims=True)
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
            upf = HERE / "work" / "up" / f"shot{idx:02d}.mp4"
            if upf.exists():
                self.cache[idx] = read_frames(str(upf), 0, 999, None)
            else:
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
    a += GRAIN[fi % len(GRAIN)]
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
        for k2 in range(2 if SHOW_TEXT else 0):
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
        if BRAND and beat_in_shot >= 1:
            a2 = min(1.0, (beat_in_shot - 1) / 0.6)
            img = brand_card(img, a2)
            d = ImageDraw.Draw(img)

    if SHOW_TEXT:
        d.rectangle([0, H - 12, int(W * t / DUR), H], fill=YEL)
    return np.asarray(img)


# ---------------------------------------------------------------- Musik (selbst erzeugt, aggressiver Phonk)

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


def saw(f, t):
    ph = np.cumsum(np.broadcast_to(f, t.shape)) / SR
    return 2 * (ph % 1.0) - 1


def kick():
    t = env(0.42)
    f = 42 + 190 * np.exp(-t * 30)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    s[:160] += rng.normal(0, 0.8, 160) * np.linspace(1, 0, 160)
    return np.clip(np.tanh(4.0 * s) * 1.2, -1, 1)


def snare():
    t = env(0.32)
    n = bq(rng.normal(0, 1, len(t)), "band", [700, 7000]) * np.exp(-t * 14)
    body = np.sin(2 * np.pi * 180 * t) * np.exp(-t * 25)
    return np.tanh(2.5 * (n * 0.9 + body * 0.6)) * 0.7


def hat(L=0.04, g=0.3):
    t = env(L)
    return np.tanh(3 * bq(rng.normal(0, 1, len(t)), "high", 6500)) * np.exp(-t * 70) * g


def reese(f, L):
    t = env(L)
    s = saw(f, t) + saw(f * 1.013, t) + 0.6 * saw(f * 2 * 0.994, t)
    s = bq(s, "low", 650)
    return np.tanh(3.2 * s) * np.minimum(1, t * 400) * np.minimum(1, (L - t) * 200) * 0.5


def stab(freqs, L=0.16):
    t = env(L)
    s = sum(saw(f, t) + saw(f * 1.008, t) for f in freqs)
    s = bq(s, "band", [250, 3200])
    return np.tanh(2.8 * s) * np.exp(-t * 14) * 0.32


def lead(f, L):
    t = env(L)
    s = saw(f, t) + saw(f * 1.005, t) + 0.5 * np.sign(np.sin(2 * np.pi * f * 0.5 * t))
    s = bq(s, "band", [300, 4500])
    return np.tanh(3 * s) * np.exp(-t * 4) * np.minimum(1, t * 300) * 0.22


def boom(L=1.8):
    t = env(L)
    f = 28 + 55 * np.exp(-t * 4)
    return np.tanh(2.5 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t * 1.8)


def metal(L=1.2):
    t = env(L)
    s = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in
            ((231, 3), (387, 4), (563, 5), (897, 6), (1411, 8), (2240, 10)))
    s += bq(rng.normal(0, 1, len(t)), "high", 3000) * np.exp(-t * 6) * 0.8
    return np.tanh(1.5 * s) * 0.45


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


def make_music(path):
    N = int((DUR + 0.2) * SR)
    drums = np.zeros(N)
    bass = np.zeros(N)
    syn = np.zeros(N)
    fx = np.zeros(N)
    s16 = B / 4
    # F#-Moll: F#m F#m D E (je Takt)
    roots = [46.25, 46.25, 36.71, 41.20]
    chords = [(185.0, 220.0, 277.2), (185.0, 220.0, 277.2), (146.8, 185.0, 220.0), (164.8, 207.7, 246.9)]
    stab_pos = (0, 3, 6, 10, 12, 14)
    kick_pos = (0, 6, 8, 11)
    lead_line = [554.4, 554.4, 523.3, 554.4, 659.3, 554.4, 493.9, 440.0]

    def full(b0, b1, with_lead=False):
        for b in range(b0, b1):
            bar = (b // 4) % 4
            bp = b % 4
            t0 = b * B
            for k in range(4):
                p16 = bp * 4 + k
                tt = t0 + k * s16
                if p16 in kick_pos:
                    put(drums, kick(), tt, 0.95)
                if p16 in (4, 12):
                    put(drums, snare(), tt, 0.85)
                put(drums, hat(g=0.34 if k % 2 == 0 else 0.2), tt)
                if b % 8 == 7 and bp == 3:
                    put(drums, hat(0.03, 0.25), tt + s16 / 2)
                if p16 in stab_pos:
                    put(syn, stab(chords[bar]), tt, 1.0)
            put(bass, reese(roots[bar], B * 0.95), t0, 1.0)
            if with_lead:
                put(syn, lead(lead_line[(b * 2) % 8], B / 2), t0, 1.0)
                put(syn, lead(lead_line[(b * 2 + 1) % 8], B / 2), t0 + B / 2, 1.0)

    # Cold Open laut
    full(0, 3)
    # Rewind
    t = env(B)
    fr = 1100 * (1 - t / B) + 120
    rew = np.tanh(2 * saw(fr, t)) * 0.2 + bq(rng.normal(0, 1, len(t)), "band", [600, 4000]) * 0.3
    put(fx, rew * np.linspace(1, 0.2, len(t)), 3 * B)
    # Dunkles Intro (Beat 4-12): Drone + Herzschlag-Kicks + gefilterte Stabs
    i0, i1 = int(4 * B * SR), int(16 * B * SR)
    tt = np.arange(i1 - i0) / SR
    drone = (saw(46.25, tt) + saw(46.7, tt) + 0.5 * saw(92.5, tt))
    drone = np.tanh(2 * bq(drone, "low", 260)) * 0.12 * np.minimum(1, tt / 1.5)
    bass[i0:i1] += drone
    intro = np.zeros(N)
    for b in range(4, 16):
        if b % 2 == 0:
            put(intro, kick(), b * B, 0.7)
            put(intro, kick(), b * B + 0.17, 0.4)
        for k in range(4):
            if (b % 4 * 4 + k) in stab_pos:
                put(intro, stab(chords[(b // 4) % 4]), b * B + k * s16, 1.0)
    intro[i0:i1] = bq(intro[i0:i1], "low", 800)
    syn += intro * 0.45
    # Startampel (12-16): Snare-Wirbel + harte Treffer pro Licht
    for b in (12, 13, 14, 15):
        put(fx, metal(0.5), b * B, 0.7)
        put(fx, boom(0.4), b * B, 0.6)
    for k in range(16):
        tt0 = 12 * B + k * (B / 2 if k < 8 else B / 4)
        if tt0 < 16 * B:
            put(drums, snare(), tt0, 0.25 + 0.04 * k)
    rs = np.arange(int(12 * B * SR), int(16 * B * SR))
    x = (rs - rs[0]) / len(rs)
    fx[rs] += bq(rng.normal(0, 1, len(rs)), "high", 1500) * x ** 2 * 0.3
    # DROP 1
    put(fx, boom(), 16 * B, 1.0)
    put(fx, metal(), 16 * B, 1.0)
    put(fx, crash(), 16 * B, 1.0)
    full(16, 44)
    # Breakdown 44-52
    j0, j1 = int(44 * B * SR), int(52 * B * SR)
    tt = np.arange(j1 - j0) / SR
    dr = np.tanh(2.5 * bq(saw(46.25, tt) + saw(46.9, tt), "low", 220)) * 0.18
    bass[j0:j1] += dr
    bd = np.zeros(N)
    for b in range(44, 52):
        if b % 2 == 0:
            put(bd, kick(), b * B, 0.7)
            put(bd, kick(), b * B + 0.17, 0.4)
        put(bd, stab(chords[0], 0.4), b * B, 0.8)
    bd[j0:j1] = bq(bd[j0:j1], "low", 600)
    syn += bd * 0.5
    rs = np.arange(int(48 * B * SR), int(51.5 * B * SR))
    x = (rs - rs[0]) / len(rs)
    fx[rs] += bq(rng.normal(0, 1, len(rs)), "high", 1200) * x ** 2.5 * 0.4
    fx[rs] += np.tanh(2 * saw(80 * (12 ** x), x)) * x ** 2 * 0.06
    for k in range(8):
        put(drums, snare(), 50 * B + k * B / 4, 0.3 + 0.06 * k)
    # DROP 2 mit Lead
    put(fx, boom(), 52 * B, 1.1)
    put(fx, metal(), 52 * B, 1.1)
    put(fx, crash(), 52 * B, 1.0)
    full(52, 80, with_lead=True)
    # Ende
    put(fx, boom(2.2), 80 * B, 1.0)
    put(fx, metal(1.8), 80 * B, 0.9)
    put(fx, crash(2.0), 80 * B, 0.8)

    # Pumpen: Bass duckt unter der Kick
    pump = np.ones(N)
    for b in range(16, 80):
        if 44 <= b < 52:
            continue
        for k in kick_pos:
            if b % 4 * 4 <= k < b % 4 * 4 + 4:
                i = int((b * B + (k - b % 4 * 4) * s16) * SR)
                L = int(0.18 * SR)
                if i + L < N:
                    pump[i:i + L] = np.minimum(pump[i:i + L], 0.25 + 0.75 * np.linspace(0, 1, L) ** 0.7)
    mix = drums * 0.9 + bass * pump * 0.85 + syn * 0.8

    k0, k1 = int(78 * B * SR), int(80 * B * SR)
    seglen = k1 - k0
    v = (1 - np.linspace(0, 1, seglen)) ** 1.3
    pos = k0 + np.cumsum(v)
    mix[k0:k1] = np.interp(pos, np.arange(N), mix) * np.linspace(1, 0.4, seglen)
    mix[k1:] = 0
    mix += fx

    for b0, sh in TIMELINE:
        if sh[4].get("whip"):
            put(mix, whoosh(), b0 * B - 0.2, 0.7)
    mix[int(51.5 * B * SR):int(52 * B * SR)] *= 0.05

    mix = bq(mix, "high", 28)
    mix = np.tanh(mix * 1.6)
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
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-maxrate", "20M", "-bufsize", "40M",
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
