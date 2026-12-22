---
name: match-cut-transitions
description: "Plan, align and verify match cuts: graphic, movement, action, position and colour matches. Solves scale, rotation and position between two shots, scores frame pairs, checks motion with optical flow, picks the cut frames, draws onion skins. Use when a match cut jumps, the subject shifts or changes size across a cut, or two shots must line up. Not for wipes or whips (seamless-transitions) or retiming (speed-ramping)."
license: MIT
compatibility: "Scripts need Python 3.10+ with NumPy and OpenCV; rendering video needs FFmpeg with libx264. Tested with Python 3.13, NumPy 2.5.5, OpenCV 5.1.0 and FFmpeg 9.1."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: editing
---

# Match Cut Transitions

A match cut works when the thing the viewer is looking at is, on the first frame of the new shot, where the old shot said it would be. Treat it as a measurement problem with an editorial reason on top: decide what carries across (shape, position, motion, colour), measure it on both sides, correct what post can correct, and send back to the shoot what it cannot.

## Settle first

Inspect before asking: frame size and frame rate of both sources (`ffprobe`; the tools refuse videos whose rates differ, so conform first), their native resolution against delivery (the headroom for punching in), whether they are shot, rendered or still to be made, and whether a music grid fixes the cut frame.

Ask only what changes the result:

- What is the one thing that should carry across the cut, and why this cut? Without a reason, propose a plain cut instead.
- Can either side still be reshot, re-rendered or reframed? A CG shot should be fixed in the camera, not in post.
- May the incoming shot be scaled, and by how much before softness is unacceptable?

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Two round or boxy subjects, level | `align.py` with one box per shot, `--mode height` | Matching width when the shapes differ in aspect |
| Tilted or irregular subject, rotation matters | `align.py` with 3 or more corresponding points | Two points: they always fit, so nothing is tested |
| Points from a feature matcher, some wrong | `align.py --robust` | Plain least squares with outliers |
| No coordinates to hand | `score.py` on the two frames: it prints a tight `box_a` and `box_b` (plain background, or from a loose `--box-a/--box-b`) | Estimating boxes from a downscaled picture |
| Shot B framed tighter than A | `render_cut.py --split 1`: push in on A over its last frames, B untouched | Shrinking B, which exposes its edges |
| Shots not made yet | `plan_sheet.py`: target framing and camera distance | "Fix it in post" above about 1.15x enlargement |
| Moving subject, free choice of frames | `find_cut.py`, then `motion.py`; on a busy background give each a loose `--box-a/--box-b` and it tracks the subject | Aligning first and picking the frame by eye |
| Moving subject, cut fixed to a beat | Fix the out frame, search only the in range | Retiming inside this skill (speed-ramping) |
| Perspective differs (top view against three quarter) | Reshoot, or accept a looser graphic match | Homography warps on live footage: parallax gives it away |
| Match is only tonal | Grade both sides; `score.py` reports the Lab offsets | Dissolving to hide it |

## Workflow

1. **State the match.** One sentence: type, subject, direction, reason. Exit: it names what the eye follows across the cut.
2. **Pick candidate frames** on both sides (a range, not one frame). Exit: both ranges contain the event (peak of the pose, mid-travel, settled shape).
3. **Choose the cut frames** for moving subjects with `find_cut.py`. Exit: the chosen pair is in a low band of the heat map, not an isolated pixel.
4. **Align** with `align.py` (or keep the matrix `find_cut.py` wrote). Exit: residual RMS under about 2 % of subject size, enlargement within the limit, no exposed edge.
5. **Onion skin** with `onion.py`, before and after. Exit: the silhouettes coincide where the viewer looks; internal detail may differ.
6. **Score** with `score.py`. Give it the `find_cut.py` file for a moving subject, so that the one frame of travel across the cut is not counted as an error. Exit: position and scale at 0.8 or better; read low shape or colour scores as facts to decide on, not as failures.
7. **Check motion** with `motion.py`. Exit: it passes, or each failure is intentional and written down.
8. **Render** with `render_cut.py` and watch the cut at speed, three times, without pausing. Exit: the eye does not have to search after the cut. Then check it with sound.

