"""The lines of a laser: reading them, which ones make an image, and the signal in their pixels."""
from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from core.laser.image import (
    LaserImage,
    LineSignal,
    build,
    isotopes_at,
    row_of_pixels,
    shots_in_pixel,
    spread_of,
)
from core.laser.lines import (
    DOWN,
    LEFT,
    SPOT,
    UP,
    LaserLine,
    distance_between,
    images_of,
    is_even,
    row_names,
)
from core.laser.shots import delay_from, delay_of, mean_shot
from loading.nu_laser import laser_folders, read_line, read_lines, read_transit
from tests.laser_run import (
    plan,
    write_cell_gas,
    write_image,
    write_line,
    write_pulses,
    write_transit,
)


def a_line(number=1, name="Plate 1 line 1", image="", y=0.0, **other):
    """A line, without a run."""
    known = {"path": f"/{number}", "number": number, "name": name, "image": image, "run": "run", "x": 0.0, "y": y,
             "z": 0.0, "step": 2.0, "spot": 10.0, "shots": 500, "rate": 50.0, "fluence": 1.0, "time": ""}
    return LaserLine(**{**known, **other})


def grouped(lines):
    """Names of the images, and the numbers of their lines."""
    return [(name, [row.number for row in rows]) for name, rows in images_of(lines)]


# ── Which lines make an image ──────────────────────────────────────────


def test_lines_with_numbers_below_each_other_are_an_image():
    lines = [a_line(plate * 10 + row, f"Plate {plate} line {row}", y=plate * 5000 + row * 10)
             for plate in (1, 2) for row in (1, 2, 3, 4)]
    assert grouped(lines) == [("Plate 1 line", [11, 12, 13, 14]), ("Plate 2 line", [21, 22, 23, 24])]


def test_a_line_somewhere_else_is_another_image():
    lines = [a_line(row, f"Cal_{row}", y=row * 10) for row in (1, 2, 3)]
    assert grouped([*lines, a_line(4, "Cal_4", y=900.0)]) == [("Cal_1", [1, 2, 3]), ("Cal_4", [4])]
    assert grouped([*lines, a_line(4, "Cal_4", y=40, shots=100)]) == [("Cal_1", [1, 2, 3]), ("Cal_4", [4])]
    assert grouped([*lines, a_line(4, "Cal_4", y=40, x=300.0)]) == [("Cal_1", [1, 2, 3]), ("Cal_4", [4])]


def test_the_plan_puts_lines_together_from_several_runs():
    lines = [a_line(1, "a", "Tune", y=300.0), a_line(2, "b", "Other", y=5.0), a_line(3, "c", "Tune", y=100.0)]
    assert grouped(lines) == [("Tune", [3, 1]), ("Other", [2])]


def test_lines_with_other_settings_are_never_mixed():
    """A 5 µm line at 500 shots per s and one at 20 cannot have the same pixels."""
    lines = [a_line(1, "a", "Tune", spot=5.0), a_line(2, "a", "Tune", spot=5.0, rate=500.0),
             a_line(3, "a", "Tune", spot=80.0), a_line(4, "a", "Tune", spot=5.0)]
    assert grouped(lines) == [("Tune, 5 µm, 50 Hz", [1, 4]), ("Tune, 5 µm, 500 Hz", [2]), ("Tune, 80 µm, 50 Hz", [3])]


def test_no_two_images_have_the_same_name():
    far = [a_line(number, "Line", y=number * 5000.0, time=time) for number, time in ((1, "10:43"), (2, "11:08"))]
    assert [name for name, _ in images_of(far)] == ["Line, 10:43", "Line, 11:08"]
    assert [name for name, _ in images_of([replace(line, time="") for line in far])] == ["Line (1)", "Line (2)"]


def test_rows_with_the_same_name_are_told_apart_by_the_time():
    rows = [a_line(1, "NIST_1", time="10:43"), a_line(2, "NIST_1", time="10:47")]
    assert row_names(rows) == ["10:43", "10:47"]
    assert row_names([rows[0], replace(rows[1], name="NIST_2")]) == ["NIST_1", "NIST_2"]
    assert row_names([rows[0], replace(rows[1], time="")]) == ["NIST_1", "NIST_1"]
    assert row_names([*rows, a_line(3, "NIST_4", time="10:47")]) == ["NIST_1, 10:43", "NIST_1, 10:47", "NIST_4, 10:47"]


