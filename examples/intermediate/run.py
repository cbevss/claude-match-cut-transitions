#!/usr/bin/env python3
"""Intermediate: a graphic match with rotation, solved from three landmarks, delivered by FFmpeg."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / "out" / "intermediate"
sys.path.insert(0, str(root / "scripts"))
import matchlib as ml  # noqa: E402


def run(script, *args, **kwargs):
    return subprocess.run([sys.executable, str(root / "scripts" / script), *map(str, args)], check=True, **kwargs)


run("make_test_shots.py", "--out", out, "--no-video")
run("align.py", "--size", "640,360", "--points", out / "dial_points.json", "--out", out / "align.json")
for label, extra in (("before", []), ("after", ["--matrix", out / "align.json"])):
    run("score.py", "--a", out / "dial_a.png", "--b", out / "dial_b.png", "--out", out / f"score-{label}.json", *extra,
        stdout=subprocess.DEVNULL)
    print(label, json.dumps(json.loads((out / f"score-{label}.json").read_text())["scores"]))
run("onion.py", "--a", out / "dial_a.png", "--b", out / "dial_b.png", "--matrix", out / "align.json", "--out", out / "onion.png")

ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
if not ffmpeg:
    print("ffmpeg not found: skipping the FFmpeg render")
else:
    data = json.loads((out / "align.json").read_text())
    target = out / "dial_b_aligned.png"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(out / "dial_b.png"),
                    "-vf", "format=gbrp," + data["ffmpeg_filter"], "-frames:v", "1", "-pix_fmt", "bgr24", str(target)],
                   check=True)
    reference = ml.warp(ml.read_frame(out / "dial_b.png"), ml.load_matrix(out / "align.json"))
    difference = abs(ml.read_frame(target).astype(float) - reference).mean()
    print(f"FFmpeg perspective against OpenCV warp: mean absolute difference {difference:.3f} of 255")
