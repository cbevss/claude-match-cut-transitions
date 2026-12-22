#!/usr/bin/env python3
"""Validate a match-pair plan and turn it into a shooting and editing sheet.

From the planned subject size in frame, focal length and object size it computes
camera distance for each side of every pair, and it flags pairs that cannot be
matched in post within the stated limits.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import matchlib as ml

TYPES = ("graphic", "movement", "action", "position", "colour")
DIRECTIONS = ("none", "left", "right", "up", "down", "toward", "away", "clockwise", "anticlockwise")


def camera_distance(focal_mm: float, object_m: float, fraction: float, sensor_height_mm: float) -> float:
    """Pinhole distance at which an object fills `fraction` of the frame height."""
    return focal_mm * object_m / (fraction * sensor_height_mm)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def check(plan: dict):
    """Return (errors, warnings, rows). Rows carry the derived numbers."""
    errors, warnings, rows = [], [], []
    plan = _dict(plan)
    delivery = _dict(plan.get("delivery"))
    for key in ("width", "height", "fps"):
        if not _number(delivery.get(key)) or delivery.get(key) <= 0:
            errors.append(f"delivery.{key} must be a positive number")
    limits = _dict(plan.get("limits"))
    max_scale = limits.get("max_upscale", 1.15)
    max_offset = limits.get("max_reposition_fraction", 0.08)
    pairs = plan.get("pairs")
    if not isinstance(pairs, list) or not pairs:
        errors.append("pairs must be a non-empty list")
        return errors, warnings, rows
    if errors:  # the pair arithmetic needs a valid frame size
        return errors, warnings, rows
    seen = set()
    for n, pair in enumerate(pairs, 1):
        if not isinstance(pair, dict):
            errors.append(f"pair {n}: must be an object")
            continue
        pid = str(pair.get("id") or f"pair {n}")
        if pid in seen:
            errors.append(f"{pid}: id is used twice")
        seen.add(pid)
        if pair.get("type") not in TYPES:
            errors.append(f"{pid}: type must be one of {', '.join(TYPES)}")
        for key in ("reason", "fallback"):
            if not str(pair.get(key, "")).strip():
                errors.append(f"{pid}: '{key}' is required")
        sides = {}
        for name in ("a", "b"):
            side = pair.get(name)
            if not isinstance(side, dict):
                errors.append(f"{pid}: shot '{name}' is missing")
                continue
            f = _dict(side.get("frame"))
            if not all(_number(f.get(k)) for k in ("x", "y", "height")) or not 0 < f.get("height", 0) <= 2 \
                    or not (0 <= f.get("x", -1) <= 1 and 0 <= f.get("y", -1) <= 1):
                errors.append(f"{pid}.{name}: frame needs x and y in 0..1 and height in 0..2 (fractions of the frame)")
                continue
            if side.get("direction", "none") not in DIRECTIONS:
                errors.append(f"{pid}.{name}: direction must be one of {', '.join(DIRECTIONS)}")
            info = {"frame": f, "direction": side.get("direction", "none"), "shot": side.get("shot", ""),
                    "subject": side.get("subject", ""), "distance_m": None}
            cam = side.get("camera")
            if cam is not None:
                cam = _dict(cam)
                need = ("focal_mm", "sensor_height_mm", "subject_height_m")
                if not all(_number(cam.get(k)) and cam.get(k) > 0 for k in need):
                    errors.append(f"{pid}.{name}: camera needs positive {', '.join(need)}")
                else:
                    info["distance_m"] = camera_distance(cam["focal_mm"], cam["subject_height_m"], f["height"],
                                                         cam["sensor_height_mm"])
                    info["focal_mm"] = cam["focal_mm"]
                    if info["distance_m"] * 1000 < 10 * cam["focal_mm"]:
                        warnings.append(f"{pid}.{name}: macro range; the distance formula is unreliable, set it by viewfinder")
            sides[name] = info
        if len(sides) != 2:
            continue
        fa, fb = sides["a"]["frame"], sides["b"]["frame"]
        scale = fa["height"] / fb["height"]
        dx, dy = (fa["x"] - fb["x"]), (fa["y"] - fb["y"])
        width, height = delivery["width"], delivery["height"]
        offset = math.hypot(dx * width, dy * height) / math.hypot(width, height)
        oversample = pair["b"].get("oversample", 1.0)
        if not _number(oversample) or oversample <= 0:
            errors.append(f"{pid}.b: oversample must be a positive number")
            continue
        upscale = scale / oversample
        if upscale > max_scale:
            warnings.append(f"{pid}: B would be enlarged {upscale:.2f}x (limit {max_scale}); move the B camera closer "
                            "or shoot B at higher resolution")
        if scale < 1:
            warnings.append(f"{pid}: B is shot larger than A, so matching in post shrinks B and exposes edges; "
                            "plan B at A's size or smaller, or push in on A")
        if offset > max_offset:
            warnings.append(f"{pid}: subject positions differ by {offset:.3f} of the diagonal (limit {max_offset})")
        da, db = sides["a"]["direction"], sides["b"]["direction"]
        if pair.get("type") in ("movement", "action"):
            if da == "none" or db == "none":
                errors.append(f"{pid}: a {pair.get('type')} match needs a direction on both sides")
            elif da != db:
                warnings.append(f"{pid}: A moves {da} and B moves {db}; a movement match carries one direction across")
        advance = pair.get("advance_frames", 1)
        rows.append({"id": pid, "type": pair.get("type"), "reason": pair.get("reason", ""),
                     "fallback": pair.get("fallback", ""), "scale_b_to_a": scale, "offset": offset,
                     "advance_frames": advance, "a": sides["a"], "b": sides["b"],
                     "out_event": pair.get("out_event", ""), "in_event": pair.get("in_event", "")})
    return errors, warnings, rows


def markdown(plan: dict, rows: list, warnings: list) -> str:
    d = plan["delivery"]
    out = [f"# Match pairs: {plan.get('title', 'untitled')}", "",
           f"Delivery {d['width']}x{d['height']} at {d['fps']} fps.", ""]
    for r in rows:
        out += [f"## {r['id']} ({r['type']})", "", f"Why this cut: {r['reason']}", "",
                "| Side | Shot | Subject | Centre x, y | Height | Direction | Lens | Distance |", "|---|---|---|---|---|---|---|---|"]
        for name in ("a", "b"):
            s = r[name]
            f = s["frame"]
            lens = f"{s['focal_mm']:g} mm" if s.get("focal_mm") else "-"
            dist = f"{s['distance_m']:.2f} m" if s["distance_m"] else "-"
            out.append(f"| {name.upper()} | {s['shot']} | {s['subject']} | {f['x']:.2f}, {f['y']:.2f} | {f['height']:.2f} "
                       f"| {s['direction']} | {lens} | {dist} |")
        out += ["", f"- Out on: {r['out_event']}", f"- In on: {r['in_event']}",
                f"- Action advance across the cut: {r['advance_frames']} frame(s)",
                f"- Residual to fix in post: scale B x{r['scale_b_to_a']:.2f}, reposition {r['offset']:.3f} of diagonal",
                f"- If it does not cut: {r['fallback']}", ""]
    if warnings:
        out += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    return "\n".join(out)


def draw(plan: dict, rows: list, path, width: int = 960) -> None:
    """Framing guides: each subject's target ellipse in its frame, A cyan and B magenta."""
    cv2 = ml.need_cv2()
    import numpy as np
    d = plan["delivery"]
    cell_w = width // 3
    cell_h = round(cell_w * d["height"] / d["width"])
    row_h = cell_h + 26
    canvas = np.full((row_h * len(rows), cell_w * 3, 3), 22, np.uint8)
    put = lambda s, x, y: cv2.putText(canvas, s, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (235, 235, 235), 1, cv2.LINE_AA)  # noqa: E731
    colours = {"a": (255, 255, 0), "b": (255, 0, 255)}
    for i, r in enumerate(rows):
        y0 = i * row_h
        put(f"{r['id']} ({r['type']})  scale x{r['scale_b_to_a']:.2f}  offset {r['offset']:.3f}", 6, y0 + 17)
        for c, names in enumerate((("a",), ("b",), ("a", "b"))):
            cell = np.full((cell_h, cell_w, 3), 40, np.uint8)
            for k in (1, 2):
                cv2.line(cell, (cell_w * k // 3, 0), (cell_w * k // 3, cell_h), (66, 66, 66), 1)
                cv2.line(cell, (0, cell_h * k // 3), (cell_w, cell_h * k // 3), (66, 66, 66), 1)
            for name in names:
                f = r[name]["frame"]
                centre = (round(f["x"] * cell_w), round(f["y"] * cell_h))
                radius = max(2, round(f["height"] * cell_h / 2))
                cv2.circle(cell, centre, radius, colours[name], 2, cv2.LINE_AA)
                cv2.drawMarker(cell, centre, colours[name], cv2.MARKER_CROSS, 8, 1)
                step = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}.get(r[name]["direction"])
                if step:
                    tip = (centre[0] + step[0] * cell_w // 6, centre[1] + step[1] * cell_h // 4)
                    cv2.arrowedLine(cell, centre, tip, colours[name], 2, cv2.LINE_AA, tipLength=0.3)
            canvas[y0 + 24: y0 + 24 + cell_h, c * cell_w: (c + 1) * cell_w] = cell
            cv2.rectangle(canvas, (c * cell_w, y0 + 24), ((c + 1) * cell_w - 1, y0 + 23 + cell_h), (110, 110, 110), 1)
    ml.write_image(path, canvas)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("plan", help="plan JSON (see templates/match-pair-plan.json)")
    p.add_argument("--markdown", help="write the sheet here")
    p.add_argument("--png", help="write framing guides here (needs OpenCV)")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    args = p.parse_args()
    plan = ml.load_json(args.plan)
    errors, warnings, rows = check(plan)
    for e in errors:
        print(f"ERROR {e}")
    for w in warnings:
        print(f"warn  {w}")
    if not errors:
        text = markdown(plan, rows, warnings)
        if args.markdown:
            path = Path(args.markdown)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
        else:
            print(text)
        if args.png:
            draw(plan, rows, args.png)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s), {len(rows)} pair(s)")
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    ml.run_cli(main)
