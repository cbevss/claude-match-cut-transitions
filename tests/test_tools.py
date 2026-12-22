import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import matchlib as ml  # noqa: E402

cv2 = pytest.importorskip("cv2")

import find_cut  # noqa: E402
import make_test_shots as shots  # noqa: E402
import motion  # noqa: E402
import onion  # noqa: E402
import plan_sheet  # noqa: E402
import score  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
CLI = ("align", "score", "motion", "find_cut", "onion", "render_cut", "plan_sheet", "make_test_shots")


def cli(name, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / f"{name}.py"), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    out = tmp_path_factory.mktemp("shots")
    truth = shots.build(out, frames=30, video=False)
    return out, truth


@pytest.mark.parametrize("name", CLI)
def test_help(name):
    done = cli(name, "--help")
    assert done.returncode == 0 and "usage" in done.stdout


def test_user_errors_exit_2_without_traceback():
    done = cli("align", "--box-a", "1,2,3", "--box-b", "1,2,3,4")
    assert done.returncode == 2 and "error:" in done.stderr and "Traceback" not in done.stderr


def test_align_cli_recovers_truth(media, tmp_path):
    out, truth = media
    result = tmp_path / "align.json"
    assert cli("align", "--size", "640,360", "--points", out / "dial_points.json", "--out", result).returncode == 0
    data = json.loads(result.read_text())
    assert data["scale"] == pytest.approx(truth["dial"]["scale_b_to_a"])
    assert data["degrees"] == pytest.approx(truth["dial"]["degrees_b_to_a"])
    assert data["residual_px"]["max"] < 1e-6


def test_robust_fit_drops_bad_point(media, tmp_path):
    truth = ml.similarity(1.5, 8, 10, 20)
    b = np.random.default_rng(2).uniform(0, 600, (12, 2))
    a = ml.apply(truth, b)
    a[4] += (120, -90)
    points = tmp_path / "p.json"
    points.write_text(json.dumps({"a": a.tolist(), "b": b.tolist()}))
    data = json.loads(cli("align", "--points", points, "--robust").stdout)
    assert data["inliers"].count(False) == 1 and data["inliers"][4] is False
    assert data["scale"] == pytest.approx(1.5, abs=1e-6)


def test_mask_measures_known_circle(media):
    out, truth = media
    info = ml.describe(ml.subject_mask(ml.read_frame(out / "dial_a.png")))
    cx, cy, r = (*shots.DIAL["a"]["centre"], shots.DIAL["a"]["radius"])
    assert info["centroid"] == pytest.approx([cx, cy], abs=1.0)
    assert info["area"] == pytest.approx(np.pi * r * r, rel=0.02)


def test_axis_of_rotated_bar():
    mask = np.zeros((200, 200), np.uint8)
    box = cv2.boxPoints(((100, 100), (120, 20), 30))  # 30 degrees clockwise on screen
    cv2.fillConvexPoly(mask, box.astype(np.int32), 255)
    info = ml.describe(mask)
    assert info["axis_degrees"] == pytest.approx(30, abs=1.5)
    assert info["elongation"] > 4


def test_identical_frames_score_one(media):
    out, _ = media
    img = ml.read_frame(out / "dial_a.png")
    mask = ml.subject_mask(img)
    assert score.compare(img, mask, img, mask)["total"] == pytest.approx(1.0, abs=1e-3)


def test_alignment_raises_score(media, tmp_path):
    out, _ = media
    result = tmp_path / "align.json"
    cli("align", "--size", "640,360", "--points", out / "dial_points.json", "--out", result)
    args = ("--a", out / "dial_a.png", "--b", out / "dial_b.png")
    before = json.loads(cli("score", *args).stdout)
    after = json.loads(cli("score", *args, "--matrix", result).stdout)
    assert before["scores"]["position"] == 0 and after["scores"]["position"] > 0.97
    assert after["measured"]["overlap_iou"] > 0.98
    assert cli("score", *args, "--min-total", "0.9").returncode == 1


def test_grabcut_from_box(media):
    out, _ = media
    img = ml.read_frame(out / "dial_a.png")
    mask = ml.subject_mask(img, box=(170, 50, 260, 260))
    assert ml.describe(mask)["centroid"] == pytest.approx([300, 180], abs=2.0)


