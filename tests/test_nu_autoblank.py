"""What the autoblanker closed is taken out of the signals, and nothing else."""
import numpy as np
import pytest
from nu_run import autoblank, write_run

from loading.nu_autoblank import closed_windows, edges_to_windows
from loading.nu_blanking import mass_flags, read_nu_blanking
from loading.vitesse_loading import read_nu_autob_binary, read_nu_directory

REAL = dict(start=(0.0405104453917104, 0.00773981241680299), end=(-0.00858145883440464, 0.00763624356577202))
"""Mass calibration of the blanker of a real run."""

GOLD, SILVER = (195.0, 199.0), (105.0, 109.0)


@pytest.fixture
def run(tmp_path):
    """A run of 1000 points, each made of 8 acquisitions."""
    return write_run(tmp_path, "A", accumulations=8, points=1000)


def closed_points(run):
    """First and last point that is not a number, by mass number."""
    masses, signals, _ = read_nu_directory(run)
    points = {round(float(mass)): np.flatnonzero(np.isnan(signals[:, n])) for n, mass in enumerate(masses)}
    assert all(len(found) == found[-1] - found[0] + 1 for found in points.values() if len(found))
    return {mass: (int(found[0]), int(found[-1])) for mass, found in points.items() if len(found)}


def test_the_edges_give_the_masses_of_the_method():
    """The method of this run blanks m/z 30 to 41."""
    windows = edges_to_windows([718.75, 822.5], REAL["start"], REAL["end"])
    assert windows == [pytest.approx((30.0, 41.0), abs=0.05)]


def test_a_narrow_window_around_one_isotope(run):
    """From acquisition 1601, the first one of point 200, until 3999."""
    autoblank(run, [(2, None), (1601, [GOLD]), (4000, None), (7999, None)], **REAL)
    assert closed_points(run) == {197: (200, 499)}
    assert closed_points(run)[197][1] == (3999 - 1) // 8


def test_a_point_that_was_closed_in_part_is_not_used(run):
    autoblank(run, [(1604, [GOLD]), (4002, None)])
    assert closed_points(run) == {197: (200, 500)}


def test_several_masses_until_the_same_opening(run):
    """Whether the second event names the first window again or not."""
    for second in ([SILVER], [SILVER, GOLD]):
        autoblank(run, [(1601, [GOLD]), (2401, second), (4001, None)], **REAL)
        assert closed_points(run) == {197: (200, 499), 107: (300, 499)}
        blanking = read_nu_blanking(run)
        flags = mass_flags([106.905, 196.967, 55.935], blanking)
        assert [flag["autoblank_fraction"] for flag in flags.values()] == [0.2, 0.3, 0.0]


def test_a_mass_that_is_still_closed_at_the_end(run):
    autoblank(run, [(7201, [GOLD])], **REAL)
    assert closed_points(run) == {197: (900, 999)}
    assert mass_flags([196.967], read_nu_blanking(run))[196.967]["autoblank_fraction"] == pytest.approx(0.1)


def test_a_mass_can_close_again(run):
    autoblank(run, [(801, [GOLD]), (1601, None), (2401, [GOLD]), (3201, None)], **REAL)
    masses, signals, _ = read_nu_directory(run)
    closed = np.isnan(signals[:, np.argmin(abs(masses - 196.967))])
    assert np.flatnonzero(np.diff(closed)).tolist() == [99, 199, 299, 399]


def test_every_cycle_counts_its_own_acquisitions(run, tmp_path):
    """What was closed at the end of a cycle is open in the next one."""
    autoblank(run, [(81, [GOLD]), (161, None), (721, [SILVER])], **REAL)
    first, second = (read_nu_autob_binary(tmp_path / "A" / "1.autob") for _ in range(2))
    for event in second:
        event["cyc_number"] = 2
    closed = closed_windows(first + second[:2], 8, REAL["start"], REAL["end"], {1: 100, 2: 50})
    assert [(window.cycle, window.first, window.end, round(window.low)) for window in closed] == [
        (1, 10, 20, 195), (1, 90, 100, 105), (2, 10, 20, 195)]


def test_a_run_without_events(run):
    masses, signals, _ = read_nu_directory(run)
    assert signals.shape == (1000, len(masses)) and np.isfinite(signals).all()
    assert read_nu_blanking(run)["auto"] == []