def test_an_even_image_has_lines_at_the_same_distance():
    rows = [a_line(row, y=row * 10.0) for row in range(4)]
    assert is_even(rows) and distance_between(rows) == 10
    assert not is_even(rows[:2])
    assert not is_even([*rows, a_line(9, y=500.0)])
    assert is_even([*rows[:3], a_line(9, y=30.0, x=400.0)])
    assert not is_even([*rows[:3], a_line(9, y=30.0, x=4000.0)])
    assert not is_even([replace(row, direction=SPOT) for row in rows])
    again = [a_line(row) for row in range(4)]
    assert not is_even(again) and distance_between(again) == 10


# ── The pixels ─────────────────────────────────────────────────────────


def test_a_pixel_is_as_wide_as_the_spot_but_not_shorter_than_a_spectrum():
    line = a_line(step=2.0, spot=10.0, rate=50.0)
    assert shots_in_pixel(line, 0.001) == 5
    assert shots_in_pixel(line, 0.5174) == 26
    assert shots_in_pixel(a_line(step=20.0), 0.001) == 1


def test_a_pixel_can_be_a_single_shot_when_the_spectra_are_short_enough():
    line = a_line(step=2.0, spot=10.0, rate=50.0)
    assert shots_in_pixel(line, 0.001, single=True) == 1 and shots_in_pixel(line, 0.05, single=True) == 3
    assert shots_in_pixel(replace(line, direction=SPOT, step=1.0), 0.001) == 1


def test_a_pixel_ends_where_the_next_shot_begins():
    """The laser does not shoot at exactly the same distance in time; no spectrum is lost or counted twice."""
    shots = np.array([1.0, 1.1, 1.22, 1.3, 1.4])
    counts = np.arange(300.0)[:, None]
    net, blank, _ = row_of_pixels(LineSignal(counts, 0.01, shots), 1, 5)
    assert np.allclose(net[:, 0] + blank[0], [10450, 11550, 12550, 13450, 14450])


def test_the_blank_is_taken_away_and_the_signal_stays():
    """10 shots per s and spectra of 0.25 s: the edges of pixels and spectra are not at the same time."""
    dwell, shots = 0.25, 2.0 + np.arange(40) / 10
    starts = np.arange(40) * dwell
    on = np.clip(np.minimum(starts + dwell, 6.0) - np.maximum(starts, 2.0), 0, dwell) / dwell
    counts = np.column_stack([on * 50 + 3, np.full(40, 7.0)])
    net, blank, spread = row_of_pixels(LineSignal(counts, dwell, shots), 5, 8)
    assert net.shape == (8, 2)
    assert np.allclose(net[:, 0], 200) and np.allclose(net[:, 1], 0)
    assert np.allclose(blank, [12, 28]) and np.allclose(spread, 0)


def test_a_line_that_was_stopped_has_empty_pixels_at_its_end():
    counts = np.full((12, 1), 5.0)
    net, _, _ = row_of_pixels(LineSignal(counts, 0.1, 0.2 + np.arange(40) / 10), 5, 8)
    assert np.isfinite(net[:2]).all() and np.isnan(net[2:]).all()


def test_without_shots_nothing_is_measured():
    net, blank, _ = row_of_pixels(LineSignal(np.ones((5, 2)), 0.1, np.empty(0)), 5, 3)
    assert np.isnan(net).all() and np.isnan(blank).all()


def an_image(net, sd, spectra=1.0, masses=(26.982, 55.935)):
    """An image with these pixels."""
    net = np.asarray(net, dtype=float)
    rows = [a_line(number) for number in range(len(net))]
    flat = np.zeros((len(net), net.shape[2]))
    return LaserImage("a", rows, np.asarray(masses), net, flat, flat + sd, 1.0, 1.0, spectra)


