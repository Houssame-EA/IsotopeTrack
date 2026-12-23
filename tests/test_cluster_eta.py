"""The clustering time estimate: curves, learning, and the progress bar's words."""

from __future__ import annotations

import pytest

from results.cluster import eta


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def fresh_factors(monkeypatch):
    """Start every test with nothing learned and nothing written to settings."""
    monkeypatch.setattr(eta, "_factors", {})
    monkeypatch.setattr(eta, "_save", lambda: None)


def test_curve_reproduces_the_benchmark_point():
    """At the reference size the curve gives the measured time."""
    assert eta.curve_seconds("HDBSCAN", 128000) == pytest.approx(145.833)
    assert eta.curve_seconds("OPTICS", 64000) < eta.curve_seconds("OPTICS", 128000)


def test_learning_moves_the_prediction_towards_the_measured_time():
    """A fit that took four times the curve pulls the next prediction up."""
    curve = eta.curve_seconds("HDBSCAN", 30000)
    eta.learn("HDBSCAN", 30000, 4 * curve)
    assert eta.predict("HDBSCAN", 30000) == pytest.approx(4 * curve, rel=1e-3)
    eta.learn("HDBSCAN", 30000, curve)
    assert curve < eta.predict("HDBSCAN", 30000) < 4 * curve


def test_very_short_fits_teach_nothing():
    """Fits under 0.2 s are timer noise and leave the curve alone."""
    eta.learn("K-Means", 5000, 0.01)
    assert eta.predict("K-Means", 5000) == pytest.approx(eta.curve_seconds("K-Means", 5000))


def test_plan_has_every_stage_and_skips_preparation_when_cached():
    """② Cluster's plan lists preparation, each algorithm and characterisation."""
    plan = eta.cluster_plan(["K-Means", "HDBSCAN"], 35000, "UMAP")
    assert [name for name, _ in plan] == ["prepare", "K-Means", "HDBSCAN", "characterise"]
    cached = eta.cluster_plan(["K-Means"], 35000, "UMAP", prepare=False)
    assert [name for name, _ in cached] == ["K-Means", "characterise"]


def test_a_long_step_counts_down_and_then_says_it_is_late():
    """While one fit runs the time left falls, never rises, then turns into a notice."""
    clock = FakeClock()
    job = eta.Progress("② Cluster", prior=60, clock=clock)
    clock.t = 20
    job.report(0.33, "Fitting HDBSCAN…")
    lefts = []
    for t in (25, 35, 45, 55):
        clock.t = t
        lefts.append(job.remaining())
    assert lefts == sorted(lefts, reverse=True)
    clock.t = 400
    assert job.remaining() == -1
    assert "longer than expected" in job.text()


def test_bar_never_goes_backwards():
    """The shown fraction only grows, even when the estimate is revised."""
    clock = FakeClock()
    job = eta.Progress("① Evaluate K", prior=10, clock=clock)
    shown = []
    for t, f in ((2, 0.1), (4, 0.1), (6, 0.12), (30, 0.13), (31, 0.5)):
        clock.t = t
        job.report(f)
        shown.append(job.fraction())
    assert shown == sorted(shown)


def test_counts_replace_the_percentage():
    """A count in the message, or given directly, is shown as done / total."""
    clock = FakeClock()
    job = eta.Progress("↻ Bootstrap K", show_detail=False, clock=clock)
    job.report(0.24, "Bootstrapping K stability (12/50)…")
    assert "12 / 50" in job.text() and "%" not in job.text()
    assert "Bootstrapping" not in job.text()
    sweep = eta.Progress("Sweep", clock=clock)
    sweep.report(0.2, "K-Means", count=(12, 60))
    assert sweep.text().startswith("Sweep · K-Means · 12 / 60")


def test_estimating_until_there_is_something_to_go_on():
    """Without a prediction, the first seconds say so instead of guessing."""
    clock = FakeClock()
    job = eta.Progress("↻ Stability", clock=clock)
    clock.t = 0.5
    job.report(0.05)
    assert "estimating…" in job.text()
    clock.t = 10
    job.report(0.5)
    assert "left" in job.text()


@pytest.mark.parametrize("seconds, text", [
    (3, "about 0:05 left"),
    (42, "about 0:45 left"),
    (125, "about 2:10 left"),
    (700, "about 12 min left"),
    (8000, "about 2 h 14 min left"),
])
def test_time_left_wording(seconds, text):
    """Remaining times are rounded to steps that do not flicker."""
    assert eta.left_text(seconds) == text


def test_elapsed_clock():
    """Elapsed time reads as m:ss, with hours when needed."""
    assert eta.clock_text(65) == "1:05"
    assert eta.clock_text(3725) == "1:02:05"
