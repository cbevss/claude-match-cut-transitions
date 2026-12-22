# Intermediate: rotated graphic match through FFmpeg

Demonstrates a graphic match solved from three corresponding landmarks (centre and two rim features), scored before and after, and delivered with FFmpeg's `perspective` filter as an alternative to the Python renderer.

```bash
python examples/intermediate/run.py
```

Expected: scale 1.439, rotation 12 degrees, residual below 1e-6 px; position and scale scores go from 0 to about 1; colour stays near 0.67 because the wheel is darker than the clock face, which is a grading decision and not an alignment fault; the FFmpeg result differs from the OpenCV warp by about 0.04 of 255 on average.

Files appear in `out/intermediate/`. Without FFmpeg the last step is skipped.

Status: Tested on Windows 11, Python 3.13.14, OpenCV 5.1.0, FFmpeg 9.1.
