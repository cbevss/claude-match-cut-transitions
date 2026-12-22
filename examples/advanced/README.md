# Advanced: a tossed ball becomes a rising lantern

Demonstrates the full movement match on two 24 fps clips: the ball decelerates under gravity, the lantern is smaller, elsewhere in frame and rises at a steady rate.

1. `find_cut.py` searches out frames 6 to 24 against in frames 1 to 20, solving position and size for each pair.
2. `motion.py` checks travel, spin and expansion across the chosen cut.
3. `onion.py` shows the cut frame pair.
4. `render_cut.py` writes the joined shot.

```bash
python examples/advanced/run.py
```

Expected: the best pair is out 11, in 13 (scale about 1.36); direction difference about 1 degree and speed ratio about 1.03; `motion.py` passes; `out/advanced/cut.mp4` has 29 frames.

In `out/advanced/cut-cost.png` the cheap band is horizontal, around out frames 8 to 11: only there does the slowing ball move at the lantern's speed, while the incoming frame hardly matters because the lantern's motion is constant. Several pairs differ in cost by under 0.005, so choose among them for timing.

To ease the lantern back to its own framing after the cut:

```bash
python scripts/render_cut.py --a out/advanced/ball.mp4 --b out/advanced/lantern.mp4 --out-frame 11 --in-frame 13 --matrix out/advanced/cut.json --settle 12 --out out/advanced/settle.mp4
```

Status: Tested on Windows 11, Python 3.13.14, OpenCV 5.1.0, FFmpeg 9.1.
