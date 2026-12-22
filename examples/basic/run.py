#!/usr/bin/env python3
"""Basic: align two stills from one box each, then look at the onion skin."""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / "out" / "basic"


def run(script, *args):
    subprocess.run([sys.executable, str(root / "scripts" / script), *map(str, args)], check=True)


run("make_test_shots.py", "--out", out, "--no-video")
# Boxes as you would read them off the two stills: x,y,width,height of the round subject.
run("align.py", "--size", "640,360", "--box-a", "182,62,236,236", "--box-b", "290,101,164,164", "--out", out / "align.json")
run("onion.py", "--a", out / "dial_a.png", "--b", out / "dial_b.png", "--matrix", out / "align.json", "--out", out / "onion.png")
run("score.py", "--a", out / "dial_a.png", "--b", out / "dial_b.png", "--matrix", out / "align.json")