def test_an_isotope_has_a_signal_when_a_tenth_of_the_pixels_is_above_the_blank():
    net = np.zeros((2, 20, 2))
    net[0, :4, 0], net[0, :3, 1] = 31, 31
    assert list(an_image(net, 10).with_signal) == ["27Al"]
    assert list(an_image(net, 11).with_signal) == []
    assert list(an_image(net, 11, spectra=4).with_signal) == ["27Al"]


def test_a_single_count_is_no_signal_where_the_blank_is_empty():
    net = np.zeros((1, 10, 2))
    net[0, :, 0], net[0, :, 1] = 1, 4
    assert list(an_image(net, 0).with_signal) == ["56Fe"]


def test_the_shares_of_the_isotopes_with_a_signal_make_100():
    net = np.zeros((1, 10, 2))
    net[0, :, 0], net[0, :, 1] = 300, 100
    net[0, 9] = np.nan
    image = an_image(net, 1)
    assert np.allclose(image.share("27Al")[0, :9], 75) and np.allclose(image.share("56Fe")[0, :9], 25)
    assert np.isnan(image.share("27Al")[0, 9])


def test_the_spread_of_the_pixels():
    assert spread_of(np.array([[90.0, 110.0, np.nan]])) == pytest.approx(14.142, abs=0.001)
    assert spread_of(np.array([[-1.0, 1.0]])) is None and spread_of(np.array([np.nan])) is None


def test_a_mass_is_named_after_its_most_abundant_isotope():
    assert isotopes_at([26.982, 39.96, 57.93, 113.90]) == {"27Al": 0, "40Ca": 1, "58Ni": 2, "114Cd": 3}


# ── Reading ────────────────────────────────────────────────────────────


def test_a_measurement_becomes_an_image(tmp_path):
    folder = write_image(tmp_path, lines=3)
    places = laser_folders(folder)
    assert places == [folder / "Image001"] == laser_folders(places[0]) == laser_folders(places[0] / "00002")
    lines = read_lines(places[0])
    assert [line.name for line in lines] == ["Image 1", "Image 2", "Image 3"]
    assert [line.time for line in lines] == ["10:10", "10:11", "10:12"]
    assert (lines[0].length, lines[0].speed) == (50, 50)
    (name, rows), = images_of(lines)
    *steps, image = build(name, rows, read_line)
    assert steps == [1, 2, 3] and image.lost == [] and is_even(image.rows)
    assert image.net.shape == (3, 10, 3) and image.pixel == 5 and image.spectra == pytest.approx(10)
    assert np.allclose(image.rate("27Al"), 200 / 0.01, rtol=1e-3) and np.allclose(image.rate("88Sr"), 40 / 0.01, rtol=1e-3)
    assert np.allclose(image.blank[:, image.isotopes["27Al"]], 2 / 0.01, rtol=1e-3)
    assert list(image.with_signal) == ["27Al", "88Sr"]


def test_the_shots_before_the_pause_are_not_the_line(tmp_path):
    folder = tmp_path / "run" / "Image001"
    folder.mkdir(parents=True)
    line = plan(1, "one", 0.0)
    (folder / "laser.info").write_text(json.dumps({"LaserLineInfo": [line]}))
    shots = write_line(folder, line)
    _, signal = read_line(read_lines(folder)[0])
    assert len(signal.shots) == 50 and np.allclose(signal.shots, shots)
    assert signal.shots[0] > 0.5


def test_only_lines_that_were_measured_are_read(tmp_path):
    folder = write_image(tmp_path, lines=3) / "Image001"
    (folder / "00002" / "run.info").rename(folder / "00002" / "gone.info")
    assert [line.number for line in read_lines(folder)] == [1, 3]


def test_a_line_that_cannot_be_read_leaves_an_empty_row(tmp_path):
    folder = write_image(tmp_path, lines=3)
    lines = read_lines(folder / "Image001")

    def read(line):
        if line.number == 2:
            raise OSError("no such file")
        return read_line(line)

    *_, image = build("a", lines, read)
    assert image.lost == ["Image 2"]
    assert np.isnan(image.net[1]).all() and np.isfinite(image.net[[0, 2]]).all()
    assert list(image.with_signal) == ["27Al", "88Sr"]
    with pytest.raises(ValueError):
        list(build("a", lines[1:2], read))


