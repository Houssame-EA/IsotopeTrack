"""The window with the laser images, and the part of the sidebar that opens it."""
from __future__ import annotations

import gc
import json
import weakref
from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from results.figure_builder.core.images import unpack
from results.figure_builder.ui.clipboard import copied_images
from tests.laser_run import write_cell_gas, write_image, write_transit
from tools.theme import theme
from ui import sidebar as sidebar_module
from ui.laser import entry, mix, share
from ui.laser import window as window_module
from ui.laser.look import MIX, RATIO, color_table
from ui.laser.mix import COLORS
from ui.laser.window import EVERY, IMAGE, ONE_EACH, PROFILE, SHARE, SHOTS, LaserWindow
from utils.unit import units
from widget.windows import release_window


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    """Settings of its own, and the units and the theme of before at the end."""
    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "settings.ini")
    for module in (window_module, entry, sidebar_module):
        monkeypatch.setattr(module, "_settings", lambda: QSettings(path, QSettings.Format.IniFormat))
    before, dark = units.current, theme.is_dark
    yield QSettings(path, QSettings.Format.IniFormat)
    units.set(before)
    theme.set_theme("dark" if dark else "light")
    app.processEvents()


@pytest.fixture
def window():
    """An empty laser window that is on screen."""
    window = LaserWindow()
    window.show()
    yield window
    window.close()
    release_window(window)


@pytest.fixture
def told(monkeypatch):
    """What the message boxes said."""
    texts = []
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda *about: texts.append(about[2]))
    return texts


def test_a_measurement_is_shown(window, tmp_path):
    assert window.image is None and not window.save_button.isEnabled()
    window.add_runs([str(write_image(tmp_path))])
    assert [window.list.item(row).text() for row in range(window.list.count())] == ["Image  (4)"]
    assert window.image.net.shape == (4, 10, 3)
    assert list(window._small) == ["27Al", "88Sr"] and window.isotope == "27Al"
    assert window._name.text() == "²⁷Al" and window.facts.told["Mean"].text() == "20,000 counts/s"
    assert window.facts.pixel.currentText() == "5 µm, 5 shots" and window.facts.square.isEnabled()
    assert window.save_button.isEnabled() and window.status_label.text() == ""


def test_a_click_shows_an_isotope_large(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    QTest.mouseClick(window._small["88Sr"], Qt.MouseButton.LeftButton)
    assert window._name.text() == "⁸⁸Sr" and window.facts.told["Mean"].text() == "4,000 counts/s"
    assert window._small["88Sr"].isChecked() and not window._small["27Al"].isChecked()
    window.show_unit(SHARE)
    assert window.facts.told["Mean"].text() == "16.7 % of total"


def test_the_isotopes_that_are_listed(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.which.setCurrentText(EVERY)
    assert list(window._small) == ["27Al", "88Sr", "197Au"]
    window.show_isotope("197Au")
    window.which.setCurrentText(ONE_EACH)
    assert list(window._small) == ["27Al", "88Sr"] and window.isotope == "27Al"


def test_without_a_signal_it_says_so(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, counts=(0, 0, 0)))])
    assert window._name.text() == "No signal" and not window.middle.isVisible() and not window.save_button.isEnabled()
    assert window.nothing.isVisible() and "gas blank" in window.nothing.text()
    window.which.setCurrentText(EVERY)
    assert window.middle.isVisible() and window.save_button.isEnabled()


def test_a_run_is_not_added_twice_and_other_images_stay(window, tmp_path, monkeypatch):
    first = str(write_image(tmp_path, "First"))
    window.add_runs([first])
    read = []
    monkeypatch.setattr(window_module, "read_line", lambda line, now=window_module.read_line: read.append(line.name) or now(line))
    window.add_runs([first, str(write_image(tmp_path, "Second", lines=2))])
    assert [name for name, _ in window.images] == ["First", "Second"] and window.list.currentRow() == 1
    assert read == ["Second 1", "Second 2"]
    window.list.setCurrentRow(0)
    assert len(read) == 2 and window.image.name == "First"
    window.remove()
    assert [name for name, _ in window.images] == ["Second"] and window.image.name == "Second"
    window.remove()
    assert window.image is None and window._made == {} and window._name.text() == "No image yet"


