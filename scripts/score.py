#!/usr/bin/env python3
"""Score how well an outgoing frame and an incoming frame match: shape, position, scale, colour.

Pass the last frame of shot A and the first frame of shot B. Add --matrix (from
align.py) to score shot B as it will be seen after alignment.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

import matchlib as ml

# A score reaches 0 at these errors. House starting values, not perceptual constants.
LIMITS = {"position": 0.08, "scale": math.log(1.3), "angle": 30.0, "colour": 50.0}
WEIGHTS = {"shape": 0.3, "position": 0.3, "scale": 0.2, "colour": 0.2}


def _normalised(mask, info, side: int = 256):
    """Mask recentred and rescaled to a fixed area, so shape is judged on its own."""
    k = (side * 0.45) / math.sqrt(info["area"])
    m = ml.anchored(k, 0.0, info["centroid"], (side / 2, side / 2))
    return ml.warp(mask, m, (side, side)) > 0


def _iou(a, b) -> float:
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def _lab_mean(image, region):
    cv2 = ml.need_cv2()
    lab = cv2.cvtColor(image.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
    return lab[region].mean(axis=0) if region.any() else None


def compare(img_a, mask_a, img_b, mask_b, expected=(0.0, 0.0)) -> dict:
    """Both frames must already be the same size.

    expected is how far B's subject should sit from A's: zero for a held match, or the
    distance the subject travels in the frame of time that passes on the cut.
    """
    cv2 = ml.need_cv2()
    if img_a.shape != img_b.shape:
        raise ml.MatchError("frames differ in size; align shot B first or resize it to shot A")
    h, w = img_a.shape[:2]
    a, b = ml.describe(mask_a), ml.describe(mask_b)
    offset = [b["centroid"][0] - a["centroid"][0], b["centroid"][1] - a["centroid"][1]]
    position = math.hypot(offset[0] - expected[0], offset[1] - expected[1]) / math.hypot(w, h)
    scale_ratio = math.sqrt(b["area"] / a["area"])
    shape_iou = _iou(_normalised(mask_a, a), _normalised(mask_b, b))
    ca, _ = cv2.findContours(mask_a, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cb, _ = cv2.findContours(mask_b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    hu = float(cv2.matchShapes(max(ca, key=cv2.contourArea), max(cb, key=cv2.contourArea), cv2.CONTOURS_MATCH_I1, 0.0))
    axis = None
    if a["elongation"] > 1.15 and b["elongation"] > 1.15:  # a round subject has no usable axis
        axis = (b["axis_degrees"] - a["axis_degrees"] + 90.0) % 180.0 - 90.0
    colours = {}
    for name, ra, rb in (("subject", mask_a > 0, mask_b > 0), ("background", mask_a == 0, mask_b == 0)):
        la, lb = _lab_mean(img_a, ra), _lab_mean(img_b, rb)
        if la is not None and lb is not None:
            colours[name] = {"delta_e76": float(np.linalg.norm(lb - la)), "delta_L": float(lb[0] - la[0]),
                             "delta_a": float(lb[1] - la[1]), "delta_b": float(lb[2] - la[2])}
    delta_e = float(np.mean([c["delta_e76"] for c in colours.values()]))
    scores = {
        "shape": shape_iou,
        "position": max(0.0, 1 - position / LIMITS["position"]),
        "scale": max(0.0, 1 - abs(math.log(scale_ratio)) / LIMITS["scale"]),
        "colour": max(0.0, 1 - delta_e / LIMITS["colour"]),
    }
    return {
        "scores": {k: round(v, 4) for k, v in scores.items()},
        "total": round(sum(WEIGHTS[k] * v for k, v in scores.items()), 4),
        "measured": {
            "box_a": a["box"], "box_b": b["box"],
            "offset_px": [round(v, 2) for v in offset], "expected_offset_px": [round(float(v), 2) for v in expected],
            "position_of_diagonal": round(position, 5),
            "scale_ratio_b_over_a": round(scale_ratio, 4), "overlap_iou": round(_iou(mask_a > 0, mask_b > 0), 4),
            "shape_iou": round(shape_iou, 4), "hu_distance_i1": round(hu, 5),
            "axis_difference_degrees": None if axis is None else round(axis, 2),
            "colour": {k: {n: round(v, 2) for n, v in c.items()} for k, c in colours.items()},
        },
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True, help="shot A: video, image or folder of stills")
    p.add_argument("--b", required=True, help="shot B")
    p.add_argument("--frame-a", type=int, default=0, help="outgoing frame index in A (0-based)")
    p.add_argument("--frame-b", type=int, default=0, help="incoming frame index in B (0-based)")
    p.add_argument("--box-a", help="rough subject box x,y,w,h (GrabCut)")
    p.add_argument("--box-b")
    p.add_argument("--mask-a", help="subject mask image, white is subject")
    p.add_argument("--mask-b")
    p.add_argument("--matrix", help="align.py JSON to apply to shot B before scoring")
    p.add_argument("--expect", help="offset dx,dy in pixels that the motion calls for (default: from a find_cut.py "
                   "matrix file when the frames are its chosen pair, otherwise 0,0)")
    p.add_argument("--min-total", type=float, help="exit 1 if the total score is below this")
    p.add_argument("--out")
    args = p.parse_args()
    a, b = ml.read_frame(args.a, args.frame_a), ml.read_frame(args.b, args.frame_b)
    box = lambda t, n: ml.parse_numbers(t, 4, n) if t else None  # noqa: E731
    mask_a = ml.subject_mask(a, box(args.box_a, "--box-a"), args.mask_a)
    mask_b = ml.subject_mask(b, box(args.box_b, "--box-b"), args.mask_b)
    if args.matrix:
        m = ml.load_matrix(args.matrix)
        size = (a.shape[1], a.shape[0])
        b, mask_b = ml.warp(b, m, size), ml.warp(mask_b, m, size)
    expected = [0.0, 0.0]
    if args.expect:
        expected = ml.parse_numbers(args.expect, 2, "--expect")
    elif args.matrix:
        data = ml.load_json(args.matrix)
        if (data.get("out_frame"), data.get("in_frame")) == (args.frame_a, args.frame_b):
            expected = data.get("expected_offset", expected)
    result = compare(a, mask_a, b, mask_b, expected)
    ml.emit(result, args.out)
    return 1 if args.min_total is not None and result["total"] < args.min_total else 0


if __name__ == "__main__":
    ml.run_cli(main)
