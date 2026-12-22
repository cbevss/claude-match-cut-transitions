# Fundamentals

## Contents
- Kinds of match
- The similarity transform
- Coordinates and sign conventions
- Sizing a match from two boxes
- Coverage and resolution
- Motion across a cut
- What the perception research supports
- Where match cuts sit among editing priorities

## Kinds of match

| Kind | What carries across | Measured by | Typical job |
|---|---|---|---|
| Graphic (shape) | Outline and size of a form | shape IoU, position, scale | A metaphor or an ellipsis: this circle is that circle |
| Position | Where the point of attention sits | centroid offset | Keeping the eye still through a change of world |
| Movement | Direction, speed, spin or approach | flow channels | Energy carried from one thing into another |
| Action | The same action continued from another angle or place | phase of the action plus movement | Continuity; the cut should go unnoticed |
| Colour | A dominant hue or luminance | Lab difference | Binding two places; usually a support for one of the above |

A graphic match is meant to be noticed; a match on action is meant not to be. That decides the tolerance: a metaphorical cut can survive a visible change of texture and light, a continuity cut cannot.

## The similarity transform

Post can change four things about the incoming shot without distorting it: horizontal position, vertical position, uniform scale, rotation. That is a similarity, `p' = s R p + t`.

Given corresponding points `x_i` (shot B) and `y_i` (shot A), the least squares solution (Umeyama, 1991) is:

```text
mu_x, mu_y      means of the two sets
var_x           mean squared distance of x from mu_x
Sigma           mean of (y_i - mu_y)(x_i - mu_x)^T
U D V^T         SVD of Sigma
S               diag(1, 1), or diag(1, -1) when det(U) det(V) < 0
R = U S V^T
s = trace(D S) / var_x
t = mu_y - s R mu_x
```

The `S` term matters: without it, mirrored or badly paired points return a reflection with a small residual, and the shot comes out flipped. The paper's own example (`(0,0), (1,0), (0,2)` onto `(0,0), (-1,0), (0,2)`) gives `s = 0.721`, `t = (-0.8, 0.4)`; `tests/test_geometry.py` checks it.

With rotation disallowed, `R = I` and `s = trace(Sigma) / var_x`.

`cv2.estimateAffinePartial2D` estimates the same four degrees of freedom robustly (RANSAC by default, threshold 3 px, then Levenberg-Marquardt refinement on inliers). Use it when correspondences come from a matcher and some are wrong; use the closed form for hand-placed points, where every point should count.

Choosing points: take features that exist on both sides and are far apart (rim at 12 and at 4 o'clock, two eyes and chin, both ends of an edge). Three is the minimum that tests anything, because two points are always fitted exactly.

## Coordinates and sign conventions

- Continuous pixel coordinates: (0, 0) is the top left corner of the frame, pixel `i` covers `[i, i+1]`, a box `x,y,w,h` is centred on `x + w/2`.
- y points down, so a positive angle turns clockwise on screen. `cv2.getRotationMatrix2D` treats positive as anticlockwise.
- OpenCV warps and FFmpeg `perspective` address pixel centres by integer index. The same matrix must be conjugated by a half pixel: `M_index = T(-0.5) M T(0.5)`. Passing continuous corners to `perspective` put a 2x enlargement 0.5 px off in the measurement recorded in `references/compatibility.md`.

## Sizing a match from two boxes

| `--mode` | Scale | Use for |
|---|---|---|
| height | ha / hb | People, bottles, anything standing |
| width | wa / wb | Horizontal forms: horizons, vehicles in profile |
| area | sqrt(wa ha / wb hb) | Blobs of similar proportion, dials |
| diagonal | ratio of diagonals | Compromise when aspects differ slightly |
| fit | min of width and height ratios | B must not exceed A's box |

The aspect mismatch is `(wa/ha) / (wb/hb)`, inverted if below 1. No uniform scale removes it.

## Coverage and resolution

Any correction that shrinks, shifts or rotates shot B can expose its edges. For a rotation by θ about the centre of a W x H frame, the zoom that hides them is `cos θ + (W/H) sin θ` for landscape frames: 10 degrees on 16:9 costs 1.29x. Rotation is therefore expensive; 2 to 3 degrees is cheap, 10 is a reshoot question.

`cover_zoom_needed` in the `align.py` output is the further zoom about the matched subject that fills the frame. Applying it keeps position and breaks size by the same factor.

Enlargement relative to native pixels is `s / oversample`. A UHD source delivered at HD has 2x in hand. The default warning limit, 1.15x, is a house value: judge the real footage, noise and sharpening included.

## Motion across a cut

`motion.py` fits the subject's flow field with four numbers, `v = t + [[k, -w], [w, k]] (x - c)`:

| Channel | Meaning | Unit reported |
|---|---|---|
| travel `t` | movement across the frame | frame widths per second |
| expansion `k` | getting larger (approach, push-in) or smaller | 1/s |
| spin `w` | rotation in the picture plane, positive clockwise | degrees per second |

Speed in frame widths per second is independent of resolution and frame rate. A subject crossing the frame in two seconds moves at 0.5; at 1920 wide and 24 fps that is 40 px per frame.

With `--box-a/--box-b`, `--mask-a/--mask-b` or `--mask-subject`, travel and expansion are taken from the subject's outline (centroid and area) instead, which is more accurate; `travel_from` in the output says which was used. Spin always comes from flow.

The median flow of the background is reported separately as `camera`, and a reversal across the cut fails the check. When nothing moves on its own, as in a pan, the whole frame is measured, so `travel` equals the camera move.

## What the perception research supports

- Viewers often miss cuts while watching film. In Smith and Henderson (2008), a quarter of edits joining two viewpoints of the same scene went undetected, a third when the edit coincided with a sudden onset of motion.
- Smith and Martin-Portugues Santacreu removed motion before or after match-action cuts from feature films. With sound, intact cuts were missed 14.1 % of the time, without pre-cut motion 11.5 % (not significantly different), without post-cut motion 7.8 %, without either 6.7 %. Without sound the differences between cut types disappeared, although the interaction between sound and cut type was itself only marginal (p = .096). Practical reading: keep the incoming shot moving, and judge cuts with their audio.
- The same paper cites Shimamura and colleagues (2014): an overlap of three frames, about 125 ms, across a match-action cut was perceived as continuous.

These are laboratory detection tasks on particular clips. They support tendencies, not a frame-exact rule.

## Where match cuts sit among editing priorities

Walter Murch ranks six things a cut should serve: emotion, story, rhythm, eye-trace, the two-dimensional plane of the screen, three-dimensional space, with emotion weighted above the rest together (51 %). A match cut mostly serves eye-trace and the screen plane, which are low on that list. If the only argument for a pair of frames is that the shapes line up, and the moment is wrong for the performance or the music, move the cut and re-solve.
