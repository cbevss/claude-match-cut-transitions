# Production workflows

## Contents
- Graphic match between two existing shots
- Match on action
- Movement match between unrelated subjects
- Colour match
- Planning a pair before the shoot
- Delivering into an edit

## Graphic match between two existing shots

1. Pull candidate frames by number: `ffmpeg -i a.mp4 -vf "select=eq(n\,62)" -frames:v 1 a.png` writes frame 62 counted from 0, the same count the tools use.
2. Mark corresponding points on both (any image viewer that shows coordinates; or, if the forms are level, the `box_a` and `box_b` that `score.py` prints). Write `{"a": [[x,y],...], "b": [[x,y],...]}`.
3. `align.py --size W,H --points p.json --out m.json`.
4. Read the output in this order:
   - `residual_px.rms` large: the forms differ, or two points are swapped.
   - `degrees` beyond about 5: ask whether the tilt is real or a pairing error, and what it costs in coverage.
   - `upscale` and `cover_zoom_needed`: decide between `--cover` (accept a size error), a background plate, or a reshoot.
5. `onion.py --matrix m.json`. Judge the edges overlay for geometry and the blend for tone.
6. Which side holds? The shot with the hero framing stays untouched; the other takes the correction.
7. If B was punched in only to make the match, add `--settle 12` so it returns to its composition.

Decision points:

- Forms match but orientation is meaningless (two discs): use boxes, leave rotation at 0.
- One side is a still or a plate: animate nothing until after the cut; a match into a slow push reads better than into a locked frame, so add the push after alignment, centred on the matched point (`matchlib.zoom_about`).

## Match on action

1. Identify the phase of the action both takes share (hand touches handle, foot lands, stream starts).
2. Search, do not guess: `find_cut.py --a wide.mp4 --b close.mp4 --out-range 40,58 --in-range 10,30 --align none`. With `--align none` the existing framings are compared, which is right when the angle change is the point and position should only be close at the point of attention. On busy backgrounds pass `--box-a` and `--box-b`: a loose box around the subject on the first frame of each range, tracked from there. If tracking loses it, supply `--mask-a/--mask-b` folders (one mask per frame of the shot).
3. Render two or three variants: advance 1 (continuous), 0, and -2 (three frames repeated). Watch each at speed with sound.
4. Keep the subject moving after the cut for at least half a second.
5. Change the angle or the size clearly. Two almost identical framings read as a jump cut however well the action lines up.

## Movement match between unrelated subjects

1. Choose the shared motion: travel, spin or approach.
2. On the outgoing side cut while the motion is still happening, ideally at its clearest.
3. `find_cut.py --align per-pair` solves position and size for each candidate pair and ranks by shape and velocity. Narrow the ranges to the usable part of the takes.
4. `motion.py --matrix cut.json`. Fix a speed failure by retiming (see the speed-ramping skill) rather than by scaling the frame; scaling to fix speed also changes size.
5. `render_cut.py --settle` if the correction was large.

Boxes mean different frames in different tools: the first frame of the range in `find_cut.py`, the cut frame itself in `motion.py` and `score.py`.

## Colour match

1. `score.py` prints `delta_e76`, `delta_L`, `delta_a`, `delta_b` for subject and background (B minus A).
2. Decide what must match: usually the colour of the matched form, sometimes only the luminance, so the cut does not flash.
3. Grade toward the side that has the hero look. Re-score the graded frame.
4. A luminance jump is noticed before a hue jump; bring `delta_L` within about 5 first when the cut should be quiet. For a deliberate flash, keep it and say so in the plan.

## Planning a pair before the shoot

1. Fill `templates/match-pair-plan.json`: for each side, subject centre and height as fractions of the frame, direction, lens and real object height.
2. `plan_sheet.py plan.json --markdown sheet.md --png guides.png`.
3. The sheet gives camera distance from `distance = focal x object height / (frame fraction x sensor height)`. It is a pinhole approximation; confirm on the monitor, and do not use it at macro distances.
4. On set, load the outgoing frame as a monitor overlay while framing the incoming shot. Shoot the incoming shot slightly wider than planned (about 5 to 10 %), because post can punch in but cannot reveal what was not recorded.
5. Shoot action with handles: start early and finish late, so the search has frames to choose from. Perform the move at more than one speed.
6. Before leaving the setup, run `onion.py` on a frame grab against the other side.

## Delivering into an edit

- Picture: `render_cut.py` writes H.264 at CRF 18. For a finishing pipeline, keep the sources and enter the same transform in the NLE or compositor instead.
- NLE position fields usually move the clip centre and apply scale and rotation about it. Convert with: `centre_new = M applied to (W/2, H/2)`, scale `s`, rotation `degrees`. Check the sign of rotation and the origin in that application; this conversion is not tested against any NLE here.
- FFmpeg only: `render_cut.py --print-command` gives a `trim` / `perspective` / `concat` graph. `perspective` repeats edge pixels outside the source instead of showing black, so check coverage first. The printed quoting is for a POSIX shell or PowerShell, not `cmd.exe`.
- Audio is not handled. Lay a continuous bed across the cut or place the hit on the first incoming frame.
