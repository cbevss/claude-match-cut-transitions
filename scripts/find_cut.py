#!/usr/bin/env python3
"""Choose the cut frames: rank every (last frame of A, first frame of B) pair.

A good incoming frame shows the subject where the outgoing motion would have
taken it one frame later, at the same size, shape and velocity. Subjects are
segmented against plain backgrounds, tracked from one box, or read from mask folders.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

import matchlib as ml
from score import _iou, _normalised

# The error that costs 1.0 on each term. transform is deliberately lenient: it only breaks ties.
# House starting values, not perceptual constants.
UNIT = {"position": 0.02, "scale": 0.08, "shape": 0.20, "velocity": 0.004, "transform": 1.0}


def track(frames, masks) -> list:
    """Centroid, size and backward-difference velocity (pixels per frame) for every frame."""
    info = [ml.describe(m) for m in masks]
    for i, item in enumerate(info):
        j, k = (i - 1, i) if i > 0 else (0, 1)
        item["velocity"] = [info[k]["centroid"][n] - info[j]["centroid"][n] for n in (0, 1)] if len(info) > 1 else [0.0, 0.0]
        item["shape"] = _normalised(masks[i], item)
    if len(info) > 1:  # the first frame has only a forward difference
        info[0]["velocity"] = [info[1]["centroid"][n] - info[0]["centroid"][n] for n in (0, 1)]
    return info


def pair_cost(a: dict, b: dict, size, mode: str, matrix=None, advance: int = 1) -> dict:
    diag = math.hypot(*size)
    target = np.array(a["centroid"]) + advance * np.array(a["velocity"])
    if mode == "per-pair":
        m = ml.anchored(math.sqrt(a["area"] / b["area"]), 0.0, b["centroid"], target)
    else:
        m = matrix if matrix is not None else np.eye(3)
    scale = ml.decompose(m)["scale"]
    centre = ml.apply(m, b["centroid"])[0]
    velocity = m[:2, :2] @ np.array(b["velocity"])
    terms = {
        "position": float(np.linalg.norm(centre - target)) / diag / UNIT["position"],
        "scale": abs(math.log(math.sqrt(b["area"] / a["area"]) * scale)) / UNIT["scale"],
        "shape": (1 - _iou(a["shape"], b["shape"])) / UNIT["shape"],
        "velocity": float(np.linalg.norm(velocity - np.array(a["velocity"]))) / size[0] / UNIT["velocity"],
    }
    if mode == "per-pair":  # prefer pairs that need little correction
        shift = float(np.linalg.norm(centre - np.array(b["centroid"]))) / diag
        terms["transform"] = (abs(math.log(scale)) + shift) / UNIT["transform"]
    cost = math.sqrt(sum(v * v for v in terms.values()) / len(terms))
    return {"cost": cost, "terms": terms, "matrix": m, "expected": (target - np.array(a["centroid"])).tolist()}


def search(info_a, info_b, size, out_range, in_range, mode="none", matrix=None, advance=1):
    """info_a and info_b are indexed by frame number (a list or a dict)."""
    grid = np.full((len(out_range), len(in_range)), np.nan)
    ranked = []
    for r, i in enumerate(out_range):
        for c, j in enumerate(in_range):
            res = pair_cost(info_a[i], info_b[j], size, mode, matrix, advance)
            grid[r, c] = res["cost"]
            ranked.append((res["cost"], i, j, res))
    ranked.sort(key=lambda t: (t[0], t[1], t[2]))
    return grid, ranked


def heatmap(grid, out_range, in_range, best, path) -> None:
    cv2 = ml.need_cv2()
    cell = max(8, min(36, 720 // max(grid.shape)))
    low, high = float(grid.min()), float(grid.max())
    norm = (grid - low) / max(high - low, 1e-9)
    img = cv2.applyColorMap((255 * (1 - norm)).astype(np.uint8), cv2.COLORMAP_VIRIDIS)
    img = cv2.resize(img, (grid.shape[1] * cell, grid.shape[0] * cell), interpolation=cv2.INTER_NEAREST)
    r, c = out_range.index(best[0]), in_range.index(best[1])
    cv2.rectangle(img, (c * cell, r * cell), ((c + 1) * cell - 1, (r + 1) * cell - 1), (255, 255, 255), 2)
    canvas = np.full((img.shape[0] + 56, max(img.shape[1] + 70, 430), 3), 24, np.uint8)
    canvas[36:36 + img.shape[0], 60:60 + img.shape[1]] = img
    put = lambda s, x, y: cv2.putText(canvas, s, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (235, 235, 235), 1, cv2.LINE_AA)  # noqa: E731
    put(f"cut cost {low:.2f} (bright) to {high:.2f} (dark)  best: out {best[0]}, in {best[1]}", 8, 15)
    put(f"in frame B {in_range[0]}..{in_range[-1]} ->", 60, 30)
    put(f"out {out_range[0]}", 4, 36 + cell - 2)
    put(f"{out_range[-1]}", 30, 36 + img.shape[0] - 2)
    ml.write_image(path, canvas)


def _load(path, text, what, mask_folder, box):
    """Read only the candidate range (plus a neighbour for velocity). Returns (range, frame size, info by frame)."""
    first, last = (int(v) for v in ml.parse_numbers(text, 2, what)) if text else (1, None)
    if first < 0 or (last is not None and last < first):
        raise ml.MatchError(f"{what} must be first,last with 0 <= first <= last")
    start = max(0, first - 1)
    frames = ml.read_frames(path, start, None if last is None else max(last - start + 1, 2))
    if last is not None and start + len(frames) <= last:
        raise ml.MatchError(f"{what} {first},{last} is outside the shot (0 to {start + len(frames) - 1})")
    if len(frames) < 2:
        raise ml.MatchError("both shots need at least two frames")
    if last is None:
        last = start + len(frames) - 1
    masks = ml.sequence_masks(frames, start, mask_folder, box, first - start)
    info = {start + n: item for n, item in enumerate(track(frames, masks))}
    return list(range(first, last + 1)), (frames[0].shape[1], frames[0].shape[0]), info


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--out-range", help="candidate last frames of A, first,last (default all but frame 0)")
    p.add_argument("--in-range", help="candidate first frames of B, first,last")
    p.add_argument("--align", choices=("none", "per-pair", "fixed"), default="per-pair",
                   help="per-pair solves position and scale for each pair; fixed uses --matrix")
    p.add_argument("--matrix")
    p.add_argument("--advance", type=int, default=1,
                   help="frames of action between out and in: 1 continues, 0 or negative repeats action")
    p.add_argument("--box-a", help="rough subject box x,y,w,h on the first frame of --out-range; tracked from there")
    p.add_argument("--box-b", help="the same for the first frame of --in-range")
    p.add_argument("--mask-a", help="folder of masks for A, one per frame of the shot")
    p.add_argument("--mask-b")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--heatmap", help="write a cost heat map PNG")
    p.add_argument("--out")
    args = p.parse_args()
    ml.same_rate(args.a, args.b)
    if args.align == "fixed" and not args.matrix:
        raise ml.MatchError("--align fixed needs --matrix")
    box = lambda t, n: ml.parse_numbers(t, 4, n) if t else None  # noqa: E731
    out_range, size, info_a = _load(args.a, args.out_range, "--out-range", args.mask_a, box(args.box_a, "--box-a"))
    in_range, size_b, info_b = _load(args.b, args.in_range, "--in-range", args.mask_b, box(args.box_b, "--box-b"))
    if size != size_b:
        raise ml.MatchError("shots differ in size; scale them to one working size first")
    matrix = ml.load_matrix(args.matrix) if args.matrix else None
    grid, ranked = search(info_a, info_b, size, out_range, in_range, args.align, matrix, args.advance)
    best = []
    for cost, i, j, res in ranked[: args.top]:
        best.append({"out_frame": i, "in_frame": j, "cost": round(cost, 4),
                     "terms": {k: round(v, 3) for k, v in res["terms"].items()},
                     **{k: round(v, 4) for k, v in ml.decompose(res["matrix"]).items()}})
    top = ranked[0]
    if args.heatmap:
        heatmap(grid, out_range, in_range, (top[1], top[2]), args.heatmap)
    ml.emit({"size": list(size), "advance": args.advance, "out_frame": top[1], "in_frame": top[2],
             "expected_offset": [round(v, 3) for v in top[3]["expected"]],
             "anchor_b": [round(v, 3) for v in info_b[top[2]]["centroid"]],
             "best": best, "matrix": top[3]["matrix"].tolist()}, args.out)
    return 0


if __name__ == "__main__":
    ml.run_cli(main)
