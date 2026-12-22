"""Geometry and I/O shared by the match-cut tools.

Coordinates are continuous pixel coordinates: (0, 0) is the top left CORNER of the
top left pixel, x points right, y points down, and a box [x, y, w, h] has its
centre at (x + w/2, y + h/2). Because y points down, a positive rotation angle
turns clockwise on screen. Matrices are 3x3 and map shot B into shot A's frame.

The geometry needs only NumPy. OpenCV is imported when pixels are read or written.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


class MatchError(Exception):
    """A problem the user can fix; the message says how."""


def need_cv2():
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise MatchError("OpenCV is required: pip install opencv-python-headless numpy") from exc
    return cv2


def run_cli(main) -> None:
    """Exit 2 with a readable message for user errors instead of a traceback."""
    try:
        sys.exit(main())
    except MatchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)


# ---------------------------------------------------------------- transforms

def similarity(scale: float = 1.0, degrees: float = 0.0, tx: float = 0.0, ty: float = 0.0) -> np.ndarray:
    r = math.radians(degrees)
    c, s = scale * math.cos(r), scale * math.sin(r)
    return np.array([[c, -s, tx], [s, c, ty], [0.0, 0.0, 1.0]])


def anchored(scale: float, degrees: float, source_point, target_point) -> np.ndarray:
    """Similarity with the given scale and angle that sends source_point to target_point."""
    m = similarity(scale, degrees)
    m[:2, 2] = np.asarray(target_point, float) - m[:2, :2] @ np.asarray(source_point, float)
    return m


def decompose(m: np.ndarray) -> dict:
    return {
        "scale": float(math.hypot(m[0, 0], m[1, 0])),
        "degrees": float(math.degrees(math.atan2(m[1, 0], m[0, 0]))),
        "tx": float(m[0, 2]),
        "ty": float(m[1, 2]),
    }


def apply(m: np.ndarray, points) -> np.ndarray:
    p = np.atleast_2d(np.asarray(points, float))
    return p @ m[:2, :2].T + m[:2, 2]


def umeyama(source, target, rotation: bool = True, weights=None) -> np.ndarray:
    """Least-squares similarity (Umeyama 1991) sending source points to target points.

    Reflections are excluded. With rotation=False only scale and translation are fitted.
    """
    x, y = np.asarray(source, float), np.asarray(target, float)
    if x.shape != y.shape or x.ndim != 2 or x.shape[1] != 2:
        raise MatchError("point sets must both be N x 2 lists of equal length")
    if len(x) < 2:
        raise MatchError("at least two corresponding points are needed")
    w = np.ones(len(x)) if weights is None else np.asarray(weights, float)
    if len(w) != len(x) or np.any(w < 0) or w.sum() <= 0:
        raise MatchError("weights must be non-negative, one per point, and not all zero")
    w = w / w.sum()
    mx, my = w @ x, w @ y
    xc, yc = x - mx, y - my
    var_x = float(w @ (xc ** 2).sum(axis=1))
    if var_x < 1e-12:
        raise MatchError("the source points coincide; pick points that are spread apart")
    cov = (yc * w[:, None]).T @ xc
    if rotation:
        u, d, vt = np.linalg.svd(cov)
        sign = np.ones(2)
        if np.linalg.det(u) * np.linalg.det(vt) < 0:
            sign[1] = -1.0
        r = u @ np.diag(sign) @ vt
        c = float((d * sign).sum() / var_x)
    else:
        r = np.eye(2)
        c = float(np.trace(cov) / var_x)
    if c <= 0:
        raise MatchError("no positive scale fits these points; check the point order (mirrored?)")
    m = np.eye(3)
    m[:2, :2] = c * r
    m[:2, 2] = my - c * r @ mx
    return m


def residuals(m: np.ndarray, source, target) -> np.ndarray:
    return np.linalg.norm(apply(m, source) - np.asarray(target, float), axis=1)


BOX_MODES = ("height", "width", "area", "diagonal", "fit")


def from_boxes(box_b, box_a, mode: str = "height", degrees: float = 0.0) -> np.ndarray:
    """Similarity placing box_b's centre on box_a's centre with a matched dimension."""
    (bx, by, bw, bh), (ax, ay, aw, ah) = map(_box, (box_b, box_a))
    ratios = {
        "height": ah / bh,
        "width": aw / bw,
        "area": math.sqrt((aw * ah) / (bw * bh)),
        "diagonal": math.hypot(aw, ah) / math.hypot(bw, bh),
        "fit": min(aw / bw, ah / bh),
    }
    if mode not in ratios:
        raise MatchError(f"box mode must be one of {', '.join(BOX_MODES)}")
    return anchored(ratios[mode], degrees, (bx + bw / 2, by + bh / 2), (ax + aw / 2, ay + ah / 2))


def aspect_mismatch(box_b, box_a) -> float:
    """1.0 when the two boxes have the same shape ratio; uniform scale cannot close the rest."""
    (_, _, bw, bh), (_, _, aw, ah) = map(_box, (box_b, box_a))
    r = (aw / ah) / (bw / bh)
    return float(max(r, 1.0 / r))


def _box(b):
    if len(b) != 4 or b[2] <= 0 or b[3] <= 0:
        raise MatchError(f"a box is x,y,width,height with positive size, got {b}")
    return [float(v) for v in b]


# ---------------------------------------------------------------- coverage

def cover_zoom(m: np.ndarray, source_size, output_size, anchor) -> float:
    """Smallest extra zoom about `anchor` (output space) that hides every edge of shot B.

    1.0 means the transform already covers the frame. math.inf means the anchor
    itself falls outside shot B, so zooming about it can never fill the frame.
    """
    sw, sh = source_size
    ow, oh = output_size
    inv = np.linalg.inv(m)
    a = apply(inv, anchor)[0]
    eps = 1e-6
    if not (-eps <= a[0] <= sw + eps and -eps <= a[1] <= sh + eps):
        return math.inf
    need = 1.0
    for corner in ((0, 0), (ow, 0), (ow, oh), (0, oh)):
        d = apply(inv, corner)[0] - a  # zooming by k shrinks this vector by 1/k
        for axis, limit in ((0, sw), (1, sh)):
            if d[axis] > eps:
                room = limit - a[axis]
            elif d[axis] < -eps:
                room = a[axis]
            else:
                continue
            if room <= eps:
                if abs(d[axis]) > 1e-4:
                    return math.inf
                continue
            need = max(need, abs(d[axis]) / room)
    return float(need) if need > 1.0 + 1e-9 else 1.0


def zoom_about(k: float, point) -> np.ndarray:
    return anchored(k, 0.0, point, point)


def split_transform(m: np.ndarray, anchor_b, share: float):
    """Share a B-to-A correction between both shots.

    Returns (ma, mb): apply ma to shot A and mb to shot B. Both subjects then meet
    at an intermediate position, scale and angle. share=0 leaves A untouched.
    """
    if not 0.0 <= share <= 1.0:
        raise MatchError("share must be between 0 and 1")
    d = decompose(m)
    pb = np.asarray(anchor_b, float)
    pa = apply(m, pb)[0]  # where the subject sits in shot A
    meet = pa + share * (pb - pa)
    mb = anchored(d["scale"] ** (1 - share), d["degrees"] * (1 - share), pb, meet)
    ma = anchored(d["scale"] ** (-share), -d["degrees"] * share, pa, meet)
    return ma, mb


EASES = {
    "linear": lambda t: t,
    "out-cubic": lambda t: 1 - (1 - t) ** 3,
    "in-out-sine": lambda t: 0.5 - 0.5 * math.cos(math.pi * t),
}


def settle(m: np.ndarray, anchor_b, frames: int, ease: str = "in-out-sine") -> list:
    """Per-frame matrices that start at the matched transform and end at shot B's own framing.

    Scale is interpolated geometrically so the apparent zoom speed stays even, and the
    position follows the scale. Without rotation the whole move is then a blend of its two
    end states, so if both of those fill the frame every frame between them does too.
    Index 0 is the cut frame (exactly m); index frames is the identity.
    """
    if frames < 1:
        raise MatchError("settle needs at least one frame")
    if ease not in EASES:
        raise MatchError(f"ease must be one of {', '.join(EASES)}")
    d = decompose(m)
    pb = np.asarray(anchor_b, float)
    pa = apply(m, pb)[0]
    out = []
    for i in range(frames + 1):
        e = EASES[ease](i / frames)
        scale = d["scale"] ** (1 - e)
        left = (scale - 1) / (d["scale"] - 1) if abs(d["scale"] - 1) > 1e-6 else 1 - e  # share of the move still to go
        out.append(anchored(scale, d["degrees"] * (1 - e), pb, pb + left * (pa - pb)))
    return out


# ---------------------------------------------------------------- exporters

def cv_matrix(m: np.ndarray) -> np.ndarray:
    """2x3 matrix for cv2.warpAffine, whose integer coordinates are pixel centres."""
    half = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1.0]])
    return (np.linalg.inv(half) @ m @ half)[:2]


def ffmpeg_perspective(m: np.ndarray, size) -> str:
    """FFmpeg `perspective` filter that applies m to frames of `size` (same size out).

    sense=destination takes the output positions of the input's four corners, in
    the order top left, top right, bottom left, bottom right.
    """
    w, h = size
    # perspective works on pixel indices, like OpenCV, so use the centre-based matrix;
    # passing continuous corners would shift a scaled frame by half a pixel per unit of scale.
    index = np.vstack([cv_matrix(m), [0, 0, 1]])
    pts = apply(index, [(0, 0), (w, 0), (0, h), (w, h)])
    args = ":".join(f"x{i}={p[0]:.3f}:y{i}={p[1]:.3f}" for i, p in enumerate(pts))
    return f"perspective={args}:sense=destination:interpolation=cubic"


# ---------------------------------------------------------------- pixels

def _read_still(path: Path):
    cv2 = need_cv2()  # imdecode, because imread cannot open non-ASCII paths on Windows
    return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)


def read_frames(path, start: int = 0, count: int | None = None) -> list:
    """BGR frames from a video, a still image, or a folder of numbered stills."""
    cv2 = need_cv2()
    p = Path(path)
    if start < 0:
        raise MatchError("frame index must not be negative")
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.suffix.lower() in IMAGE_SUFFIXES)
        files = files[start: None if count is None else start + count]
        frames = [_read_still(f) for f in files]
    elif not p.is_file():
        raise MatchError(f"no such file: {p}")
    elif p.suffix.lower() in IMAGE_SUFFIXES:
        frames = [_read_still(p)]
    else:
        cap = cv2.VideoCapture(str(p))
        frames, index = [], 0
        while count is None or len(frames) < count:
            ok, frame = cap.read()  # decode in order: seeking is not frame accurate for all codecs
            if not ok:
                break
            if index >= start:
                frames.append(frame)
            index += 1
        cap.release()
    if not frames or any(f is None for f in frames):
        raise MatchError(f"no frames read from {p} at start={start}")
    return frames


def read_frame(path, index: int = 0):
    return read_frames(path, index, 1)[0]


def video_fps(path) -> float | None:
    cv2 = need_cv2()
    p = Path(path)
    if not p.is_file() or p.suffix.lower() not in VIDEO_SUFFIXES:
        return None
    cap = cv2.VideoCapture(str(p))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return float(fps) if fps and fps > 0 else None


def same_rate(path_a, path_b) -> None:
    """Refuse two videos of different frame rate: joined or compared frame by frame, B changes speed."""
    fa, fb = video_fps(path_a), video_fps(path_b)
    if fa and fb and abs(fa - fb) / fa > 0.0005:
        raise MatchError(f"shot A runs at {fa:.3f} fps and shot B at {fb:.3f}; conform B first, for example "
                         f"ffmpeg -i B -vf fps={fa:.6g} B_conformed.mp4, then count the in frame again")


def write_image(path, image) -> None:
    cv2 = need_cv2()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(p.suffix or ".png", image)
    if not ok:
        raise MatchError(f"could not encode {p}")
    p.write_bytes(buf.tobytes())


def warp(image, m: np.ndarray, size=None, border: int = 0):
    cv2 = need_cv2()
    h, w = image.shape[:2]
    return cv2.warpAffine(image, cv_matrix(m), size or (w, h), flags=cv2.INTER_CUBIC if image.ndim == 3 else cv2.INTER_NEAREST,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(border,) * 3)


# ---------------------------------------------------------------- subject

def subject_mask(image, box=None, mask_path=None, threshold: float = 14.0):
    """Binary mask (0/255) of the subject.

    Priority: an explicit mask file; a rough box refined with GrabCut; otherwise
    the pixels that differ from the border colour, which only works on plain
    backgrounds.
    """
    cv2 = need_cv2()
    h, w = image.shape[:2]
    if mask_path:
        m = read_frame(mask_path)
        if m.shape[:2] != (h, w):
            raise MatchError(f"mask {mask_path} is {m.shape[1]}x{m.shape[0]}, frame is {w}x{h}")
        out = np.where(cv2.cvtColor(m, cv2.COLOR_BGR2GRAY) > 127, 255, 0).astype(np.uint8)
    elif box:
        x, y, bw, bh = (int(round(v)) for v in _box(box))
        cv2.setRNGSeed(0)
        gc = np.zeros((h, w), np.uint8)
        bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
        cv2.grabCut(image, gc, (x, y, bw, bh), bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
        out = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    else:
        lab = cv2.cvtColor(image.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
        edge = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
        dist = np.linalg.norm(lab - np.median(edge, axis=0), axis=2)
        out = np.where(dist > threshold, 255, 0).astype(np.uint8)
        out = cv2.morphologyEx(out, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        out = cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(out)
    if n <= 1:
        raise MatchError("no subject found; pass --box-a/--box-b or a mask")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    out = np.where(labels == largest, 255, 0).astype(np.uint8)
    contours, _ = cv2.findContours(out, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(out, contours, -1, 255, -1)  # fill holes: match on the silhouette
    return out


def describe(mask) -> dict:
    """Position, size and axis of a mask, in continuous coordinates."""
    cv2 = need_cv2()
    mom = cv2.moments(mask, binaryImage=True)
    if mom["m00"] <= 0:
        raise MatchError("the subject mask is empty")
    cx, cy = mom["m10"] / mom["m00"] + 0.5, mom["m01"] / mom["m00"] + 0.5
    mu20, mu02, mu11 = (mom[k] / mom["m00"] for k in ("mu20", "mu02", "mu11"))
    common = math.sqrt(4 * mu11 ** 2 + (mu20 - mu02) ** 2)
    major, minor = (mu20 + mu02 + common) / 2, (mu20 + mu02 - common) / 2
    ys, xs = np.nonzero(mask)
    return {
        "centroid": [float(cx), float(cy)],
        "area": float(mom["m00"]),
        "box": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)],
        "axis_degrees": float(0.5 * math.degrees(math.atan2(2 * mu11, mu20 - mu02))),
        "elongation": float(math.sqrt(major / max(minor, 1e-9))),
    }


TRACK_WIDTH = 480


def track_masks(frames, box, at: int = 0) -> list:
    """Masks for consecutive frames from one rough box on frame `at` (GrabCut, box carried along).

    For busy backgrounds. Works at 480 px wide and scales the masks back up. Raises
    when the area jumps, which usually means the subject was lost.
    """
    cv2 = need_cv2()
    h, w = frames[0].shape[:2]
    k = min(1.0, TRACK_WIDTH / w)
    size = (round(w * k), round(h * k))
    small = [cv2.resize(f, size, interpolation=cv2.INTER_AREA) if k < 1 else f for f in frames]
    start = [v * k for v in _box(box)]
    found = [None] * len(frames)

    def grown(b, shift):
        mx, my = max(4.0, 0.15 * b[2]) + abs(shift[0]) / 2, max(4.0, 0.15 * b[3]) + abs(shift[1]) / 2
        x0, y0 = max(1.0, b[0] + shift[0] - mx), max(1.0, b[1] + shift[1] - my)
        x1, y1 = min(size[0] - 1.0, b[0] + b[2] + shift[0] + mx), min(size[1] - 1.0, b[1] + b[3] + shift[1] + my)
        if x1 - x0 < 4 or y1 - y0 < 4:
            raise MatchError("the tracked subject left the frame; narrow the range or supply masks")
        return [x0, y0, x1 - x0, y1 - y0]

    for order in (range(at, len(frames)), range(at, -1, -1)):
        last, shift = None, (0.0, 0.0)
        for i in order:
            if found[i] is None:
                found[i] = subject_mask(small[i], start if last is None else grown(last["box"], shift))
            info = describe(found[i])
            if last is not None:
                if not 0.6 < info["area"] / last["area"] < 1.67:
                    raise MatchError(f"subject lost while tracking (area jumped {info['area'] / last['area']:.2f}x, "
                                     f"{abs(i - at)} frames from the box); narrow the range or supply masks")
                shift = [info["centroid"][n] - last["centroid"][n] for n in (0, 1)]
            last = info
    if k < 1:
        found = [np.where(cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR) > 127, 255, 0).astype(np.uint8) for m in found]
    return found


def sequence_masks(frames, start: int, folder=None, box=None, at: int = 0) -> list:
    """Masks for frames[0], which is frame `start` of its shot: from a folder, a tracked box, or a plain background."""
    if folder:
        found = read_frames(folder, start, len(frames))
        if len(found) != len(frames) or found[0].shape != frames[0].shape:
            raise MatchError(f"{folder} must hold one mask per frame of the shot, numbered from frame 0, at the shot's size")
        return [np.where(f[:, :, 0] > 127, 255, 0).astype(np.uint8) for f in found]
    if box:
        return track_masks(frames, box, at)
    out = []
    for i, frame in enumerate(frames):
        try:
            out.append(subject_mask(frame))
        except MatchError as exc:
            raise MatchError(f"frame {start + i}: {exc}") from None
    return out


# ---------------------------------------------------------------- small parsing

def parse_numbers(text: str, count: int, what: str) -> list:
    try:
        values = [float(v) for v in text.replace("x", ",").split(",")]
    except ValueError:
        values = []
    if len(values) != count:
        raise MatchError(f"{what} needs {count} comma-separated numbers, got {text!r}")
    return values


def load_json(path) -> dict:
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise MatchError(f"no such file: {p}") from None
    except json.JSONDecodeError as exc:
        raise MatchError(f"{p} is not valid JSON: {exc}") from None


def load_matrix(path) -> np.ndarray:
    data = load_json(path)
    m = np.asarray(data.get("matrix", []), float)
    if m.shape != (3, 3):
        raise MatchError(f"{path} has no 3x3 'matrix' (write it with align.py --out)")
    return m


def emit(data: dict, out=None) -> None:
    text = json.dumps(data, indent=2)
    if out:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8")
    print(text)