## Rules and reasons

1. **Match the point of attention, not the bounding box of everything.** Viewers track faces, hands and the moving thing; a background that jumps is tolerated, an eye line that jumps is not.
2. **The first incoming frame is one frame further on, not a copy.** A repeated position reads as a stutter. `find_cut.py --advance 1` encodes this.
3. **For continuity match on action, try repeating about 3 frames of the action** (`--advance -2`). An overlap of three frames (about 125 ms) was judged continuous in a study cited in `references/fundamentals.md`; test it, do not assume it.
4. **Give the incoming shot movement.** In a lab study, removing motion after match-action cuts made viewers catch more of them; removing motion before did not. Do not cut to a shot that stops dead.
5. **Carry direction across.** Left-to-right leaving stays left-to-right arriving. Compare after the alignment transform, because rotating shot B rotates its motion.
6. **Speed is measured in frame widths per second**, so different frame rates and resolutions compare correctly.
7. **One dimension drives scale.** For a standing figure use height; for a dial use height or area. Report the aspect mismatch rather than stretching non-uniformly.
8. **Positive angles turn clockwise on screen** in these tools (y points down). `cv2.getRotationMatrix2D` is the opposite sign.
9. **Settle, do not snap back.** If shot B was punched in only to make the match, ease it to its own framing over 8 to 16 frames (`--settle 12`) once the cut has been read. Never start the move before the cut frame.
10. **Sound sells it.** One continuous sound or a hit on the cut frame does part of the work; lay it in the edit (the renderer is picture only).
11. **Never send a match to FFmpeg's `perspective` filter with hand-computed corners.** It works on pixel indices; use the filter string `align.py` prints.

## Failure, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| Subject hops on the cut | Centres matched by box including shadows or hair | Re-box the part the eye follows, or use points |
| Size pops | Width matched on shapes of different aspect | `--mode height` or `area`; reshoot if mismatch exceeds 1.1 |
| Stutter | In frame repeats the out position | Advance 1; check `--advance` |
| Black or smeared edges | Correction shrinks, shifts or rotates B | `render_cut.py --split 1` when B is the larger; else `--cover` (loses scale match), a plate behind, or reframe B |
| Soft incoming shot | Enlargement above native pixels | Higher-resolution source, or move the camera closer |
| Motion reverses | Screen direction flipped between setups | Mirror only if nothing readable (text, faces, hands) is in frame; else reshoot |
| `no subject found` or wrong region | Auto segmentation needs a plain background | `--box-a/--box-b` (GrabCut, tracked by `find_cut.py` and `motion.py`) or `--mask-a/--mask-b` |
| Spin reported far too low | Little texture, or a round outline | `--mask-subject` or boxes; trust travel, check spin by eye |
| Travel reads low, or expansion appears from nowhere | Flow on a fast, spinning or noisy subject | `--box-a/--box-b`: travel then comes from the outline |
| Uneven motion after conforming 30 to 24 fps | Dropped frames make unequal steps | Retime the shot properly (speed-ramping) before searching |

## Acceptance criteria

House starting values; tighten for a hero cut.

- Position error on the cut frame, against where the motion should have arrived: at most 1.6 % of the frame diagonal (position score 0.8 or better).
- Size error: at most 5 % (scale score about 0.8 or better).
- Point residual RMS: under 2 % of the subject's size.
- Travel direction within 30 degrees; speed ratio between 0.74 and 1.35 after alignment.
- Incoming enlargement no more than 1.15x native pixels, no exposed edge on any frame.
- Watched at full speed with sound, the eye does not hunt after the cut.

## Scripts