def test_a_folder_without_a_laser_has_no_lines(tmp_path):
    (tmp_path / "sample").mkdir()
    assert laser_folders(tmp_path / "sample") == []


def test_folders_with_many_measurements(tmp_path):
    first = write_image(tmp_path / "month" / "21", "A")
    second = write_image(tmp_path / "month", "B")
    assert laser_folders(tmp_path / "month") == [first / "Image001", second / "Image001"]


def folder_with(tmp_path, *plans, group=1):
    """A folder with this plan, still without runs."""
    folder = tmp_path / "run" / "Image001"
    folder.mkdir(parents=True)
    (folder / "laser.info").write_text(json.dumps({"AcquisitionLineGroupSize": group, "LaserLineInfo": plans}))
    return folder


def test_a_shot_that_the_trigger_tells_twice_counts_once(tmp_path):
    line = plan(1, "one", 0.0)
    folder = folder_with(tmp_path, line)
    shots = write_line(folder, line, twice=(0, 7, 8, 49))
    _, signal = read_line(read_lines(folder)[0])
    assert len(signal.shots) == 50 and np.allclose(signal.shots, shots)


def test_more_shots_than_planned_are_told_but_not_shown(tmp_path):
    line = plan(1, "one", 0.0)
    folder = folder_with(tmp_path, line)
    write_line(folder, line, more=30)
    *_, image = build("a", read_lines(folder), read_line)
    assert image.shots == [80] and image.net.shape[1] == 10


def test_the_delay_is_read_from_the_file_of_codaq(tmp_path):
    line = plan(1, "one", 0.0)
    folder = folder_with(tmp_path, line)
    write_line(folder, line, delay=0.03)
    assert read_transit(folder) == (None, False) and read_lines(folder)[0].transit is None
    write_transit(folder, 30.0)
    row, = read_lines(folder)
    assert not row.changes
    *_, image = build("a", [row], read_line)
    assert image.delays == [0.03] and np.allclose(image.rate("27Al"), 20000, rtol=1e-3)
    *_, image = build("a", [row], read_line, 0.0)
    assert image.delays == [0.0] and image.rate("27Al")[0, 0] == pytest.approx(14000, rel=1e-3)


def test_the_gas_of_the_reaction_cell_is_read(tmp_path):
    line = plan(1, "one", 0.0)
    folder = folder_with(tmp_path, line)
    write_line(folder, line)
    assert read_lines(folder)[0].cell_gas == ()
    write_cell_gas(folder.parent, 15.2, 5, 0)
    assert read_lines(folder)[0].cell_gas == (15.2, 5)


def test_a_spot_has_a_pixel_for_each_shot(tmp_path):
    line = plan(1, "Spot_1", 0.0, "Spot", shots=0, step=3.5, spot=50.0, direction=SPOT)
    folder = folder_with(tmp_path, line)
    write_line(folder, line)
    row, = read_lines(folder)
    assert row.is_spot and row.shots == 20 and row.step == 1
    *_, image = build("a", [row], read_line)
    assert image.net.shape == (1, 20, 3) and np.allclose(image.rate("27Al"), 20000, rtol=1e-3)


def test_several_lines_in_one_run_are_told_apart(tmp_path):
    plans = [plan(1, "a_1", 0.0), plan(2, "a_2", 5.0, shots=40)]
    folder = folder_with(tmp_path, *plans, group=2)
    write_line(folder, plans[0], more=150)
    first, second = 1.0 + np.arange(50) / 50, 3.0 + np.arange(40) / 50
    write_pulses(folder / "00001", np.concatenate([np.arange(10) / 50 + 0.1, first, second]))
    one, two = read_lines(folder)
    assert (one.path, one.together, two.part) == (two.path, (50, 40), 1) and one.key != two.key
    assert np.allclose(read_line(one)[1].shots, first) and np.allclose(read_line(two)[1].shots, second)
    write_pulses(folder / "00001", first)
    with pytest.raises(ValueError):
        read_line(one)


# ── Directions ─────────────────────────────────────────────────────────


