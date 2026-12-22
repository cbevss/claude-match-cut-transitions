# Compatibility

| Item | Status | Detail |
|---|---|---|
| Windows 11, Python 3.13.14 | Tested | All scripts, examples and tests |
| NumPy 2.5.5 | Tested | |
| OpenCV 5.1.0 (opencv-python-headless 5.1.0.95) | Tested | `estimateAffinePartial2D`, `calcOpticalFlowFarneback`, `DISOpticalFlow_create`, `grabCut`, `matchShapes`, `warpAffine`, video decode |
| FFmpeg 9.1 (n9.1-55-g7b14643730) with libx264 | Tested | `perspective` with `sense=destination`, `trim`, `concat`, rawvideo pipe, GIF palette |
| Ubuntu in GitHub Actions | Documented, not tested | The workflow runs the validator and tests; FFmpeg tests skip if it is absent |
| macOS | Documented, not tested | No platform-specific code |
| Python 3.10 to 3.12 | Documented, not tested | Syntax only needs 3.10 |
| OpenCV 4.x | Documented, not tested | The functions used exist in 4.x; 5.x moved some between modules |
| Older FFmpeg | Documented, not tested | The filters used are long-standing; only the variable-frame-rate command in troubleshooting needs `-fps_mode` (5.1 or newer) |
| NLE or compositor keyframes from the matrix | Conceptual | Conversion given in `references/workflows.md` |

## Measured here

### FFmpeg `perspective` against OpenCV

A white disc was warped by both. With corners computed from the index-space matrix the disc centroids agreed within 0.1 px for a 2x enlargement and for 1.4x with 14 degrees of rotation (tested). With continuous corners the 2x case was 0.5 px off on both axes. On a `yuv420p` input the chroma planes followed the luma to within half a pixel.

### Optical flow accuracy

Synthetic textured disc (the `_textured` generator in `tests/test_tools.py`), radius 80 px, on a flat background, 640x360, 24 fps, analysed at 480 wide:

| Motion | True | Farneback | DIS (medium preset) |
|---|---|---|---|
| Travel, widths/s | 0.225, -0.150 | 0.225, -0.150 | 0.136, -0.082 |
| Spin, degrees/s | 72 | 62 | 54 |
| Expansion, 1/s | 0.36 | 0.32 | -0.13 (wrong sign) |

Farneback is the default for that reason. `--method dis` is kept as a second opinion on small motions.

Spin is the weak channel. On a disc with sparse markings turning at 96 degrees/s, the automatic moving region read about 12 and `--mask-subject` about 60. Compare spin between two shots of similar texture, and confirm by eye.

### Outline against flow on a busy background

A textured ellipse, 190 px wide, crossing a textured, slightly drifting and noisy 1280x720 background at 0.304 widths/s while its texture spun at 120 degrees/s. Farneback with the automatic moving region read 0.238 and invented an expansion of 0.12 /s. With `--box-a` the outline gave 0.302 and 0.00. Spin read 68. Box tracking put the centroid within 1 px of the true position on the chosen frame.

## Not tested

- Camera footage. Every test image here is synthetic, so segmentation and flow on real material (noise, motion blur, rolling shutter, busy backgrounds) have no measurement behind them.
- Interlaced, anamorphic (non-square pixel), HDR or 10-bit sources. Desqueeze anamorphic material before measuring.
