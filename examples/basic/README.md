# Basic: two stills, two boxes

Demonstrates the smallest match: a clock face (shot A) and a smaller, off-centre wheel (shot B). One box per shot gives scale and position. The boxes cannot express rotation, so the wheel's spokes stay 12 degrees off the clock marks; the intermediate example fixes that with landmarks.

```bash
python examples/basic/run.py
```

Expected: `out/basic/onion.png`; scale 1.439; position score about 1.00 and scale score about 0.99 after alignment; a warning that shot B is enlarged 1.44x, which on real footage means using a higher-resolution source.

Status: Tested on Windows 11, Python 3.13.14, OpenCV 5.1.0, NumPy 2.5.5.
