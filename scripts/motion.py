#!/usr/bin/env python3
"""Check that motion carries across a cut, using dense optical flow.

With masks or boxes, travel and expansion come from the subject's outline, which is
steadier than flow on fast or plain subjects; spin always comes from flow.
The last frames of shot A and the first frames of shot B are reduced to three
subject motions: travel (frame widths per second), expansion (growth per second,
an approach or push-in) and spin (degrees per second, positive clockwise).
Exit code 1 means the check failed.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

import matchlib as ml

ANALYSIS_WIDTH = 480
# House starting values; tighten for a hero cut.
TOLERANCE = {"direction_degrees": 30.0, "speed_ratio": 1.35, "spin_degrees_per_s": 45.0, "expansion_per_s": 0.25}
STILL = 0.02  # travel below this many frame widths per second counts as static
CAMERA_REVERSAL = 90.0  # degrees between background drifts that counts as a reversal


def flow_between(prev, nxt, method: str = "farneback"):
    cv2 = ml.need_cv2()
    g0, g1 = (cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in (prev, nxt))
    if method == "dis":
        return cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(g0, g1, None)
    # pyr_scale, levels, winsize, iterations, poly_n, poly_sigma, flags
    return cv2.calcOpticalFlowFarneback(g0, g1, None, 0.5, 4, 25, 5, 7, 1.5, 0)


def pair_motion(prev, nxt, mask=None, method: str = "farneback") -> dict:
    """Motion of one frame pair in pixels and radians per frame, plus the camera (background) drift."""
    flow = flow_between(prev, nxt, method)
    if mask is None:
        background = np.median(flow.reshape(-1, 2), axis=0)
        residual = np.linalg.norm(flow - background, axis=2)
        region = residual > max(0.5, 0.25 * float(np.percentile(residual, 99)))
        if region.sum() < 30:  # nothing moves on its own: a pan or a locked shot, so measure the whole frame
            region = np.ones(region.shape, bool)
    else:
        region = mask > 0
        background = np.median(flow[~region], axis=0) if (~region).any() else np.zeros(2)
    # Fit on the interior: flow at a silhouette edge mixes subject and background, and
    # the outline of a round subject hides its rotation.
    inner = ml.need_cv2().erode(region.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    if inner.sum() >= 200:
        region = inner
    if region.sum() < 30:
        return {"travel": [0.0, 0.0], "expansion": 0.0, "spin": 0.0, "background": background.tolist(), "pixels": 0}
    ys, xs = np.nonzero(region)
    v = flow[ys, xs].astype(np.float64)
    x = np.stack([xs, ys], axis=1) - np.array([xs.mean(), ys.mean()])
    # v = t + [[k, -w], [w, k]] x ; two rounds of trimmed least squares reject occlusion edges
    keep = np.ones(len(v), bool)
    for _ in range(3):
        n = keep.sum()
        rows = np.zeros((2 * n, 4))
        rows[0::2] = np.stack([np.ones(n), np.zeros(n), x[keep, 0], -x[keep, 1]], axis=1)
        rows[1::2] = np.stack([np.zeros(n), np.ones(n), x[keep, 1], x[keep, 0]], axis=1)
        sol = np.linalg.lstsq(rows, v[keep].reshape(-1), rcond=None)[0]
        tx, ty, k, w = sol
        fit = np.stack([tx + k * x[:, 0] - w * x[:, 1], ty + w * x[:, 0] + k * x[:, 1]], axis=1)
        err = np.linalg.norm(v - fit, axis=1)
        keep = err <= max(0.25, float(np.percentile(err, 80)))
    return {"travel": [float(tx), float(ty)], "expansion": float(k), "spin": float(w),
            "background": [float(b) for b in background], "pixels": int(region.sum())}


def shot_motion(frames, fps: float, masks=None, method: str = "farneback") -> dict:
    """Median motion over consecutive pairs, in resolution- and rate-independent units."""
    cv2 = ml.need_cv2()
    if len(frames) < 2:
        raise ml.MatchError("need at least two frames on each side of the cut")
    h, w = frames[0].shape[:2]
    k = min(1.0, ANALYSIS_WIDTH / w)
    size = (round(w * k), round(h * k))
    small = [cv2.resize(f, size, interpolation=cv2.INTER_AREA) if k < 1 else f for f in frames]
    pairs = []
    outline = [ml.describe(m) for m in masks] if masks is not None else None
    # an outline cut off by the frame edge no longer shows where the subject is or how big it is
    whole = outline and all(o["box"][0] > 0 and o["box"][1] > 0 and o["box"][0] + o["box"][2] < w
                            and o["box"][1] + o["box"][3] < h for o in outline)
    for i in range(len(small) - 1):
        mask = None
        if masks is not None:
            mask = cv2.resize(masks[i], size, interpolation=cv2.INTER_NEAREST)
        pair = pair_motion(small[i], small[i + 1], mask, method)
        if whole:
            pair["travel"] = [(outline[i + 1]["centroid"][n] - outline[i]["centroid"][n]) * size[n] / (w, h)[n] for n in (0, 1)]
            pair["expansion"] = 0.5 * math.log(outline[i + 1]["area"] / outline[i]["area"])
        pairs.append(pair)
    med = lambda key: np.median(np.array([p[key] for p in pairs], float), axis=0)  # noqa: E731
    return {
        "travel": (med("travel") * fps / size[0]).tolist(),
        "expansion": float(med("expansion") * fps),
        "spin": float(math.degrees(med("spin")) * fps),
        "camera": (med("background") * fps / size[0]).tolist(),
        "pairs": len(pairs),
        "travel_from": "outline" if whole else "flow",
    }


def continuity(a: dict, b: dict, matrix=None, tolerance=None) -> dict:
    """Compare two shot_motion results; matrix is the alignment applied to shot B."""
    tol = dict(TOLERANCE, **(tolerance or {}))
    va = np.array(a["travel"])
    vb = np.array(b["travel"])
    if matrix is not None:
        vb = matrix[:2, :2] @ vb  # scaling and rotating shot B scales and rotates its motion
    sa, sb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
    failures, direction, ratio = [], None, None
    if sa >= STILL and sb >= STILL:
        cos = float(np.clip(va @ vb / (sa * sb), -1, 1))
        direction = math.degrees(math.acos(cos))
        ratio = sb / sa
        if direction > tol["direction_degrees"]:
            failures.append(f"direction changes by {direction:.0f} degrees (limit {tol['direction_degrees']:.0f})")
        if max(ratio, 1 / ratio) > tol["speed_ratio"]:
            failures.append(f"speed ratio B/A is {ratio:.2f} (allowed {1 / tol['speed_ratio']:.2f} to {tol['speed_ratio']:.2f})")
    elif max(sa, sb) >= 2 * STILL:
        failures.append("one side moves and the other is still")
    if abs(b["spin"] - a["spin"]) > tol["spin_degrees_per_s"]:
        failures.append(f"spin jumps from {a['spin']:.0f} to {b['spin']:.0f} degrees per second")
    if abs(b["expansion"] - a["expansion"]) > tol["expansion_per_s"]:
        failures.append(f"expansion jumps from {a['expansion']:+.2f} to {b['expansion']:+.2f} per second")
    ca, cb = np.array(a["camera"], float), np.array(b["camera"], float)
    if matrix is not None:
        cb = matrix[:2, :2] @ cb
    na, nb = float(np.linalg.norm(ca)), float(np.linalg.norm(cb))
    if na >= 2 * STILL and nb >= 2 * STILL and math.degrees(math.acos(float(np.clip(ca @ cb / (na * nb), -1, 1)))) > CAMERA_REVERSAL:
        failures.append("camera drift reverses across the cut")
    return {
        "a": _round(a), "b_as_seen": _round(dict(b, travel=vb.tolist(), camera=cb.tolist())),
        "speed_a": round(sa, 4), "speed_b": round(sb, 4),
        "direction_difference_degrees": None if direction is None else round(direction, 1),
        "speed_ratio_b_over_a": None if ratio is None else round(ratio, 3),
        "failures": failures, "pass": not failures,
    }


def _round(d):
    return {k: ([round(float(x), 4) for x in v] if isinstance(v, list) else round(v, 4) if isinstance(v, float) else v)
            for k, v in d.items()}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True, help="shot A: video or folder of stills")
    p.add_argument("--b", required=True, help="shot B")
    p.add_argument("--out-frame", type=int, required=True, help="last frame of A that is shown (0-based)")
    p.add_argument("--in-frame", type=int, default=0, help="first frame of B that is shown (0-based)")
    p.add_argument("--window", type=int, default=4, help="frames measured on each side (default 4)")
    p.add_argument("--fps-a", type=float, help="needed for stills; read from video otherwise")
    p.add_argument("--fps-b", type=float)
    p.add_argument("--method", choices=("farneback", "dis"), default="farneback")
    p.add_argument("--matrix", help="align.py JSON applied to shot B")
    p.add_argument("--mask-subject", action="store_true",
                   help="segment the subject on plain backgrounds instead of using whatever moves")
    p.add_argument("--box-a", help="rough subject box x,y,w,h on --out-frame, tracked back through the window")
    p.add_argument("--box-b", help="rough subject box on --in-frame, tracked forward")
    p.add_argument("--mask-a", help="folder of masks for A, one per frame of the shot")
    p.add_argument("--mask-b")
    p.add_argument("--out")
    args = p.parse_args()
    if args.window < 2:
        raise ml.MatchError("--window must be at least 2")
    start = args.out_frame - args.window + 1
    if start < 0:
        raise ml.MatchError("--out-frame is too early for the window")
    fa = ml.read_frames(args.a, start, args.window)
    fb = ml.read_frames(args.b, args.in_frame, args.window)
    fps_a = args.fps_a or ml.video_fps(args.a)
    fps_b = args.fps_b or ml.video_fps(args.b)
    if not fps_a or not fps_b:
        raise ml.MatchError("frame rate unknown: pass --fps-a and --fps-b")
    if len(fa) < args.window:
        raise ml.MatchError("--out-frame is past the end of shot A")

    def masks(frames, first, folder, box, name, at):
        if not (folder or box or args.mask_subject):
            return None
        return ml.sequence_masks(frames, first, folder, ml.parse_numbers(box, 4, name) if box else None, at)

    masks_a = masks(fa, start, args.mask_a, args.box_a, "--box-a", len(fa) - 1)
    masks_b = masks(fb, args.in_frame, args.mask_b, args.box_b, "--box-b", 0)
    result = continuity(shot_motion(fa, fps_a, masks_a, args.method), shot_motion(fb, fps_b, masks_b, args.method),
                        ml.load_matrix(args.matrix) if args.matrix else None)
    ml.emit(result, args.out)
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    ml.run_cli(main)
