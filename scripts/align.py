#!/usr/bin/env python3
"""Solve the similarity transform that lines shot B up with shot A.

Inputs are either one box per shot (x,y,width,height) or corresponding points.
The result is written as JSON: 3x3 matrix, scale, rotation, residuals, edge
coverage, upscaling, an FFmpeg filter and warnings.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

import matchlib as ml


def solve(args) -> dict:
    size = [int(v) for v in ml.parse_numbers(args.size, 2, "--size")]
    size_b = [int(v) for v in ml.parse_numbers(args.size_b, 2, "--size-b")] if args.size_b else size
    warnings = []
    extra = {}
    if args.points:
        data = ml.load_json(args.points)
        src, dst = data.get("b"), data.get("a")
        if not src or not dst:
            raise ml.MatchError('the points file needs "a": [[x,y],...] and "b": [[x,y],...]')
        if args.robust:
            cv2 = ml.need_cv2()
            cv2.setRNGSeed(0)
            fit, inliers = cv2.estimateAffinePartial2D(
                np.float64(src), np.float64(dst), method=cv2.RANSAC, ransacReprojThreshold=args.threshold)
            if fit is None:
                raise ml.MatchError("RANSAC found no similarity; check the correspondences")
            keep = inliers.ravel().astype(bool)
            extra["inliers"] = [bool(k) for k in keep]
            src_fit, dst_fit = np.asarray(src, float)[keep], np.asarray(dst, float)[keep]
        else:
            src_fit, dst_fit = np.asarray(src, float), np.asarray(dst, float)
        m = ml.umeyama(src_fit, dst_fit, rotation=not args.no_rotation, weights=None if args.robust else data.get("weights"))
        res = ml.residuals(m, src_fit, dst_fit)
        anchor_b = src_fit.mean(axis=0)
        spread = float(np.sqrt(((dst_fit - dst_fit.mean(axis=0)) ** 2).sum(axis=1).mean()))
        extra["residual_px"] = {"rms": float(np.sqrt((res ** 2).mean())), "max": float(res.max())}
        if len(src_fit) == 2:
            warnings.append("two points always fit exactly (rotation on); add a third to test the match")
        if spread and extra["residual_px"]["rms"] > 0.08 * spread:
            warnings.append("residual is large against the subject size: the shapes differ, or points are paired wrongly")
    elif args.box_a and args.box_b:
        box_a = ml.parse_numbers(args.box_a, 4, "--box-a")
        box_b = ml.parse_numbers(args.box_b, 4, "--box-b")
        m = ml.from_boxes(box_b, box_a, args.mode, args.degrees)
        anchor_b = np.array([box_b[0] + box_b[2] / 2, box_b[1] + box_b[3] / 2])
        extra["aspect_mismatch"] = ml.aspect_mismatch(box_b, box_a)
        if extra["aspect_mismatch"] > 1.1:
            warnings.append(f"boxes differ in aspect by {extra['aspect_mismatch']:.2f}x; only the '{args.mode}' dimension matches")
    else:
        raise ml.MatchError("give --points FILE, or both --box-a and --box-b")

    anchor_a = ml.apply(m, anchor_b)[0]
    zoom = ml.cover_zoom(m, size_b, size, anchor_a)
    if args.cover and zoom > 1.0:
        if math.isinf(zoom):
            warnings.append("cannot cover: the target position maps outside shot B")
        else:
            m = ml.zoom_about(zoom, anchor_a) @ m
            warnings.append(f"--cover added {zoom:.3f}x zoom about the subject; subject scale is now off by that factor")
            extra["cover_zoom_applied"] = zoom
            zoom = 1.0
    d = ml.decompose(m)
    upscale = d["scale"] / args.oversample
    if upscale > args.max_upscale:
        warnings.append(f"shot B is enlarged {upscale:.2f}x past its native pixels (limit {args.max_upscale}); "
                        "use a higher-resolution source for B, reshoot closer, or --split if shot A has headroom")
    if zoom > 1.0:
        need = "unbounded" if math.isinf(zoom) else f"{zoom:.3f}x"
        warnings.append(f"shot B does not fill the frame (needs {need} more zoom): use --cover, a plate behind it, or reframe")
    result = {
        "size": size, "size_b": size_b, "matrix": [[float(v) for v in row] for row in m],
        **d, "anchor_b": [float(v) for v in anchor_b], "anchor_a": [float(v) for v in anchor_a],
        "cover_zoom_needed": None if math.isinf(zoom) else zoom, "upscale": upscale, **extra,
    }
    if list(size) == list(size_b):
        result["ffmpeg_filter"] = ml.ffmpeg_perspective(m, size)
    if args.split:
        ma, mb = ml.split_transform(m, anchor_b, args.split)
        result["split"] = {
            "share_on_a": args.split,
            "a": {"matrix": ma.tolist(), **ml.decompose(ma),
                  "cover_zoom_needed": _finite(ml.cover_zoom(ma, size, size, ml.apply(mb, anchor_b)[0]))},
            "b": {"matrix": mb.tolist(), **ml.decompose(mb),
                  "cover_zoom_needed": _finite(ml.cover_zoom(mb, size_b, size, ml.apply(mb, anchor_b)[0]))},
        }
    result["warnings"] = warnings
    return result


def _finite(v):
    return None if math.isinf(v) else v


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920,1080", help="output (shot A) frame size W,H (default 1920,1080)")
    p.add_argument("--size-b", help="shot B frame size if it differs from --size")
    p.add_argument("--box-a", help="subject box in shot A: x,y,w,h")
    p.add_argument("--box-b", help="subject box in shot B: x,y,w,h")
    p.add_argument("--mode", choices=ml.BOX_MODES, default="height", help="box dimension that must match (default height)")
    p.add_argument("--degrees", type=float, default=0.0, help="rotation to apply with boxes, positive is clockwise on screen")
    p.add_argument("--points", help='JSON {"a": [[x,y],...], "b": [[x,y],...], "weights": [...]}')
    p.add_argument("--no-rotation", action="store_true", help="fit scale and position only")
    p.add_argument("--robust", action="store_true", help="reject mismatched points with OpenCV RANSAC first")
    p.add_argument("--threshold", type=float, default=3.0, help="RANSAC inlier distance in pixels (default 3)")
    p.add_argument("--cover", action="store_true", help="add the zoom needed to hide shot B's edges")
    p.add_argument("--split", type=float, default=0.0, help="share of the correction moved onto shot A (0 to 1)")
    p.add_argument("--oversample", type=float, default=1.0,
                   help="shot B source width divided by the width given in --size-b (2 for a UHD source measured at HD)")
    p.add_argument("--max-upscale", type=float, default=1.15, help="warn above this enlargement (default 1.15)")
    p.add_argument("--out", help="also write the JSON here")
    args = p.parse_args()
    ml.emit(solve(args), args.out)
    return 0


if __name__ == "__main__":
    ml.run_cli(main)