def test_folders_without_lines_are_told(window, tmp_path, told):
    (tmp_path / "sample").mkdir()
    window.add_runs([str(tmp_path / "sample")])
    assert told == ["sample: there is no laser.info in it"] and window.images == []


def test_an_image_that_cannot_be_read_is_told(window, tmp_path, told):
    folder = write_image(tmp_path, lines=1)
    for file in (folder / "Image001" / "00001").glob("*.integ"):
        file.rename(file.with_suffix(".gone"))
    window.add_runs([str(folder)])
    assert len(told) == 1 and told[0].startswith("Image") and window.image is None


def test_the_delay_is_that_of_the_file_until_another_one_is_typed(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, transit=30.0, delay=0.03))])
    assert window.facts.delay.value() == 30 and window.facts.about_delay.text() == "It is Transit 1 in the file."
    assert np.allclose(window.values_of("27Al"), 20000, rtol=1e-3)
    window.facts.delay.setValue(0)
    window.facts.delay.editingFinished.emit()
    values = window.values_of("27Al")
    assert np.allclose(values[:, 0], 14000, rtol=1e-3) and np.allclose(values[:, 1:], 20000, rtol=1e-3)
    assert window.facts.about_delay.text().startswith("Transit 1 in the file: 30 ms. ")
    window.facts.about_delay.linkActivated.emit("file")
    assert window.delay is None and window.facts.delay.value() == 30


def test_a_very_long_delay_in_the_file_is_told(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, transit=1000.0))])
    assert "very long" in window.facts.about_delay.text() and "Non-uniform" not in window.facts.about_delay.text()


def test_another_delay_is_only_for_the_open_image(window, tmp_path):
    first, second = (write_image(tmp_path, f"Run {number}", lines=1, transit=30.0) for number in (1, 2))
    told = json.loads((second / "Image001" / "laser.info").read_text())
    told["LaserLineInfo"][0]["imna"] = "Glass"
    (second / "Image001" / "laser.info").write_text(json.dumps(told))
    window.add_runs([str(first), str(second)])
    window.list.setCurrentRow(0)
    window.facts.delay.setValue(12)
    window.facts.delay.editingFinished.emit()
    assert window.delay == pytest.approx(0.012) and window.image.delays == [window.delay]
    window.list.setCurrentRow(1)
    assert window.delay is None and window.facts.delay.value() == 30 and window.image.delays == [0.03]
    window.list.setCurrentRow(0)
    assert window.facts.delay.value() == 12
    window.remove()
    assert not window._delays


def test_a_delay_that_changes_during_the_run_is_told(window, tmp_path):
    folder = write_image(tmp_path, lines=1)
    write_transit(folder / "Image001", 20.0, mode=1)
    window.add_runs([str(folder)])
    assert window.facts.delay.value() == 20 and "Non-uniform" in window.facts.about_delay.text()


def test_the_gas_of_the_reaction_cell_is_told(window, tmp_path):
    first, second = (write_image(tmp_path, f"Run {number}", lines=1) for number in (1, 2))
    for folder, flow in ((first, 15.0), (second, 10.0)):
        write_cell_gas(folder, flow, 5.0)
        told = json.loads((folder / "Image001" / "laser.info").read_text())
        told["LaserLineInfo"][0]["imna"] = "Glass"
        (folder / "Image001" / "laser.info").write_text(json.dumps(told))
    window.add_runs([str(first)])
    assert window.facts.told["SRC gas"].text() == "15 + 5 mL/min" and "SRC" not in window.facts.between.text()
    window.add_runs([str(second)])
    assert window.facts.told["SRC gas"].text() == "not the same"
    assert "15 + 5, 10 + 5 mL/min" in window.facts.between.text()


