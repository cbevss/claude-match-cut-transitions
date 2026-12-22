#!/usr/bin/env python3
"""Draw onion-skin overlays of the outgoing and incoming frames, before and after alignment.

Styles: blend (50/50), edges (A cyan, B magenta, coincident white on dimmed
blend) and difference (black where identical).
"""
from __future__ import annotations

import argparse

import numpy as np

import matchlib as ml

STYLES = ("edges", "blend", "difference")


def overlay(a, b, style: str = "edges"):
    cv2 = ml.need_cv2()
    if a.shape != b.shape:
        raise ml.MatchError("frames differ in size")
    if style == "blend":
        return cv2.addWeighted(a, 0.5, b, 0.5, 0)
    if style == "difference":
        return cv2.absdiff(a, b)
    base = (cv2.addWeighted(a, 0.5, b, 0.5, 0) * 0.35).astype(np.uint8)
    for frame, colour in ((a, (255, 255, 0)), (b, (255, 0, 255))):
        edges = cv2.dilate(cv2.Canny(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), 60, 150), np.ones((2, 2), np.uint8))
        layer = np.zeros_like(base)
        layer[edges > 0] = colour
        base = cv2.max(base, layer)
    return base


def label(image, text: str):
    cv2 = ml.need_cv2()
    out = image.copy()
    k = max(0.4, out.shape[1] / 1100)
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, k, 1)
    cv2.rectangle(out, (0, 0), (tw + 16, th + 16), (0, 0, 0), -1)
    cv2.putText(out, text, (8, th + 8), cv2.FONT_HERSHEY_SIMPLEX, k, (255, 255, 255), 1, cv2.LINE_AA)
    return out


def grid(rows, width: int):
    cv2 = ml.need_cv2()
    out = []
    for row in rows:
        cell = width // len(row) - 4  # 2 px border each side
        cells = [cv2.resize(c, (cell, round(c.shape[0] * cell / c.shape[1])), interpolation=cv2.INTER_AREA) for c in row]
        out.append(np.hstack([np.pad(c, ((2, 2), (2, 2), (0, 0)), constant_values=60) for c in cells]))
    return np.vstack(out)


def sheet(a, b, matrix=None, styles=("edges", "blend"), width: int = 960):
    size = (a.shape[1], a.shape[0])
    rows = [[label(a, "A out"), label(ml.warp(b, np.eye(3), size), "B in")]]
    versions = [("before", ml.warp(b, np.eye(3), size))]
    if matrix is not None:
        versions.append(("after", ml.warp(b, matrix, size)))
    for name, frame in versions:
        rows.append([label(overlay(a, frame, s), f"{name}: {s}") for s in styles])
    return grid(rows, width)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--frame-a", type=int, default=0)
    p.add_argument("--frame-b", type=int, default=0)
    p.add_argument("--matrix", help="align.py or find_cut.py JSON; adds the 'after' row")
    p.add_argument("--style", choices=STYLES, action="append", help="repeat for several (default edges and blend)")
    p.add_argument("--width", type=int, default=960)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    image = sheet(ml.read_frame(args.a, args.frame_a), ml.read_frame(args.b, args.frame_b),
                  ml.load_matrix(args.matrix) if args.matrix else None,
                  tuple(args.style or ("edges", "blend")), args.width)
    ml.write_image(args.out, image)
    print(args.out)
    return 0


if __name__ == "__main__":
    ml.run_cli(main)