def _textured(frame_count, velocity, spin, grow):
    rng = np.random.default_rng(3)
    noise = cv2.GaussianBlur((rng.random((360, 640)) * 255).astype(np.uint8), (0, 0), 3)
    tex = cv2.cvtColor(cv2.normalize(noise, None, 0, 255, cv2.NORM_MINMAX), cv2.COLOR_GRAY2BGR)
    frames = []
    for i in range(frame_count):
        centre = (250 + velocity[0] * i, 180 + velocity[1] * i)
        m = ml.anchored(grow ** i, spin * i, (320, 180), centre)
        moved = ml.warp(tex, m, (640, 360))
        mask = np.zeros((360, 640), np.uint8)
        cv2.circle(mask, (round(centre[0]), round(centre[1])), round(80 * grow ** i), 255, -1)
        frames.append(np.where(mask[..., None] > 0, moved, np.uint8(20)))
    return frames


def test_flow_measures_travel_and_growth():
    got = motion.shot_motion(_textured(5, (6, -4), 0, 1.015), 24)
    assert got["travel"] == pytest.approx([6 * 24 / 640, -4 * 24 / 640], abs=0.01)
    assert got["expansion"] == pytest.approx(0.015 * 24, rel=0.15)


def test_flow_measures_spin_direction():
    got = motion.shot_motion(_textured(5, (0, 0), 3, 1.0), 24)
    assert 0.75 * 72 < got["spin"] < 1.1 * 72  # reads low; positive is clockwise


def test_continuity_verdicts():
    base = {"travel": [0.2, 0.0], "spin": 0.0, "expansion": 0.0, "camera": [0, 0], "pairs": 3}
    assert motion.continuity(base, dict(base))["pass"]
    reverse = motion.continuity(base, dict(base, travel=[-0.2, 0.0]))
    assert not reverse["pass"] and reverse["direction_difference_degrees"] == 180
    assert motion.continuity(base, dict(base, travel=[0.0, 0.2]), ml.similarity(1, -90))["pass"]
    assert not motion.continuity(base, dict(base, travel=[0.4, 0.0]))["pass"]
    assert motion.continuity(base, dict(base, travel=[0.4, 0.0]), ml.similarity(0.5))["pass"]
    assert not motion.continuity(base, dict(base, travel=[0.0, 0.0]))["pass"]


def test_find_cut_picks_the_continuing_frame():
    # A moves right 5 px a frame and stops accelerating; B is the same path, offset by three frames.
    def disc(x):
        img = np.zeros((180, 320, 3), np.uint8)
        cv2.circle(img, (int(x * 16), 90 * 16), 30 * 16, (200, 200, 200), -1, cv2.LINE_AA, 4)
        return img
    a = [disc(60 + 5 * i) for i in range(20)]
    b = [disc(60 + 5 * (i + 8)) for i in range(20)]
    ta = find_cut.track(a, [ml.subject_mask(f) for f in a])
    tb = find_cut.track(b, [ml.subject_mask(f) for f in b])
    _, ranked = find_cut.search(ta, tb, (320, 180), list(range(10, 15)), list(range(1, 12)), mode="none")
    _, out_frame, in_frame, _ = ranked[0]
    assert (in_frame + 8) == out_frame + 1  # B's frame is one step further along the path
    _, ranked = find_cut.search(ta, tb, (320, 180), [12], list(range(1, 12)), mode="none", advance=-2)
    assert ranked[0][2] + 8 == 12 - 2  # negative advance repeats action


def test_onion_difference_of_identical_is_black(media):
    out, _ = media
    img = ml.read_frame(out / "dial_a.png")
    assert onion.overlay(img, img, "difference").max() == 0
    assert onion.sheet(img, img, np.eye(3)).shape[1] == 960