def test_a_pixel_for_each_shot(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    assert [window.facts.pixel.itemText(row) for row in (0, 1)] == ["5 µm, 5 shots", "1 µm, 1 shot"]
    window.facts.pixel.activated.emit(1)
    assert window.image.net.shape == (4, 50, 3) and window.image.pixel == 1
    assert np.allclose(window.values_of("27Al"), 20000, rtol=1e-3)
    window.facts.pixel.activated.emit(0)
    assert window.image.net.shape == (4, 10, 3)


def test_the_notation_of_the_settings_is_used(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    units.set(replace(units.current, number_format="scientific"))
    assert window.facts.told["Mean"].text() == "2.00e+04 counts/s"
    assert [text for _, text in window.large._bar.axis._tickLevels[0]][-1] == "2.0×10⁴"
    window.show_unit(SHARE)
    assert window.facts.told["Mean"].text() == "83.3 % of total" and window.large._bar.axis._tickLevels is None


def test_several_isotopes_are_chosen_with_a_key(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    QTest.mouseClick(window._small["88Sr"], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier)
    assert window.chosen == ["27Al", "88Sr"] and window._name.text() == "²⁷Al" and window.copy_button.text() == "Copy 2 images"
    assert all(small.isChecked() for small in window._small.values())
    QTest.mouseClick(window._small["27Al"], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
    assert window.chosen == ["88Sr"] and not window._small["27Al"].isChecked()
    QTest.mouseClick(window._small["88Sr"], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier)
    assert window.chosen == ["88Sr"]


def test_the_colours_are_kept_for_the_next_start(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    before = window.large._image.image.copy()
    window.look_row.colors.setCurrentText("viridis")
    window.look_row.boxes["reverse"].setChecked(True)
    assert not np.array_equal(window.large._image.image, before)
    assert np.array_equal(window.large._image.image[0, 0], color_table("viridis_r")[-1])
    again = LaserWindow()
    assert (again.look.colors, again.look.reverse, again.look.log) == ("viridis", True, False)
    assert again.look_row.colors.currentText() == "viridis" and again.look_row.boxes["reverse"].isChecked()
    release_window(again)


def test_the_ends_of_the_colour_scale_are_typed(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    assert (window.shown().layers[0].low, window.shown().layers[0].top) == (0, 20000)
    window.facts.low.setValue(10000)
    window.facts.top.setValue(30000)
    window.facts.top.editingFinished.emit()
    assert window.large._bar.levels() == (10000, 30000)
    assert window._small["27Al"]._picture is not None and window._layer(["27Al"], window.values_of("27Al")).top == 20000
    window.show_isotope("88Sr")
    assert (window.shown().layers[0].low, window.shown().layers[0].top) == (0, 4000)


def test_a_log_scale(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.look_row.boxes["log"].setChecked(True)
    layer = window.shown().layers[0]
    assert layer.low == pytest.approx(2000) and window.large._bar.levels() == pytest.approx((np.log10(2000), np.log10(20000)))
    assert [text for _, text in window.large._bar.axis._tickLevels[0]] == ["2000", "5000", "10000", "20000"]
    window.show_view(PROFILE)
    assert window.profile.getPlotItem().ctrl.logYCheck.isChecked()


def test_the_ratio_of_two_isotopes(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.look_row.kind.setCurrentText(RATIO)
    assert window.look_row.below == "88Sr" and window._name.text() == "²⁷Al / ⁸⁸Sr"
    assert np.allclose(window.shown().layers[0].values, 5, rtol=1e-3) and window.facts.told["Mean"].text() == "5"
    window.look_row.other.setCurrentIndex(0)
    window.show_isotope("88Sr")
    assert window._name.text() == "⁸⁸Sr / ²⁷Al" and window.facts.told["Mean"].text() == "0.2"


def test_a_mix_of_isotopes(window, tmp_path, monkeypatch):
    window.add_runs([str(write_image(tmp_path, counts=(200, 40, 20)))])
    window.look_row.kind.setCurrentText(MIX)
    assert window.chosen == ["27Al", "88Sr", "197Au"] and window._name.text() == "Mix of 3"
    assert window.look_row.mix.colors == dict(zip(window.chosen, COLORS))
    assert window.large._bar.scene() is None and (window.large._image.image[0, 0] > 240).all()
    assert window.facts.told["Mean"].text() == "–" and not window.facts.top.isEnabled()
    QTest.mouseClick(window._small["27Al"], Qt.MouseButton.LeftButton)
    assert window.chosen == ["88Sr", "197Au"] and window.look_row.mix.colors == {"88Sr": COLORS[1], "197Au": COLORS[2]}
    QTest.mouseClick(window._small["27Al"], Qt.MouseButton.LeftButton)
    assert window.look_row.mix.colors["27Al"] == COLORS[0]
    monkeypatch.setattr(mix, "pick_color_hex", lambda *_: "#ffffff")
    window.look_row.mix.buttons["88Sr"].click()
    assert window.shown().layers[0].color == "#ffffff"
    window.copy()
    panel, = copied_images()
    assert [layer["color"] for layer in panel["image"]["layers"]] == ["#ffffff", COLORS[2], COLORS[0]]
    window.look_row.kind.setCurrentIndex(0)
    assert window.large._bar.scene() is not None and window._name.text() == "⁸⁸Sr"


def test_the_region_tells_its_mean_and_the_profile_takes_it(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, lines=6))])
    assert window.large.region is None and window.facts.in_region.text() == ""
    window.facts.region.setChecked(True)
    rows, columns = window.large.region
    assert (rows.stop - rows.start, columns.stop - columns.start) == (3, 4)
    assert window.facts.in_region.text().splitlines()[0].startswith("3 × 4 pixels")
    assert window.facts.in_region.text().splitlines()[1].startswith("²⁷Al: 20,000 ± ")
    window.large._region.setPos((11, 0))
    window.large._region.setSize((22, 12))
    assert window.large.region == (slice(0, 2), slice(2, 6))
    assert (window.large._region.pos().x(), window.large._region.size().x()) == (10, 20)
    window.show_isotope("88Sr", besides=True)
    window.show_view(PROFILE)
    curves = window.profile.listDataItems()
    assert [curve.name() for curve in curves] == ["²⁷Al", "⁸⁸Sr"]
    assert np.allclose(curves[0].getOriginalDataset()[0], [12.5, 17.5, 22.5, 27.5])
    assert np.allclose(curves[1].getOriginalDataset()[1], 4000, rtol=1e-3)
    window.facts.region.setChecked(False)
    assert window.large.region is None and len(window.profile.listDataItems()[0].getOriginalDataset()[0]) == 10


# ── The shots ──────────────────────────────────────────────────────────


FAST = {"together": 10, "delay": 0.013, "single": 0.004, "transit": 5.0, "lines": 3}
"""Spectra of 1 ms: the signal of a shot begins after 13 ms and lasts 4 ms, but the file says 5 ms."""


def test_the_shots_are_shown_and_the_delay_is_measured(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, **FAST))])
    window.show_view(SHOTS)
    shots = window.shots
    assert [shots.line.itemText(row) for row in range(3)] == ["Image 1", "Image 2", "Image 3"]
    assert [curve.name() for curve in shots.trace.listDataItems()] == ["²⁷Al"]
    assert len(shots.marks.times) == 50 and np.allclose(shots.marks.times, shots.signal.shots + 0.005)
    assert shots.measured == pytest.approx(0.013, abs=0.0007)
    assert shots.told["Signal begins after"].text().startswith(("12.", "13.")) and shots.told["Left at the next shot"].text() == "1 %"
    assert not shots.use_button.isHidden() and shots.begins.value() == pytest.approx(5)
    shots.use_button.click()
    assert window.delay == shots.measured and shots.use_button.isHidden()
    assert np.allclose(shots.marks.times, shots.signal.shots + window.delay)
    assert window.facts.delay.value() == pytest.approx(13, abs=0.7)


def test_the_dashed_line_sets_the_delay(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, **FAST))])
    window.show_view(SHOTS)
    window.shots.begins.setValue(12.0)
    window.shots.begins.sigPositionChangeFinished.emit(window.shots.begins)
    assert window.delay == pytest.approx(0.012) and window.shots.begins.value() == pytest.approx(12)