def test_where_a_line_begins_and_ends():
    forward, back = a_line(x=100.0, y=20.0, step=1.0, shots=50), a_line(x=150.0, y=30.0, step=1.0, shots=50, direction=LEFT)
    assert (forward.along, forward.across) == (100, 20) and (back.along, back.across) == (100, 30)
    down, up = a_line(x=5.0, y=100.0, step=1.0, shots=50, direction=DOWN), a_line(x=9.0, y=150.0, step=1.0, shots=50, direction=UP)
    assert (down.along, down.across) == (100, 5) and (up.along, up.across) == (100, 9)


def test_an_image_with_lines_in_both_directions_and_a_free_shape():
    """Every second line goes back, and the last one begins two pixels further."""
    rows = [a_line(0, x=0.0, y=0.0, step=1.0, spot=1.0, shots=10, rate=10.0),
            a_line(1, x=10.0, y=1.0, step=1.0, spot=1.0, shots=10, rate=10.0, direction=LEFT),
            a_line(2, x=2.0, y=2.0, step=1.0, spot=1.0, shots=10, rate=10.0)]

    def read(row):
        counts = np.concatenate([np.zeros(10), np.arange(1.0, 11.0)])[:, None]
        return [26.982], LineSignal(counts, 0.1, 1.0 + np.arange(10) / 10)

    *_, image = build("a", rows, read)
    ramp = np.arange(10.0, 110.0, 10.0)
    assert image.net.shape == (3, 12, 1)
    assert np.allclose(image.net[0, :10, 0], ramp) and np.allclose(image.net[1, :10, 0], ramp[::-1])
    assert np.isnan(image.net[2, :2, 0]).all() and np.allclose(image.net[2, 2:, 0], ramp)


# ── Single shots ───────────────────────────────────────────────────────


def shot_signal(delay, width=0.003, dwell=0.001, period=0.02, count=200, blank=0.0):
    """Counts of each spectrum when every shot gives a signal of this width, and the shots."""
    shots = 1.0 + np.arange(count) * period
    starts = np.arange(int((shots[-1] + 1) / dwell)) * dwell
    counts = np.full(len(starts), blank)
    for shot in shots:
        counts += np.clip(np.minimum(starts + dwell, shot + delay + width) - np.maximum(starts, shot + delay), 0, None)
    return counts * 1e6, dwell, shots


@pytest.mark.parametrize("delay", [0.0004, 0.005, 0.0155, 0.0193, 0.034, 0.18])
def test_the_delay_is_found_in_the_signal(delay):
    counts, dwell, shots = shot_signal(delay, period=0.0201)
    assert delay_of(counts, dwell, shots) == pytest.approx(delay, abs=0.7 * dwell)


def test_what_the_mean_shot_tells():
    counts, dwell, shots = shot_signal(0.012, width=0.004, period=0.0201)
    mean = mean_shot(counts / dwell, dwell, shots)
    assert mean.period == pytest.approx(0.0201) and mean.width == pytest.approx(0.004, abs=0.0006)
    assert mean.rest == pytest.approx(0, abs=0.01) and mean.washout < 0.005
    assert mean.values.max() == pytest.approx(1e6, rel=0.02)


def test_signals_that_run_into_each_other_leave_a_rest():
    counts, dwell, shots = shot_signal(0.0, width=0.008, period=0.0101)
    steady = mean_shot(counts + 0.25 * counts.max(), dwell, shots)
    assert steady.rest == pytest.approx(0.2, abs=0.03)


def test_long_spectra_or_no_signal_have_no_delay():
    counts, _, shots = shot_signal(0.01)
    assert mean_shot(counts[::6], 0.006, shots) is None and delay_of(counts[::6], 0.006, shots) is None
    assert delay_of(np.zeros(len(counts)), 0.001, shots) is None and mean_shot(counts, 0.001, shots[:2]) is None


def test_the_delay_of_several_isotopes_is_their_median():
    good, dwell, shots = shot_signal(0.0155, period=0.0201)
    other = shot_signal(0.005, period=0.0201)[0]
    size = min(len(good), len(other))
    counts = np.column_stack([good[:size], good[:size] / 7, other[:size], np.zeros(size)])
    assert delay_from(counts, dwell, shots) == pytest.approx(0.0155, abs=0.0007)
    assert delay_from(counts[:, 3:], dwell, shots) is None
