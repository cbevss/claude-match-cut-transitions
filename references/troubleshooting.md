# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `error: OpenCV is required` | Not installed in this interpreter | `python -m pip install opencv-python-headless numpy` |
| `error: ffmpeg not found` | Not on PATH | Add it, set `FFMPEG`, or pass `--ffmpeg` |
| `no subject found; pass --box-a/--box-b or a mask` | The frame is uniform or the subject touches most of the border | Give a box or a mask |
| Mask includes the floor or shadow | Auto segmentation keys on the border colour | `--box-a` (GrabCut) or paint a mask |
| GrabCut result is wrong | The box cuts through the subject, or colours are shared with the background | Loosen the box; otherwise supply a mask |
| `axis_difference_degrees` is null | One side is too round (elongation 1.15 or less) to have an axis | Use points to fix rotation |
| `no positive scale fits these points` | With `--no-rotation`, the pairing is upside down | Check point order; allow rotation |
| Alignment is flipped or wildly rotated | Two correspondences swapped | Look at `residual_px`; re-pair |
| `shot B exposes an edge on N frame(s)` | The transform does not cover the frame | If B is the larger shot use `render_cut.py --split 1`; otherwise solve with `--cover`, choose another in frame, or `--allow-edges` over a plate |
| Cover zoom is `null` | The matched position maps outside shot B | The pair cannot be matched by scaling; reframe or pick another frame |
| `shots differ in size` in `find_cut.py` | Mixed resolutions | `ffmpeg -i b.mp4 -vf scale=1920:1080 b_hd.mp4`, then solve on the same working size |
| `shot A runs at ... fps and shot B at ...` | Joining them frame for frame would change B's speed | Conform B (`ffmpeg -i b.mp4 -vf fps=24 b24.mp4`). From 30 to 24 fps this drops frames and the steps become uneven; for fast motion retime with interpolation instead. `render_cut.py --fps` overrides on purpose |
| `subject lost while tracking` | Occlusion, similar colours, or the box was on the wrong frame | Check which frame the box refers to; narrow the range; otherwise masks |
| `frame rate unknown` | Folders of stills carry no rate | `--fps-a`, `--fps-b` |
| `motion.py` says one side is still although it moves | Flat subject with no texture inside the outline | `--mask-subject` or `--box-a/--box-b`, which measure the outline |
| Speed reads low on large motion | Displacement too big for the flow window | Check that frames are consecutive; `farneback` handles large motion better than `dis` here |
| Frame numbers differ from the NLE | NLE counts from a timecode or from 1; tools count decoded frames from 0 | Subtract the start offset; verify with one exported frame |
| Variable frame rate source | Frame index times 1/fps does not equal time | Conform first: `ffmpeg -i in.mp4 -fps_mode cfr -r 30 out.mp4` |
| Colours of the render differ by a few code values | Decode, warp and H.264 encode round trip in 8 bits | For finishing, apply the matrix in the grading or compositing tool to the original files |
| HDR or 10-bit source looks flat or banded | These tools work in 8-bit BGR | Use them to solve the transform on proxies; render elsewhere |
