#!/usr/bin/env python3
"""Rebuild the images in assets/previews from the examples. Run from anywhere; needs FFmpeg."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
previews = root / "assets" / "previews"
out = root / "out"
ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
if not ffmpeg:
    sys.exit("error: ffmpeg not found; put it on PATH or set FFMPEG")


def run(script, *args):
    subprocess.run([sys.executable, str(script), *map(str, args)], check=True, stdout=subprocess.DEVNULL)


for level in ("intermediate", "advanced"):
    run(root / "examples" / level / "run.py")
previews.mkdir(parents=True, exist_ok=True)
shutil.copyfile(out / "intermediate" / "onion.png", previews / "onion-before-after.png")
shutil.copyfile(out / "advanced" / "cut-cost.png", previews / "cut-cost-heatmap.png")
run(root / "scripts" / "plan_sheet.py", root / "templates" / "match-pair-plan.json", "--markdown", out / "sheet.md",
    "--png", previews / "plan-sheet.png")
subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(out / "advanced" / "cut.mp4"), "-vf",
                "scale=480:-2:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
                "-loop", "0", str(previews / "match-cut.gif")], check=True)
print(previews)