def test_some_shots_or_the_whole_line(window, tmp_path):
    window.add_runs([str(write_image(tmp_path, **FAST))])
    window.show_view(SHOTS)
    QApplication.processEvents()
    assert 10 <= len(window.shots.marks.in_view()) <= 14
    window.shots.show_whole()
    first, last = window.shots.in_view()
    assert first == 0 and last == len(window.shots.signal.counts)


def test_another_line_and_another_isotope(window, tmp_path, monkeypatch):
    window.add_runs([str(write_image(tmp_path, **FAST))])
    read = []
    monkeypatch.setattr(window_module, "read_line", lambda line, now=window_module.read_line: read.append(line.name) or now(line))
    window.show_view(SHOTS)
    window.show_isotope("88Sr", besides=True)
    assert read == ["Image 1"] and len(window.shots.trace.listDataItems()) == 2
    window.shots.line.setCurrentIndex(2)
    window.shots.line.activated.emit(2)
    assert read == ["Image 1", "Image 3"]
    window.show_view(IMAGE)
    assert window.shots.signal is None and window._read is None


def test_long_spectra_show_no_single_shots(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.show_view(SHOTS)
    assert window.shots.mean.isHidden() and not window.shots._too_long.isHidden()
    assert "10 ms" in window.shots._too_long.text() and "20 ms" in window.shots._too_long.text()


def test_the_shots_are_copied_and_saved_as_they_are_seen(window, tmp_path, monkeypatch):
    window.add_runs([str(write_image(tmp_path, **FAST))])
    window.show_view(SHOTS)
    window.copy()
    panel, = copied_images()
    seen = len(window.shots.marks.in_view())
    assert panel["kind"] == "spectrum" and list(panel["spectra"]) == ["27Al"] and len(panel["vlines"].split(",")) == seen
    saved = []
    monkeypatch.setattr(share, "export_figure", lambda draw, parent, name, table=None: saved.append((draw(), table)))
    window.save()
    (_, table), = saved
    assert list(table.columns) == ["Time (s)", "Shot", "27Al (counts/s)"]
    assert table["Shot"].iloc[-1] - table["Shot"].iloc[0] in (seen - 1, seen)


def test_shots_that_cannot_be_read_are_told(window, tmp_path, told, monkeypatch):
    window.add_runs([str(write_image(tmp_path, **FAST))])

    def broken(_line):
        raise OSError("gone")

    monkeypatch.setattr(window_module, "read_line", broken)
    window.show_view(SHOTS)
    assert told == ["Image 1: gone"] and window.shots.signal is None


# ── Other places ───────────────────────────────────────────────────────


def test_what_is_chosen_is_copied_with_its_numbers_and_as_a_picture(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.show_isotope("88Sr", besides=True)
    window.copy()
    panels = copied_images()
    assert [panel["title"] for panel in panels] == ["27Al", "88Sr"] and panels[0]["c_max"] == "20000"
    assert np.allclose(unpack(panels[1]["image"]["layers"][0]["values"]), window.values_of("88Sr"))
    assert (panels[0]["image"]["width"], panels[0]["image"]["height"]) == (50, 20)
    assert QApplication.clipboard().image().width() == 8 * 300
    window.show_view(PROFILE)
    window.copy()
    curves, = copied_images()
    assert curves["kind"] == "spectrum" and list(curves["spectra"]) == ["27Al", "88Sr"]
    QApplication.clipboard().setText("other")
    assert copied_images() == []


def test_the_figure_builder_opens_without_a_sample_and_takes_more(window, tmp_path):
    window.add_runs([str(write_image(tmp_path))])
    window.open_in_figure_builder()
    builder = window.builder
    builder._render()
    assert [panel["title"] for panel in builder.spec["panels"]] == ["27Al"] and builder.last_report.errors == {}
    window.show_isotope("88Sr")
    window.open_in_figure_builder()
    builder._render()
    assert window.builder is builder and builder.last_report.errors == {}
    first, second = (panel["rect"] for panel in builder.spec["panels"])
    assert first[1] + first[3] <= second[1] + 1e-6


def test_the_images_and_their_numbers_are_saved(window, tmp_path, monkeypatch):
    window.add_runs([str(write_image(tmp_path, lines=2))])
    window.show_isotope("88Sr", besides=True)
    saved = []
    monkeypatch.setattr(share, "export_figure", lambda draw, parent, name, table=None: saved.append((draw(), name, table)))
    window.save()
    (figure, name, table), = saved
    assert name == "Image 27Al 88Sr" and len(figure.axes) >= 2
    assert list(table.columns[:5]) == ["Isotope", "Unit", "Line", "y (µm)", "2.5 µm"] and table.shape == (4, 14)
    assert list(table["Isotope"]) == ["27Al", "27Al", "88Sr", "88Sr"] and list(table["y (µm)"]) == [0, 5, 0, 5]
    assert np.allclose(table.iloc[0, 4:].astype(float), 20000, rtol=1e-3)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_it_follows_the_theme(window, tmp_path, mode):
    window.add_runs([str(write_image(tmp_path, lines=3))])
    theme.set_theme("dark" if mode == "light" else "light")
    theme.set_theme(mode)
    shown = window.grab().toImage()
    assert (shown.pixelColor(5, 5).lightness() < 100) == (mode == "dark")


def test_nothing_is_left_of_a_window_that_is_gone(tmp_path):
    window = LaserWindow()
    window.add_runs([str(write_image(tmp_path))])
    image = weakref.ref(window.image)
    release_window(window)
    del window
    for _ in range(3):
        QApplication.sendPostedEvents(None, 52)
        QApplication.processEvents()
        gc.collect()
    assert image() is None
    units.set(replace(units.current, number_format="scientific"))
    theme.set_theme("dark")


# ── The sidebar ────────────────────────────────────────────────────────


@pytest.fixture
def new_window():
    """Makes main windows that are on screen."""
    from ui.main_window import MainWindow
    windows = []

    def make():
        windows.append(MainWindow())
        windows[-1].show()
        QApplication.processEvents()
        return windows[-1]

    yield make
    for window in windows:
        window.unsaved_changes = False
        window.close()


def test_its_part_of_the_sidebar_is_hidden_until_the_keys_are_pressed(new_window, settings):
    first, second = new_window(), new_window()
    assert not first.sidebar.laser.isVisible() and not second.sidebar.laser.isVisible()
    second.activateWindow()
    QTest.keyClick(second, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert first.sidebar.laser.isVisible() and second.sidebar.laser.isVisible()
    assert new_window().sidebar.laser.isVisible()
    entry.show_or_hide(first)
    assert not second.sidebar.laser.isVisible() and not new_window().sidebar.laser.isVisible()


def test_its_button_opens_one_window_that_keeps_its_images(new_window, tmp_path):
    main = new_window()
    entry.show_or_hide(main)
    main.sidebar.buttons["Laser Images"].click()
    opened = main.laser_window
    opened.add_runs([str(write_image(tmp_path, lines=1))])
    opened.close()
    main.sidebar.buttons["Laser Images"].click()
    assert main.findChildren(LaserWindow) == [opened] and opened.isVisible() and opened.image is not None
    main.unsaved_changes = False
    main.close()
    assert main.laser_window is None
