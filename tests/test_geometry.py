import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import matchlib as ml  # noqa: E402


def test_umeyama_paper_example():
    # Section III of Umeyama (1991): the case where a naive SVD fit returns a reflection.
    m = ml.umeyama([(0, 0), (1, 0), (0, 2)], [(0, 0), (-1, 0), (0, 2)])
    assert np.allclose(m[:2, :2] / ml.decompose(m)["scale"], [[0.832, 0.555], [-0.555, 0.832]], atol=1e-3)
    assert np.allclose(m[:2, 2], [-0.800, 0.400], atol=1e-3)
    assert ml.decompose(m)["scale"] == pytest.approx(0.721, abs=1e-3)
    assert np.mean(ml.residuals(m, [(0, 0), (1, 0), (0, 2)], [(0, 0), (-1, 0), (0, 2)]) ** 2) == pytest.approx(0.533, abs=1e-3)


@pytest.mark.parametrize("seed", range(8))
def test_recovers_random_similarity(seed):
    rng = np.random.default_rng(seed)
    truth = ml.similarity(rng.uniform(0.3, 3), rng.uniform(-179, 179), *rng.uniform(-500, 500, 2))
    pts = rng.uniform(0, 1000, (6, 2))
    assert np.allclose(ml.umeyama(pts, ml.apply(truth, pts)), truth, atol=1e-8)


def test_least_squares_beats_perturbations():
    rng = np.random.default_rng(1)
    pts = rng.uniform(0, 500, (9, 2))
    dst = ml.apply(ml.similarity(1.3, 20, 40, -30), pts) + rng.normal(0, 4, pts.shape)
    m = ml.umeyama(pts, dst)
    best = (ml.residuals(m, pts, dst) ** 2).sum()
    d = ml.decompose(m)
    for ds, da, dx in ((0.01, 0, 0), (0, 0.5, 0), (0, 0, 1.0), (-0.01, -0.5, -1.0)):
        other = ml.similarity(d["scale"] + ds, d["degrees"] + da, d["tx"] + dx, d["ty"])
        assert (ml.residuals(other, pts, dst) ** 2).sum() >= best


def test_no_rotation_and_weights():
    pts = np.array([(0, 0), (10, 0), (0, 10), (50, 50)], float)
    dst = pts * 2 + (5, 7)
    dst[3] += (80, -60)  # a bad landmark, weighted out
    m = ml.umeyama(pts, dst, rotation=False, weights=[1, 1, 1, 0])
    assert ml.decompose(m) == pytest.approx({"scale": 2, "degrees": 0, "tx": 5, "ty": 7}, abs=1e-9)


@pytest.mark.parametrize("bad", [([(1, 1)], [(2, 2)]), ([(1, 1), (1, 1)], [(0, 0), (3, 3)]), ([(0, 0), (1, 0)], [(0, 0)])])
def test_umeyama_rejects_degenerate(bad):
    with pytest.raises(ml.MatchError):
        ml.umeyama(*bad)


def test_boxes_match_centre_and_dimension():
    m = ml.from_boxes((100, 100, 50, 80), (400, 200, 90, 160), "height")
    assert np.allclose(ml.apply(m, (125, 140)), (445, 280))
    assert ml.decompose(m)["scale"] == pytest.approx(2.0)
    assert ml.decompose(ml.from_boxes((0, 0, 50, 80), (0, 0, 90, 160), "width"))["scale"] == pytest.approx(1.8)
    assert ml.aspect_mismatch((0, 0, 50, 80), (0, 0, 90, 160)) == pytest.approx((50 / 80) / (90 / 160))


def test_positive_angle_is_clockwise_on_screen():
    x, y = ml.apply(ml.similarity(1, 90), (1, 0))[0]
    assert (x, y) == pytest.approx((0, 1))  # right turns to down


def test_cover_zoom_known_values():
    size = (1920, 1080)
    centre = (960, 540)
    assert ml.cover_zoom(np.eye(3), size, size, centre) == 1.0
    half = ml.anchored(0.5, 0, centre, centre)
    assert ml.cover_zoom(half, size, size, centre) == pytest.approx(2.0)
    turned = ml.anchored(1.0, 10, centre, centre)
    r = math.radians(10)
    assert ml.cover_zoom(turned, size, size, centre) == pytest.approx(math.cos(r) + 1920 / 1080 * math.sin(r))
    k = ml.cover_zoom(turned, size, size, centre)
    assert ml.cover_zoom(ml.zoom_about(k, centre) @ turned, size, size, centre) == 1.0
    assert math.isinf(ml.cover_zoom(ml.similarity(1, 0, 3000, 0), size, size, centre))


@pytest.mark.parametrize("share", [0.0, 0.3, 0.5, 1.0])
def test_split_brings_both_subjects_together(share):
    m = ml.anchored(1.6, 14, (500, 300), (900, 560))
    ma, mb = ml.split_transform(m, (500, 300), share)
    assert np.allclose(ma @ m, mb, atol=1e-9)  # A's correction after the match equals B's
    assert ml.decompose(mb)["scale"] == pytest.approx(1.6 ** (1 - share))


def test_settle_endpoints_and_even_zoom():
    m = ml.anchored(2.0, 10, (100, 100), (300, 200))
    ramp = ml.settle(m, (100, 100), 8, "linear")
    assert len(ramp) == 9
    assert np.allclose(ramp[0], m) and np.allclose(ramp[-1], np.eye(3))
    ratios = [ml.decompose(ramp[i])["scale"] / ml.decompose(ramp[i + 1])["scale"] for i in range(8)]
    assert np.allclose(ratios, 2 ** (1 / 8))


def test_cv_matrix_keeps_continuous_geometry():
    m = ml.similarity(2.0, 0, -300, -160)
    index = np.vstack([ml.cv_matrix(m), [0, 0, 1]])
    pixel = np.array([400.0, 200.0])  # pixel index; its centre is at +0.5
    assert np.allclose(ml.apply(index, pixel)[0] + 0.5, ml.apply(m, pixel + 0.5)[0])


@pytest.mark.parametrize("target", [(300, 500), (700, 560), (960, 540)])
def test_settle_between_covering_framings_never_exposes_an_edge(target):
    size = (1920, 1080)
    m = ml.anchored(1.5, 0, (600, 500), target)
    m[0, 2], m[1, 2] = np.clip(m[0, 2], -960, 0), np.clip(m[1, 2], -540, 0)
    anchor = (600, 500)
    for step in ml.settle(m, anchor, 14):
        assert ml.cover_zoom(step, size, size, ml.apply(step, anchor)[0]) < 1.0005


@pytest.mark.parametrize("scale", [1.0, 1.00001, 0.7])
def test_settle_handles_pure_shift_and_shrink(scale):
    m = ml.anchored(scale, 0, (100, 100), (140, 90))
    ramp = ml.settle(m, (100, 100), 10, "linear")
    assert np.allclose(ramp[0], m) and np.allclose(ramp[-1], np.eye(3))
    xs = [ml.apply(r, (100, 100))[0][0] for r in ramp]
    assert all(a > b for a, b in zip(xs, xs[1:]))