def test_plan_template_validates_against_schema_and_checker():
    plan = json.loads((ROOT / "templates" / "match-pair-plan.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "templates" / "match-plan.schema.json").read_text(encoding="utf-8"))
    assert set(schema["required"]) <= set(plan)
    pair_schema = schema["$defs"]["pair"]
    for pair in plan["pairs"]:
        assert set(pair_schema["required"]) <= set(pair) <= set(pair_schema["properties"])
        assert pair["type"] in pair_schema["properties"]["type"]["enum"]
    errors, warnings, rows = plan_sheet.check(plan)
    assert not errors and not warnings and len(rows) == 3


def test_camera_distance_pinhole():
    # 1.8 m person filling 90 % of a 24 mm tall gate on a 50 mm lens
    assert plan_sheet.camera_distance(50, 1.8, 0.9, 24) == pytest.approx(4.1667, abs=1e-3)


def test_plan_checker_catches_faults():
    plan = json.loads((ROOT / "templates" / "match-pair-plan.json").read_text(encoding="utf-8"))
    plan["pairs"][1]["b"]["direction"] = "up"
    plan["pairs"][0]["b"]["frame"]["height"] = 0.3
    del plan["pairs"][2]["fallback"]
    errors, warnings, _ = plan_sheet.check(plan)
    assert any("fallback" in e for e in errors)
    assert any("enlarged" in w for w in warnings) and any("one direction" in w for w in warnings)


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not on PATH")
def test_ffmpeg_perspective_matches_opencv(tmp_path):
    img = np.zeros((360, 640, 3), np.uint8)
    cv2.circle(img, (400, 200), 30, (255, 255, 255), -1, cv2.LINE_AA)
    ml.write_image(tmp_path / "dot.png", img)
    for m in (ml.similarity(2.0, 0, -300, -160), ml.similarity(1.4, 14, -164, -232)):
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", str(tmp_path / "dot.png"), "-vf",
                        "format=gbrp," + ml.ffmpeg_perspective(m, (640, 360)), "-pix_fmt", "bgr24",
                        str(tmp_path / "out.png")], check=True)
        got = ml.read_frame(tmp_path / "out.png")[:, :, 0].astype(float)
        ref = ml.warp(img, m)[:, :, 0].astype(float)
        ys, xs = np.mgrid[0:360, 0:640]
        centre = lambda g: np.array([(g * xs).sum(), (g * ys).sum()]) / g.sum()  # noqa: E731
        assert np.linalg.norm(centre(got) - centre(ref)) < 0.1


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not on PATH")
def test_render_cut_end_to_end(tmp_path):
    shots.build(tmp_path, frames=30, video=True, ffmpeg=FFMPEG)
    cut = tmp_path / "cut.json"
    ball, lantern = tmp_path / "ball.mp4", tmp_path / "lantern.mp4"
    done = cli("find_cut", "--a", ball, "--b", lantern, "--out-range", "6,24", "--in-range", "1,20", "--out", cut)
    assert done.returncode == 0, done.stderr
    best = json.loads(cut.read_text())["best"][0]
    frames = ("--out-frame", best["out_frame"], "--in-frame", best["in_frame"])
    checked = cli("motion", "--a", ball, "--b", lantern, *frames, "--matrix", cut)
    assert checked.returncode == 0, checked.stdout
    rendered = cli("render_cut", "--a", ball, "--b", lantern, *frames, "--matrix", cut, "--out", tmp_path / "cut.mp4")
    assert rendered.returncode == 0, rendered.stderr
    expected = best["out_frame"] + 1 + 30 - best["in_frame"]
    assert len(ml.read_frames(tmp_path / "cut.mp4")) == expected
    command = cli("render_cut", "--a", ball, "--b", lantern, *frames, "--matrix", cut, "--print-command",
                  "--out", tmp_path / "plain.mp4").stdout
    assert f"trim=end_frame={best['out_frame'] + 1}" in command
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", str(ball), "-i", str(lantern), "-filter_complex",
                    command.split("-filter_complex ")[1].split("'")[1], "-map", "[v]", str(tmp_path / "plain.mp4")],
                   check=True)
    assert len(ml.read_frames(tmp_path / "plain.mp4")) == expected


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not on PATH")
def test_render_refuses_exposed_edges(tmp_path):
    shots.build(tmp_path, frames=8, video=True, ffmpeg=FFMPEG)
    matrix = tmp_path / "m.json"
    matrix.write_text(json.dumps({"matrix": ml.similarity(1, 0, 40, 0).tolist()}))
    done = cli("render_cut", "--a", tmp_path / "ball.mp4", "--b", tmp_path / "lantern.mp4", "--out-frame", 4,
               "--matrix", matrix, "--out", tmp_path / "x.mp4")
    assert done.returncode == 2 and "edge" in done.stderr


def _busy(count, step, drift=0.4):
    """A textured, noisy background with a coloured disc moving over it."""
    rng = np.random.default_rng(5)
    noise = cv2.GaussianBlur((rng.random((400, 700)) * 255).astype(np.uint8), (0, 0), 5)
    noise = cv2.normalize(noise, None, 30, 150, cv2.NORM_MINMAX)
    frames = []
    for i in range(count):
        shift = round(drift * i)
        frame = np.dstack([noise[20:380, 20 + shift:660 + shift]] * 3).astype(np.float32) * (1.0, 0.8, 0.6)
        disc = np.zeros((360, 640), np.uint8)
        cv2.circle(disc, (200 + step * i, 180), 40, 255, -1, cv2.LINE_AA)
        a = disc[..., None] / 255.0
        frame = frame * (1 - a) + np.array((40.0, 70.0, 220.0)) * a + rng.normal(0, 3, (360, 640, 1))
        frames.append(frame.clip(0, 255).astype(np.uint8))
    return frames


