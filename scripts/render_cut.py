#!/usr/bin/env python3
"""Render the aligned cut: shot A up to the out frame, then shot B from the in frame.

Shot B is transformed with the alignment matrix, optionally easing back to its
own framing (--settle). --split moves part of the correction onto shot A, eased in
over its last frames (--lead-in). Picture only; lay audio in the edit. --print-command
prints a pure FFmpeg equivalent for a constant transform.
"""
from __future__ import annotations

import argparse
import math
import os
import shlex
import shutil
import subprocess

import numpy as np

import matchlib as ml


def find_ffmpeg(explicit=None) -> str:
    exe = explicit or os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        raise ml.MatchError("ffmpeg not found: put it on PATH, set FFMPEG, or pass --ffmpeg")
    return exe


def transforms(matrix, anchor_b, count: int, settle: int, ease: str) -> list:
    if not settle:
        return [matrix] * count
    ramp = ml.settle(matrix, anchor_b, settle, ease)
    return [ramp[min(i, settle)] for i in range(count)]


def plan(frames_b: int, matrix, anchor_b, size, size_b, settle: int, ease: str):
    """Matrices per incoming frame and the frames on which shot B leaves an edge visible."""
    mats = transforms(matrix, anchor_b, frames_b, settle, ease)
    exposed = []
    for i, m in enumerate(mats):
        need = ml.cover_zoom(m, size_b, size, ml.apply(m, anchor_b)[0])
        if need > 1.0005:
            exposed.append((i, None if math.isinf(need) else round(need, 3)))
    return mats, exposed


def lead_in(ma, anchor_a, count: int, frames: int) -> list:
    """Matrices for shot A: untouched, then easing so that its last frame is exactly ma."""
    if frames < 1 or frames >= count:
        raise ml.MatchError("--lead-in must be at least 1 and shorter than the part of shot A that is shown")
    ramp = ml.settle(ma, anchor_a, frames)[::-1]
    return [np.eye(3)] * (count - frames - 1) + ramp


def encode(frames, path, fps: float, ffmpeg: str, crf: int = 18) -> None:
    h, w = frames[0].shape[:2]
    if w % 2 or h % 2:
        raise ml.MatchError("H.264 4:2:0 needs even width and height")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-vf",
           "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-crf", str(crf), str(path)]
    done = subprocess.run(cmd, input=b"".join(np.ascontiguousarray(f).tobytes() for f in frames), capture_output=True)
    if done.returncode:
        raise ml.MatchError("ffmpeg failed: " + done.stderr.decode("utf-8", "replace").strip())


def ffmpeg_command(a, b, out_frame: int, in_frame: int, matrix, size, out) -> list:
    graph = (f"[0:v]trim=end_frame={out_frame + 1},setpts=PTS-STARTPTS[a];"
             f"[1:v]trim=start_frame={in_frame},setpts=PTS-STARTPTS,{ml.ffmpeg_perspective(matrix, size)}[b];"
             "[a][b]concat=n=2:v=1:a=0[v]")
    return ["ffmpeg", "-i", str(a), "-i", str(b), "-filter_complex", graph, "-map", "[v]",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(out)]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--out-frame", type=int, required=True, help="last frame of A shown (0-based)")
    p.add_argument("--in-frame", type=int, default=0, help="first frame of B shown (0-based)")
    p.add_argument("--matrix", required=True, help="align.py or find_cut.py JSON")
    p.add_argument("--settle", type=int, default=0, help="frames over which B eases back to its own framing")
    p.add_argument("--ease", choices=tuple(ml.EASES), default="in-out-sine")
    p.add_argument("--split", type=float, default=0.0,
                   help="share of the correction given to shot A, 0 to 1; 1 pushes A into the match and leaves B alone")
    p.add_argument("--lead-in", type=int, default=12, help="frames over which A eases into its share (default 12)")
    p.add_argument("--anchor", help="subject position x,y in shot B (default: from the matrix file or frame centre)")
    p.add_argument("--fps", type=float, help="default: shot A's rate; giving it joins the shots frame for frame even if their rates differ")
    p.add_argument("--allow-edges", action="store_true", help="render even if black edges show")
    p.add_argument("--ffmpeg", help="path to ffmpeg")
    p.add_argument("--print-command", action="store_true", help="print the FFmpeg command and do not render")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    data = ml.load_json(args.matrix)
    matrix = ml.load_matrix(args.matrix)
    if not args.fps:
        ml.same_rate(args.a, args.b)
    if args.print_command:
        if args.settle or args.split:
            raise ml.MatchError("a settle or lead-in move is per-frame; render it with this script")
        size = data.get("size") or [ml.read_frame(args.a).shape[1], ml.read_frame(args.a).shape[0]]
        print(shlex.join(ffmpeg_command(args.a, args.b, args.out_frame, args.in_frame, matrix, size, args.out)))
        return 0
    fa = ml.read_frames(args.a, 0, args.out_frame + 1)
    if len(fa) != args.out_frame + 1:
        raise ml.MatchError("--out-frame is past the end of shot A")
    fb = ml.read_frames(args.b, args.in_frame)
    size = (fa[0].shape[1], fa[0].shape[0])
    size_b = (fb[0].shape[1], fb[0].shape[0])
    anchor = ml.parse_numbers(args.anchor, 2, "--anchor") if args.anchor else data.get("anchor_b")
    if anchor is None:
        anchor = [size_b[0] / 2, size_b[1] / 2]
    if args.split:
        ma, mb = ml.split_transform(matrix, anchor, args.split)
        pivot = ml.apply(matrix, anchor)[0]
        mats_a = lead_in(ma, pivot, len(fa), args.lead_in)
        bad = [i for i, m in enumerate(mats_a) if ml.cover_zoom(m, size, size, ml.apply(m, pivot)[0]) > 1.0005]
        if bad and not args.allow_edges:
            raise ml.MatchError(f"shot A exposes an edge from frame {bad[0]}: its share shrinks or shifts it past its own "
                                "borders. Splitting works here when shot B is the larger one; otherwise lower --split")
        fa = [f if m is mats_a[0] else ml.warp(f, m, size) for f, m in zip(fa, mats_a)]
        matrix = mb
    mats, exposed = plan(len(fb), matrix, anchor, size, size_b, args.settle, args.ease)
    if exposed and not args.allow_edges:
        raise ml.MatchError(f"shot B exposes an edge on {len(exposed)} frame(s), first {exposed[0]} "
                            "(frame after cut, extra zoom needed); use align.py --cover, --split if shot B is the larger one, "
                            "or --allow-edges")
    fps = args.fps or ml.video_fps(args.a)
    if not fps:
        raise ml.MatchError("frame rate unknown: pass --fps")
    frames = fa + [ml.warp(f, m, size) for f, m in zip(fb, mats)]
    encode(frames, args.out, fps, find_ffmpeg(args.ffmpeg))
    ml.emit({"out": str(args.out), "frames": len(frames), "fps": fps, "cut_at_frame": len(fa),
             "exposed_edge_frames": len(exposed)})
    return 0


if __name__ == "__main__":
    ml.run_cli(main)
