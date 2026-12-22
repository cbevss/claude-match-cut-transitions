#!/usr/bin/env python3
"""Generate synthetic shot pairs with exactly known positions, sizes and motion.

Pairs: dial (a clock face and a wheel, static, scale/position/rotation offset),
launch (a tossed ball and a rising lantern, moving), truth.json beside each.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

import matchlib as ml

SIZE = (640, 360)
SS = 3  # supersampling factor for clean edges


def _canvas(colour):
    w, h = SIZE
    return np.full((h * SS, w * SS, 3), colour, np.uint8)


def _down(img):
    cv2 = ml.need_cv2()
    return cv2.resize(img, SIZE, interpolation=cv2.INTER_AREA)


def _pt(c, r, deg):
    a = math.radians(deg)
    return (int(round((c[0] + r * math.cos(a)) * SS)), int(round((c[1] + r * math.sin(a)) * SS)))


def _disc(img, c, r, colour, thickness=-1):
    cv2 = ml.need_cv2()
    cv2.circle(img, (int(round(c[0] * SS)), int(round(c[1] * SS))), int(round(r * SS)), colour,
               thickness if thickness < 0 else thickness * SS, cv2.LINE_AA)


def marks(centre, radius, degrees):
    """Three landmarks on the dial and wheel: the centre and two rim features 120 degrees apart."""
    pts = [list(centre)]
    for offset in (-90.0, 30.0):
        a = math.radians(offset + degrees)
        pts.append([centre[0] + radius * math.cos(a), centre[1] + radius * math.sin(a)])
    return pts


def clock(centre, radius, degrees):
    cv2 = ml.need_cv2()
    img = _canvas((52, 40, 34))
    _disc(img, centre, radius, (205, 225, 232))
    for k in range(12):
        cv2.line(img, _pt(centre, radius * 0.82, degrees + 30 * k), _pt(centre, radius * 0.95, degrees + 30 * k),
                 (40, 40, 40), SS * 3, cv2.LINE_AA)
    cv2.line(img, _pt(centre, 0, 0), _pt(centre, radius * 0.75, degrees - 90), (30, 30, 30), SS * 7, cv2.LINE_AA)
    cv2.line(img, _pt(centre, 0, 0), _pt(centre, radius * 0.55, degrees + 30), (30, 30, 30), SS * 9, cv2.LINE_AA)
    _disc(img, centre, radius * 0.08, (40, 60, 190))
    return _down(img)


def wheel(centre, radius, degrees):
    cv2 = ml.need_cv2()
    img = _canvas((60, 44, 30))
    _disc(img, centre, radius, (150, 190, 215))
    _disc(img, centre, radius * 0.78, (70, 90, 110))
    for k in range(3):
        cv2.line(img, _pt(centre, 0, 0), _pt(centre, radius * 0.85, degrees - 90 + 120 * k), (170, 205, 228),
                 SS * max(3, int(radius * 0.12)), cv2.LINE_AA)
    _disc(img, centre, radius * 0.22, (120, 150, 200))
    return _down(img)


def ball(centre, radius, spin, kind="ball"):
    """A textured disc so optical flow has something to hold on to."""
    cv2 = ml.need_cv2()
    bg = (46, 34, 28) if kind == "ball" else (58, 30, 22)
    body, mark = ((60, 140, 235), (35, 90, 180)) if kind == "ball" else ((70, 170, 240), (150, 225, 250))
    img = _canvas(bg)
    _disc(img, centre, radius, body)
    rng = np.random.default_rng(7 if kind == "ball" else 11)
    for _ in range(26):
        r, a, s = math.sqrt(rng.uniform(0, 0.62)), rng.uniform(0, 360), rng.uniform(0.08, 0.17)
        p = _pt(centre, radius * r, a + spin)
        cv2.circle(img, p, int(radius * s * SS), mark, -1, cv2.LINE_AA)
    return _down(img)


# Shot A: ball tossed up and slowing. Shot B: lantern, smaller and off to one side, rising.
def ball_state(i):
    return (250.0 + 3.0 * i, 300.0 - 11.0 * i + 0.18 * i * i), 52.0, 4.0 * i


def lantern_state(i):
    # same screen direction and nearly the same per-frame velocity as the ball around frames 10 to 14
    return (340.0 + 2.2 * i, 292.0 - 5.6 * i), 38.0, 4.0 * i


DIAL = {"a": {"centre": (300.0, 180.0), "radius": 118.0, "degrees": 0.0},
        "b": {"centre": (372.0, 183.0), "radius": 82.0, "degrees": -12.0}}


def build(out: Path, frames: int = 30, fps: int = 24, video: bool = True, ffmpeg=None) -> dict:
    cv2 = ml.need_cv2()  # noqa: F841 - fail early with a clear message
    out.mkdir(parents=True, exist_ok=True)
    da, db = DIAL["a"], DIAL["b"]
    ml.write_image(out / "dial_a.png", clock(da["centre"], da["radius"], da["degrees"]))
    ml.write_image(out / "dial_b.png", wheel(db["centre"], db["radius"], db["degrees"]))
    shots = {"ball": [ball(*ball_state(i)) for i in range(frames)],
             "lantern": [ball(*lantern_state(i), kind="lantern") for i in range(frames)]}
    for name, seq in shots.items():
        for i, frame in enumerate(seq):
            ml.write_image(out / name / f"{i:04d}.png", frame)
        if video:
            from render_cut import encode, find_ffmpeg
            encode(seq, out / f"{name}.mp4", fps, find_ffmpeg(ffmpeg), crf=14)
    truth = {
        "size": list(SIZE), "fps": fps,
        "dial": {"points": {"a": marks(da["centre"], da["radius"], da["degrees"]),
                            "b": marks(db["centre"], db["radius"], db["degrees"])},
                 "scale_b_to_a": da["radius"] / db["radius"], "degrees_b_to_a": da["degrees"] - db["degrees"],
                 "boxes": {k: [v["centre"][0] - v["radius"], v["centre"][1] - v["radius"], 2 * v["radius"], 2 * v["radius"]]
                           for k, v in DIAL.items()}},
        "ball": [ball_state(i)[0] for i in range(frames)],
        "lantern": [lantern_state(i)[0] for i in range(frames)],
    }
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    (out / "dial_points.json").write_text(json.dumps(truth["dial"]["points"]) + "\n", encoding="utf-8")
    return truth


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True, help="folder to write")
    p.add_argument("--frames", type=int, default=30)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--no-video", action="store_true", help="stills only, FFmpeg not needed")
    p.add_argument("--ffmpeg")
    args = p.parse_args()
    if args.frames < 8:
        raise ml.MatchError("--frames must be at least 8")
    build(Path(args.out), args.frames, args.fps, not args.no_video, args.ffmpeg)
    print(args.out)
    return 0


if __name__ == "__main__":
    ml.run_cli(main)