@pytest.mark.parametrize("at,box_x", [(0, 150), (5, 200)])
def test_box_tracking_on_busy_background(at, box_x):
    frames = _busy(6, 10)
    masks = ml.track_masks(frames, (box_x, 130, 105, 100), at)
    for i, mask in enumerate(masks):
        assert ml.describe(mask)["centroid"] == pytest.approx([200.5 + 10 * i, 180.5], abs=2.0)
    got = motion.shot_motion(frames, 24, masks)
    assert got["travel_from"] == "outline"
    assert got["travel"] == pytest.approx([10 * 24 / 640, 0], abs=0.02)


def test_pan_is_measured_and_reversal_fails():
    rng = np.random.default_rng(0)
    noise = cv2.GaussianBlur((rng.random((360, 800)) * 255).astype(np.uint8), (0, 0), 4)
    wide = cv2.cvtColor(cv2.normalize(noise, None, 0, 255, cv2.NORM_MINMAX), cv2.COLOR_GRAY2BGR)
    pan = [wide[:, 8 * i:640 + 8 * i].copy() for i in range(5)]
    right, left = motion.shot_motion(pan, 24), motion.shot_motion(pan[::-1], 24)
    assert right["travel"][0] == pytest.approx(-8 * 24 / 640, abs=0.02)
    result = motion.continuity(right, left)
    assert not result["pass"] and any("camera" in f for f in result["failures"])


def test_find_cut_file_tells_score_how_far_the_subject_travels(media, tmp_path):
    out, _ = media
    cut = tmp_path / "cut.json"
    done = cli("find_cut", "--a", out / "ball", "--b", out / "lantern", "--out-range", "6,14", "--in-range", "4,14", "--out", cut)
    assert done.returncode == 0, done.stderr
    data = json.loads(cut.read_text())
    args = ("--a", out / "ball", "--b", out / "lantern", "--frame-a", data["out_frame"], "--frame-b", data["in_frame"], "--matrix", cut)
    allowed = json.loads(cli("score", *args).stdout)["scores"]["position"]
    held = json.loads(cli("score", *args, "--expect", "0,0").stdout)["scores"]["position"]
    assert allowed > 0.98 > held


def test_find_cut_range_checks(media):
    out, _ = media
    done = cli("find_cut", "--a", out / "ball", "--b", out / "lantern", "--out-range", "6,40")
    assert done.returncode == 2 and "outside the shot" in done.stderr


def test_non_ascii_path(tmp_path):
    target = tmp_path / "caf\u00e9" / "x.png"
    ml.write_image(target, np.full((8, 8, 3), 90, np.uint8))
    assert ml.read_frame(target).shape == (8, 8, 3)


@pytest.mark.parametrize("change", [
    lambda p: p["delivery"].update(width="1920"), lambda p: p["pairs"].append(3),
    lambda p: p["pairs"][0]["a"].update(frame=3), lambda p: p["pairs"][0]["a"].update(camera="50 mm"),
    lambda p: p["pairs"][2]["b"].update(oversample=0)])
def test_plan_checker_reports_wrong_types(change):
    plan = json.loads((ROOT / "templates" / "match-pair-plan.json").read_text(encoding="utf-8"))
    change(plan)
    assert plan_sheet.check(plan)[0]


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not on PATH")
def test_render_split_and_rate_refusal(tmp_path):
    shots.build(tmp_path, frames=12, video=True, ffmpeg=FFMPEG)
    matrix = tmp_path / "m.json"
    # shot B framed tighter than A: B alone would have to shrink and show its edges
    matrix.write_text(json.dumps({"matrix": ml.anchored(0.8, 0, (320, 180), (310, 175)).tolist(), "anchor_b": [320, 180]}))
    args = ("--a", tmp_path / "ball.mp4", "--b", tmp_path / "lantern.mp4", "--out-frame", 9, "--in-frame", 1,
            "--matrix", matrix, "--out", tmp_path / "x.mp4")
    assert cli("render_cut", *args).returncode == 2
    done = cli("render_cut", *args, "--split", 1, "--lead-in", 6)
    assert done.returncode == 0, done.stderr
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", str(tmp_path / "lantern.mp4"), "-vf", "fps=30",
                    str(tmp_path / "l30.mp4")], check=True)
    for tool, extra in (("render_cut", ("--out-frame", 9, "--matrix", matrix, "--out", tmp_path / "y.mp4")), ("find_cut", ())):
        refused = cli(tool, "--a", tmp_path / "ball.mp4", "--b", tmp_path / "l30.mp4", *extra)
        assert refused.returncode == 2 and "conform" in refused.stderr
