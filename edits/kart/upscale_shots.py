#!/usr/bin/env python3
"""KI-Hochskalierung (Real-ESRGAN realesr-general-x4v3, als ONNX) fuer alle Shots des Kart-Edits.

Aufruf: python3 upscale_shots.py MODELL.onnx CLIP_POV.mov CLIP_VERTIKAL.mp4
Ergebnis: work/up/shotNN.mp4 (2x Aufloesung), wird von make_kart_edit.py automatisch genutzt.
"""
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.argv, args = sys.argv[:1], sys.argv[1:]
import make_kart_edit as K  # noqa: E402

model, a_path, b_path = args
out_dir = K.HERE / "work" / "up"
out_dir.mkdir(parents=True, exist_ok=True)
so = ort.SessionOptions()
so.intra_op_num_threads = 4
sess = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
paths = {"A": a_path, "B": b_path}
crops = {"A": None, "B": "720:564:0:358"}
cache = {}


def up(frame):
    x = frame.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
    y = sess.run(None, {"x": x})[0][0].transpose(1, 2, 0)
    y = np.clip(y, 0, 1)
    h, w = frame.shape[:2]
    y = y.reshape(h * 2, 2, w * 2, 2, 3).mean(axis=(1, 3))  # 4x -> 2x (Box-Downsampling)
    return (y * 255).round().astype(np.uint8)


t_start = time.time()
done = 0
total = sum(max(1, int(round(abs(e - s) * K.FPS))) for _, s, e, _, _ in K.SHOTS)
for idx, (src, s, e, nb, opt) in enumerate(K.SHOTS):
    target = out_dir / f"shot{idx:02d}.mp4"
    if target.exists():
        continue
    if opt.get("freeze"):
        s, e = e - 0.2, e
    frames = K.read_frames(paths[src], s, e, crops[src])
    lo = int(round(min(s, e) * K.FPS))
    h, w = frames.shape[1] * 2, frames.shape[2] * 2
    tmp = target.with_suffix(".part.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{w}x{h}", "-r", str(K.FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast",
                          "-crf", "10", "-pix_fmt", "yuv444p", str(tmp)], stdin=subprocess.PIPE)
    keys = [(src, lo + k) for k in range(len(frames))]
    cache = {k2: v for k2, v in cache.items() if k2 in set(keys)}
    for k, fr in enumerate(frames):
        key = keys[k]
        if key not in cache:
            cache[key] = up(fr)
            done += 1
        p.stdin.write(cache[key].tobytes())
    p.stdin.close()
    p.wait()
    tmp.rename(target)
    el = time.time() - t_start
    print(f"shot {idx:02d} fertig, {done} Bilder neu, {el / 60:.1f} min", flush=True)
print("alle Shots hochskaliert")