All take `--help`. Frame numbers are 0-based and every video frame counts from the start of its file. Exit codes: 0 done, 1 a check failed (`score.py --min-total`, `motion.py`, `plan_sheet.py`), 2 bad input.

```bash
python "${CLAUDE_SKILL_DIR}/scripts/make_test_shots.py" --out demo                                  # synthetic pairs with known truth
python "${CLAUDE_SKILL_DIR}/scripts/align.py" --size 640,360 --points demo/dial_points.json --out dial.json
python "${CLAUDE_SKILL_DIR}/scripts/align.py" --size 1920,1080 --box-a 760,240,420,600 --box-b 900,380,300,430 --mode height --cover --out m.json
python "${CLAUDE_SKILL_DIR}/scripts/find_cut.py" --a demo/ball.mp4 --b demo/lantern.mp4 --out-range 6,24 --in-range 1,20 --out cut.json --heatmap cost.png
python "${CLAUDE_SKILL_DIR}/scripts/motion.py" --a demo/ball.mp4 --b demo/lantern.mp4 --out-frame 11 --in-frame 13 --matrix cut.json
python "${CLAUDE_SKILL_DIR}/scripts/score.py" --a demo/dial_a.png --b demo/dial_b.png --matrix dial.json
python "${CLAUDE_SKILL_DIR}/scripts/onion.py" --a demo/dial_a.png --b demo/dial_b.png --matrix dial.json --out onion.png
python "${CLAUDE_SKILL_DIR}/scripts/render_cut.py" --a demo/ball.mp4 --b demo/lantern.mp4 --out-frame 11 --in-frame 13 --matrix cut.json --settle 12 --out cut.mp4
python "${CLAUDE_SKILL_DIR}/scripts/plan_sheet.py" "${CLAUDE_SKILL_DIR}/templates/match-pair-plan.json" --markdown sheet.md --png guides.png
```

- `align.py`: boxes or points to a similarity matrix, with coverage, upscaling, `--split` and an FFmpeg filter string.
- `find_cut.py`: ranks frame pairs; writes the winning matrix.
- `motion.py`: travel, expansion, spin and camera drift on each side, verdict.
- `score.py`: shape, position, scale and colour scores for one frame pair, plus the measured boxes.
- `onion.py`: edge, blend or difference overlays.
- `render_cut.py`: the joined shot; `--settle` eases B home, `--split` with `--lead-in` moves part of the correction onto A; `--print-command` for a pure FFmpeg version.
- `plan_sheet.py`: validates a plan, computes camera distances, draws framing guides.
- `matchlib.py`: the shared geometry, importable.

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | You need the types, the transform maths, coordinate conventions or the perception evidence |
| `references/workflows.md` | Running a graphic, action, movement or colour match, or planning a shoot |
| `references/advanced-techniques.md` | Splitting a correction, settling, overlap, hiding what will not match, CG shots |
| `references/quality-control.md` | Signing off a cut |
| `references/troubleshooting.md` | A script fails or a result looks wrong |
| `references/compatibility.md` | Different versions, what was tested, measured accuracy limits |
| `references/sources.md` | A claim needs its source |
| `examples/basic/README.md` | Aligning two stills from boxes |
| `examples/intermediate/README.md` | A rotated graphic match delivered through FFmpeg |
| `examples/advanced/README.md` | Cut search, motion check and render on two clips |
| `templates/match-pair-plan.json` | Writing a plan (`templates/match-plan.schema.json` describes it) |

## Related skills

- `seamless-transitions`: wipes, whips, zoom-throughs and morphs, when the shots do not share anything to match.
- `speed-ramping`: retiming so the motion arrives at the right speed or frame.
- `cinematic-storyboarding`: planning the whole shot list around the pairs.
- `cinematic-trailer-editing`: where in the music and structure the match lands.
- `visual-storytelling`: whether the comparison the cut makes means anything.

If a neighbour is not installed, say the task is outside this skill, give the basic answer, and continue with the match.
