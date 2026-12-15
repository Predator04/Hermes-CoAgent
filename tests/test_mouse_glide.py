"""Tests for the /mouse/glide easing + interpolation helpers.

Exercises the PURE math functions (no real mouse, no Flask app) so this runs
on Linux/CI without a desktop session or Win32 user32.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from routes_mouse import _ease, _glide_interpolate, GLIDE_EASINGS


# ---------------------------------------------------------------------------
# _ease: clamps and curve properties
# ---------------------------------------------------------------------------

def test_ease_clamps_below_zero():
    for kind in GLIDE_EASINGS:
        assert _ease(-0.5, kind) == 0.0
        assert _ease(0, kind) == 0.0


def test_ease_clamps_above_one():
    for kind in GLIDE_EASINGS:
        assert _ease(1.5, kind) == 1.0
        assert _ease(1, kind) == 1.0


def test_ease_linear_is_identity():
    for t in (0.1, 0.25, 0.5, 0.75, 0.9):
        assert _ease(t, "linear") == t


def test_ease_in_slow_start():
    # ease_in: t^2 -> value at 0.5 is 0.25 (less than linear)
    assert _ease(0.5, "ease_in") == 0.25
    assert _ease(0.25, "ease_in") < 0.25  # slower than linear in the first half


def test_ease_out_fast_start():
    # ease_out: 1-(1-t)^2 -> value at 0.5 is 0.75 (more than linear)
    assert _ease(0.5, "ease_out") == 0.75
    assert _ease(0.25, "ease_out") > 0.25  # faster than linear in the first half


def test_ease_in_out_is_smoothstep_symmetric():
    # smoothstep is symmetric about t=0.5, so f(0.5)=0.5 and f(t)+f(1-t)=1.
    assert _ease(0.5, "ease_in_out") == 0.5
    for t in (0.1, 0.25, 0.4):
        assert abs(_ease(t, "ease_in_out") + _ease(1 - t, "ease_in_out") - 1.0) < 1e-9


def test_ease_in_out_slower_at_endpoints():
    # Smoothstep starts slower than linear (derivative is 0 at t=0 and t=1).
    assert _ease(0.1, "ease_in_out") < 0.1
    assert _ease(0.9, "ease_in_out") > 0.9


# ---------------------------------------------------------------------------
# _glide_interpolate: endpoints + midpoint + linearity
# ---------------------------------------------------------------------------

def test_interpolate_at_t_zero_is_start():
    for kind in GLIDE_EASINGS:
        assert _glide_interpolate(10, 20, 100, 200, 0.0, kind) == (10, 20)


def test_interpolate_at_t_one_is_target():
    for kind in GLIDE_EASINGS:
        assert _glide_interpolate(10, 20, 100, 200, 1.0, kind) == (100, 200)


def test_interpolate_linear_midpoint():
    x, y = _glide_interpolate(0, 0, 100, 200, 0.5, "linear")
    assert x == 50.0 and y == 100.0


def test_interpolate_ease_in_out_midpoint_is_midpoint():
    # Smoothstep is symmetric -> midpoint of input maps to midpoint of output.
    x, y = _glide_interpolate(0, 0, 100, 200, 0.5, "ease_in_out")
    assert x == 50.0 and y == 100.0


def test_interpolate_ease_in_undershoots_at_midpoint():
    # ease_in: t^2 -> at t=0.5, position is 25% of the way (not 50%).
    x, _ = _glide_interpolate(0, 0, 100, 0, 0.5, "ease_in")
    assert x == 25.0


def test_interpolate_ease_out_overshoots_at_midpoint():
    # ease_out: at t=0.5, position is 75% of the way.
    x, _ = _glide_interpolate(0, 0, 100, 0, 0.5, "ease_out")
    assert x == 75.0


def test_interpolate_monotonic_progress():
    # Each easing must be monotonically non-decreasing along a 1D axis.
    for kind in GLIDE_EASINGS:
        prev_x = None
        for i in range(0, 101):
            t = i / 100.0
            x, _ = _glide_interpolate(0, 0, 1000, 0, t, kind)
            if prev_x is not None:
                assert x >= prev_x - 1e-9, f"{kind} regressed at t={t}: {prev_x}->{x}"
            prev_x = x


def test_interpolate_handles_negative_delta():
    # Gliding "backwards" (end < start) must still interpolate correctly.
    for kind in GLIDE_EASINGS:
        s = _glide_interpolate(100, 100, 0, 0, 0.0, kind)
        e = _glide_interpolate(100, 100, 0, 0, 1.0, kind)
        assert s == (100, 100)
        assert e == (0, 0)


def test_interpolate_zero_distance_stays_put():
    # If from == to, every step lands on the start point regardless of easing.
    for kind in GLIDE_EASINGS:
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            assert _glide_interpolate(42, 7, 42, 7, t, kind) == (42, 7)


def test_glide_easings_lists_expected_names():
    assert set(GLIDE_EASINGS) == {"linear", "ease_in", "ease_out", "ease_in_out"}
