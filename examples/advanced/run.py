#!/usr/bin/env python3
"""Advanced: match on movement between two clips: search the cut frames, verify the motion, render.

A tossed ball becomes a rising lantern. Needs FFmpeg.
"""
import json
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / "out" / "advanced"


def run(script, *args, check=True):
    return subprocess.run([sys.executable, str(root / "scripts" / script), *map(str, args)], check=check).returncode


run("make_test_shots.py", "--out", out)
ball, lantern, cut = out / "ball.mp4", out / "lantern.mp4", out / "cut.json"
run("find_cut.py", "--a", ball, "--b", lantern, "--out-range", "6,24", "--in-range", "1,20",
    "--out", cut, "--heatmap", out / "cut-cost.png")
best = json.loads(cut.read_text())["best"][0]
frames = ("--out-frame", best["out_frame"], "--in-frame", best["in_frame"])
run("motion.py", "--a", ball, "--b", lantern, *frames, "--matrix", cut, "--out", out / "motion.json")
run("onion.py", "--a", ball, "--b", lantern, "--frame-a", best["out_frame"], "--frame-b", best["in_frame"],
    "--matrix", cut, "--style", "edges", "--style", "blend", "--out", out / "onion.png")
run("render_cut.py", "--a", ball, "--b", lantern, *frames, "--matrix", cut, "--out", out / "cut.mp4")
