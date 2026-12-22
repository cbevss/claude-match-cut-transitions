<p align="center">
  <img src="assets/banner.svg" alt="Match Cut Transitions: Cuts that land because shape, position and motion line up" width="100%">
</p>

# Match Cut Transitions

> With this skill installed, Claude can measure two shots, solve the transform that lines them up, choose the cut frames and check that motion carries across.

[![Validate](https://github.com/cbevss/claude-match-cut-transitions/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-match-cut-transitions/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-match-cut-transitions?sort=semver)](https://github.com/cbevss/claude-match-cut-transitions/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A skill for planning and finishing match cuts: graphic, action, movement, position and colour. It gives Claude a working method and a set of small command-line tools that turn "line these two shots up" into numbers that can be checked.

![Onion skin of a clock face and a wheel before and after alignment](assets/previews/onion-before-after.png)

Produced by `scripts/onion.py` in `examples/intermediate/run.py` (OpenCV 5.1.0) from synthetic shots drawn by `scripts/make_test_shots.py`. Cyan is the outgoing outline, magenta the incoming one, white where they coincide.

## What it does

- Solves scale, rotation and position between two shots from boxes or landmarks, and reports residuals, exposed edges and enlargement.
- Scores a frame pair for shape, position, size and colour.
- Measures travel, spin and approach on both sides of a cut with optical flow.
- Ranks every candidate pair of cut frames.
- Draws onion skins and renders the aligned cut, optionally easing the incoming shot back to its own framing or pushing the outgoing shot into the match.
- Validates a match-pair plan before the shoot and works out camera distances.

## Use cases

- A product shape that becomes another shape in the next scene of a commercial.
- Continuity between a wide and a close-up shot separately, with the action meant to read as one.
- Carrying a throw, a spin or a push-in from one location to another.
- Briefing a shoot so the second half of a match is framed correctly on the day.
- Finding why an existing match cut jumps.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-match-cut-transitions --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-match-cut-transitions --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-match-cut-transitions.git ~/.claude/skills/match-cut-transitions
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-match-cut-transitions.git "$HOME\.claude\skills\match-cut-transitions"`. For a single project, clone into `.claude/skills/match-cut-transitions` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/match-cut-transitions`.

To update: `npx skills update match-cut-transitions --global`. To remove: `npx skills remove match-cut-transitions --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request is about matching two shots, or you can call it with `/match-cut-transitions`.

```text
Line up the coffee cup in cup.mp4 with the clock face at the end of clock.mp4 so I can match cut between them.
This match cut jumps. Here are both clips, the cut is at frame 62. What is wrong?
Find the best frames to cut from the thrown frisbee to the drone lifting off.
Which of these four takes of the door closing continues the action from the wide shot?
We shoot the second half of a graphic match tomorrow. Work out framing and camera distance from this still.
Shot B is framed tighter than shot A. Push in on the end of A so they match, then cut.
Make an onion-skin comparison of the last frame of shot 3 and the first frame of shot 4.
```

## Example output

`examples/advanced/run.py` cuts from a tossed ball to a rising lantern. The search chose out frame 11 and in frame 13; after a 1.36x alignment the travel direction differs by 0.8 degrees and the speed ratio is 1.03.

![A ball rising across the frame cuts to a lantern continuing the same motion](assets/previews/match-cut.gif)

Rendered by `scripts/render_cut.py` (FFmpeg 9.1), converted to GIF by `examples/make_previews.py`.

The cost of every candidate pair, from `scripts/find_cut.py`:

![Heat map of cut costs with the best pair outlined](assets/previews/cut-cost-heatmap.png)

The intermediate example, a clock face to a wheel:

| Score | Before | After |
|---|---|---|
| Position | 0.00 | 1.00 |
| Scale | 0.00 | 0.99 |
| Shape | 0.99 | 0.99 |
| Colour | 0.67 | 0.67 |

Framing guides for the fictional plan in `templates/match-pair-plan.json`, from `scripts/plan_sheet.py`:

![Framing guides for three planned match pairs](assets/previews/plan-sheet.png)

## Compatibility

| Item | Status |
|---|---|
| Windows 11, Python 3.13.14, NumPy 2.5.5, OpenCV 5.1.0 | Tested |
| FFmpeg 9.1 with libx264 | Tested |
| Ubuntu (CI runner), macOS | Documented, not tested |
| OpenCV 4.x, Python 3.10 to 3.12 | Documented, not tested |
| Transferring the matrix to NLE keyframes | Conceptual |

Details and measured accuracy are in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: nothing beyond Claude Code.

To run the scripts: Python 3.10 or newer, NumPy, OpenCV (`opencv-python-headless`), and FFmpeg with libx264 for video rendering.

```bash
python -m pip install numpy opencv-python-headless
```

## Repository structure

```text
SKILL.md               working method, decision table, rules
references/            maths, workflows, advanced practice, checklists, fixes, sources
scripts/matchlib.py    geometry, segmentation and file handling
scripts/align.py       similarity solver
scripts/score.py       frame-pair scorer
scripts/motion.py      optical-flow continuity check
scripts/find_cut.py    cut-frame search
scripts/onion.py       overlays
scripts/render_cut.py  aligned render
scripts/plan_sheet.py  plan validator and sheet
scripts/make_test_shots.py  synthetic shots with known geometry
examples/              basic, intermediate, advanced, preview builder
templates/             match-pair plan and its schema
tests/                 pytest suite
assets/                banner and previews
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The tests cover the solver against the numeric example in Umeyama's paper and random transforms, edge-coverage arithmetic, mask measurements, scoring, flow against textured shapes with known motion, cut-frame selection, box tracking on a busy background, frame-rate refusal, coverage during a settle, the plan checker, each script's `--help`, and (when FFmpeg is on PATH) that the `perspective` filter lands where the OpenCV warp does and that a render has the expected frame count.

Local result on Windows 11 with Python 3.13.14, OpenCV 5.1.0 and FFmpeg 9.1: 68 passed, 0 failed, 0 skipped; without FFmpeg on PATH, 64 passed and 4 skipped. CI runs the same two commands on Ubuntu without installing FFmpeg; that run has not been observed. No camera footage was tested.

## Troubleshooting

- "no subject found": the automatic mask needs a plain background. Pass `--box-a` and `--box-b`, or masks.
- "shot A runs at ... fps and shot B at ...": conform one shot to the other's rate first.
- "shot B exposes an edge": the correction does not fill the frame. Re-solve with `--cover`, use `render_cut.py --split 1` if B is the larger shot, or pick another in frame.
- Flipped or wildly rotated result: two landmarks are swapped; check `residual_px`.
- "frame rate unknown": pass `--fps-a` and `--fps-b` for folders of stills.

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Can it find matching shots in a library of footage?** It scores pairs you give it. You can loop `score.py` over frame grabs, but it has no index or recognition model. For ranking candidates across many shots, see the research system in [Match Cutting](https://arxiv.org/abs/2210.05766), which published code and a labelled dataset.

**Does it correct perspective?** No. It uses position, scale and rotation only, because a perspective warp on footage with depth usually shows.

**Does it handle audio?** No. The render is picture only.

**Will it work on 4K?** The geometry does. Rendering holds all frames in memory, so trim long shots first.

**Why are my rotation signs opposite to OpenCV's?** These tools treat positive as clockwise on screen.

## Known limitations

- Tested only on synthetic shots, including one pair with textured, noisy backgrounds; real footage will need masks or boxes more often.
- Automatic segmentation assumes one subject on a plain background; box tracking (GrabCut) needs the subject to differ in colour from what surrounds it.
- Both videos must run at the same frame rate; the tools stop and say so rather than convert.
- Optical flow reads spin low, badly so on sparsely textured objects.
- 8-bit processing; use it to solve transforms and finish HDR or log material elsewhere.
- Square pixels assumed.
- The thresholds are starting values chosen by the author, not perceptual constants.

## Related skills

- [seamless-transitions](https://github.com/cbevss/claude-seamless-transitions): wipes, whips, zoom-throughs, morphs.
- [speed-ramping](https://github.com/cbevss/claude-speed-ramping): retiming into the cut.
- [cinematic-storyboarding](https://github.com/cbevss/claude-cinematic-storyboarding): shot planning as a whole.
- [cinematic-trailer-editing](https://github.com/cbevss/claude-cinematic-trailer-editing): placing cuts in trailer structure and music.
- [visual-storytelling](https://github.com/cbevss/claude-visual-storytelling): whether the comparison carries meaning.

All skills in the collection: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party media is bundled; all images are generated by the repository's code.
