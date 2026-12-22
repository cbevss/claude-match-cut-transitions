# Advanced techniques

## Contents
- Split the correction
- Settle after the cut
- Overlap and advance
- Matching the trajectory, not the frame
- When the shapes will not match
- Rendered and animated shots
- Reading the cost map

## Split the correction

`align.py --split 0.4` puts 40 % of the scale, rotation and travel on the outgoing shot and 60 % on the incoming one, so both subjects meet part way. `render_cut.py --split 0.4 --lead-in 12 --settle 12` renders it from the unsplit matrix: the outgoing share eases in over the last frames of A (a push that arrives at the match) and the incoming share eases out.

It is most useful when B is framed tighter than A (scale below 1). Shrinking B would expose its edges; `--split 1` instead pushes in on A and leaves B untouched, at the price of enlarging A by `1/s` on its last frame.

The limit: at A's delivery size, splitting a scale correction greater than 1 means shot A gets smaller (`s^-share`), which needs material outside its delivery frame. It helps when A has headroom (UHD source, or a CG camera that can be widened) and not otherwise. `split.a.cover_zoom_needed` shows the cost. Translation and rotation can be shared more freely, since each side then moves less.

## Settle after the cut

`--settle N` holds the matched framing on the cut frame and reaches the shot's own framing N frames later. Scale is interpolated geometrically (`s^(1-e)`), so the zoom does not appear to accelerate as it approaches 1; the position follows the scale, and the angle follows the ease. Without rotation, a settle between two framings that both fill the frame never exposes an edge on the way.

- 8 to 16 frames at 24 fps for small corrections; longer if the change in scale exceeds about 1.2x.
- `in-out-sine` when B's action is calm; `out-cubic` when the cut lands on a hit and the move should be over quickly.
- Coverage is checked on every frame; the renderer refuses an exposed edge unless told otherwise.

## Overlap and advance

`find_cut.py --advance` sets where the incoming subject should be relative to the outgoing one:

| Value | Effect | Use |
|---|---|---|
| 1 | next position in the motion | default for graphic and movement matches |
| 0 | holds position one frame | a beat of emphasis on a slow action |
| -2 | replays 3 frames | continuity match on action |
| 2 or more | skips frames | compressing a slow action; reads as energy |

## Matching the trajectory, not the frame

For fast subjects the eye follows the path. Fit where A's subject would be 2 to 4 frames after the cut (position plus velocity times frames, plus gravity if it is falling) and check that B's subject passes through those places. `matchlib.describe` on each frame gives the centroids; `find_cut.track` gives per-frame velocity. `score.py` allows for the first frame of that travel when it is given the `find_cut.py` file, or `--expect dx,dy`. A pair that is perfect on frame one and diverges on frame three reads worse than a pair with a small offset that stays parallel.

## When the shapes will not match

In order of cost:

1. Move the cut to a frame where they are closer (mid-rotation, motion blur, a partial occlusion).
2. Match position and motion only, and let shape be a suggestion. State it in the plan.
3. Put the difference where the viewer is not looking: darken or defocus it in both shots.
4. Use an occluder that fills the frame for one or two frames. That is a different device; see the seamless-transitions skill.
5. A morph or dissolve. It is no longer a match cut, and should be chosen as a dissolve, not used as a repair.

Mirroring a shot to fix screen direction is acceptable only when nothing in it betrays the flip: no text, no asymmetric face, no handedness, no readable light direction continuity.

## Rendered and animated shots

Do not correct in post what the camera can be told to do.

- Project the same three world points through both cameras to get their pixel positions, run `align.py` on them, and apply the result to the incoming camera as a change of focal length (scale), lens shift (position) and roll (rotation). Re-render instead of warping.
- In motion design, define the carried element once (centre, radius, velocity) and build both scenes from those numbers. The cut is then exact by construction and these tools serve as the test.
- With motion blur on, keep the shutter the same on both sides; a sharp incoming frame after a blurred outgoing one reads as a stop.

## Reading the cost map

Rows are outgoing frames, columns incoming frames, bright is cheap, scaled between the lowest and highest cost in this search (the numbers are in the title, so compare them across searches, not the colours).

- A diagonal bright band: the takes share a phase; timing matters, pick within the band for the performance.
- A horizontal band: the outgoing frame matters and the incoming one hardly does (the incoming motion is steady).
- One isolated bright cell: probably a segmentation accident. Look at that pair before using it.
- Uniformly dark: the takes do not match in motion at any frame; change the take or the idea.
