import cv2
import numpy as np
import pytest

from app.evidence import measure, quality, segment
from app.evidence.compare import compare
from app.evidence.marker import detect


def levels(img):
    q, _ = quality.assess(img)
    return q["grade"], {c["name"]: c["level"] for c in q["checks"]}


def test_good_photo_is_grade_a(shoot):
    grade, checks = levels(shoot().image)
    assert grade == "A" and set(checks.values()) == {"pass"}


@pytest.mark.parametrize(
    "fault,check",
    [
        ({"blur_mm": 0.45}, "focus"),
        ({"gain": 6.0}, "exposure"),
        ({"gain": 0.06}, "exposure"),
        ({"tilt": (42, 0)}, "angle"),
        ({"marker_curl": 40}, "angle"),
    ],
)
def test_each_fault_fails_its_own_check(shoot, fault, check):
    grade, checks = levels(shoot(**fault).image)
    assert grade == "C" and checks[check] == "fail"


def test_no_marker_is_grade_c():
    q, m = quality.assess(np.full((400, 400, 3), 128, np.uint8))
    assert q["grade"] == "C" and m is None and q["marker"] is None


@pytest.mark.parametrize("tone", ["light", "medium", "tan", "dark", "deep"])
def test_skin_tone_does_not_change_the_grade(shoot, tone):
    q, _ = quality.assess(shoot(tone=tone).image)
    assert q["grade"] == "A"
    assert next(c for c in q["checks"] if c["name"] == "exposure")["value"] == pytest.approx(236, abs=6)


@pytest.mark.parametrize("cm2", [2.0, 8.0, 20.0])
@pytest.mark.parametrize("tilt", [(0, 0), (15, -8)])
def test_area_within_five_percent(shoot, cm2, tilt):
    s = shoot(cm2, tilt=tilt)
    m = detect(s.image)
    assert measure.area_cm2(s.wound_px, m.corners, s.image.shape) == pytest.approx(cm2, rel=0.05)


def test_scale_method_ignores_tilt_and_is_worse(shoot):
    s = shoot(8.0, tilt=(28, 0))
    m = detect(s.image)
    err = {k: abs(measure.area_cm2(s.wound_px, m.corners, s.image.shape, k) - 8) for k in ("scale", "pose")}
    assert err["pose"] < err["scale"]


@pytest.mark.parametrize(
    "poly,msg",
    [
        ([[0, 0], [100, 100], [100, 0], [0, 100]], "crosses itself"),
        ([[0, 0], [1, 0], [1, 1]], "too small"),
        ([[0, 0], [900, 0], [0, 900]], "outside"),
        ([[0, 0], [1, 1]], "3 to 400"),
    ],
)
def test_bad_boundaries_are_rejected(poly, msg):
    with pytest.raises(ValueError, match=msg):
        measure.validate(poly, (300, 300))


def test_unknown_method_is_an_error(shoot):
    with pytest.raises(ValueError, match="unknown"):
        measure.to_mm(np.zeros((3, 2)), np.array([[0, 0], [9, 0], [9, 9], [0, 9]]), (100, 100), "magic")


def test_comparability(shoot):
    base = quality.assess(shoot().image)[0]
    assert compare(base, quality.assess(shoot(seed=5).image)[0])["label"] == "comparable"
    assert compare(base, quality.assess(shoot(tilt=(24, 0)).image)[0])["label"] == "caution"
    far = compare(base, quality.assess(shoot(distance_mm=360).image)[0])
    assert far["label"] == "not_comparable" and "distances" in " ".join(r["text"] for r in far["reasons"])
    assert compare(base, {"grade": "C", "marker": None, "checks": []})["label"] == "not_comparable"


def test_flip_round_trip():
    x = np.random.default_rng(0).random((3, 8, 8)).astype(np.float32)
    back = segment.unflip(segment.flips(x)[:, 0])
    assert np.allclose(back, back[0])
    assert segment.agreement(back, 0.5) == 1.0


@pytest.mark.skipif(not segment.available(), reason="boundary model not exported yet")
def test_model_finds_the_phantom_wound(shoot):
    s = shoot(14.0)
    m = detect(s.image)
    out = segment.suggest(s.image, m.corners)
    a, b = np.zeros(s.image.shape[:2], np.uint8), np.zeros(s.image.shape[:2], np.uint8)
    cv2.fillPoly(a, [np.round(out["polygon"]).astype(np.int32)], 1)
    cv2.fillPoly(b, [np.round(s.wound_px).astype(np.int32)], 1)
    assert 2 * (a & b).sum() / (a.sum() + b.sum()) > 0.6
