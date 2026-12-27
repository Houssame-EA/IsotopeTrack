"""Isotopes that are deselected and selected again, and reopened projects.

A deselected isotope's data stays in memory for the session, so selecting
it again never needs the raw data, and saving the project keeps it in the
project's reserve. Reopening a project marks every saved isotope of an
element in the periodic table, not only the last one.
"""

import zipfile
from types import SimpleNamespace

import numpy as np

from app.isotopes import add_from_memory
from core.model import Isotope, MassRules
from core.model.sample import SampleStore
from save_export.isotope_reserve import (
    SOURCE_SESSION, read_reserve_channels, write_sample_reserve,
)


class NoSource:
    """An open project without a reserve for the sample."""

    def masses_for(self, sample_name, folder_path):
        return []


def test_saving_keeps_isotopes_deselected_in_the_session(tmp_path):
    """Deselected channels are written to the reserve; selected ones are not."""
    path = tmp_path / "p.itproj"
    kept = {47.94795: np.arange(5.0), 48.94787: np.arange(5.0) * 2}
    with zipfile.ZipFile(path, "w") as zf:
        written, origin = write_sample_reserve(zf, "S", [46.95177, 48.94787], "/nowhere",
                                               NoSource(), kept=kept)
    assert written == [47.94795] and origin == SOURCE_SESSION
    back = read_reserve_channels(path, "S", written)
    assert np.array_equal(back[47.94795], np.arange(5.0))


def fake_window(session_reserve):
    """The parts of the main window that add isotopes back."""
    store = SampleStore()
    sample = store.ensure("S")
    sample.info.source = "/Volumes/gone/S"
    sample.signals.channels = {"47Ti": np.ones(3)}
    sample.signals.session_reserve = session_reserve
    return SimpleNamespace(samples=store, isotopes=[], mass_rules=MassRules()), sample.signals


def test_reselected_isotope_comes_back_without_the_raw_data():
    """An isotope deselected earlier is taken back from memory, not from the drive."""
    signal = np.arange(4.0)
    win, signals = fake_window({"48Ti": signal})
    assert add_from_memory(win, [Isotope(47.94795, "Ti")]) == {}
    assert signals.channels["48Ti"] is signal
    assert signals.session_reserve == {}


def test_a_never_loaded_isotope_still_asks_for_the_raw_data():
    """An isotope that was never in memory still has to be read from the run."""
    win, _ = fake_window({})
    titanium = Isotope(49.94479, "Ti")
    assert add_from_memory(win, [titanium]) == {"S": [titanium]}


def test_reopened_project_marks_every_isotope_of_an_element():
    """Three saved Ti isotopes are all selected again in the periodic table."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.isotope_chooser import IsotopeChooser
    from widget.periodic_table_widget import PeriodicTableWidget
    table = PeriodicTableWidget()
    ti = next(e for e in table.get_elements() if e["symbol"] == "Ti")
    masses = [iso["mass"] for iso in ti["isotopes"] if isinstance(iso, dict)]
    table.update_available_masses(list(masses))

    class Window:
        selected_isotopes = {"Ti": masses[1:4]}

    win = Window()
    chooser = IsotopeChooser(win)
    chooser.table = table
    chooser.mark_selection()
    chosen = sorted(m for _s, m in table.buttons["Ti"].isotope_display.selected_isotopes)
    assert chosen == sorted(masses[1:4])


def test_resaving_carries_the_stored_reserve_over_unchanged(tmp_path):
    """A second save copies the stored channels as they are, still compressed."""
    import json

    from save_export.isotope_reserve import SOURCE_PROJECT, ReserveSource, entry_name

    first, second = tmp_path / "first.itproj", tmp_path / "second.itproj"
    rng = np.random.default_rng(0)
    kept = {47.94795: rng.poisson(2.0, 10_000).astype(float),
            49.94479: rng.poisson(5.0, 10_000).astype(float)}
    with zipfile.ZipFile(first, "w") as zf:
        written, _ = write_sample_reserve(zf, "S", [48.94787], "/data/S", NoSource(), kept=kept)
        zf.writestr("manifest.json", json.dumps({"reserve": {"S": written},
                                                 "reserve_sources": {"S": "/data/S"}}))

    source = ReserveSource(first)
    try:
        with zipfile.ZipFile(second, "w") as zf:
            again, origin = write_sample_reserve(zf, "S", [48.94787], "/data/S", source)
    finally:
        source.close()

    assert origin == SOURCE_PROJECT and sorted(again) == sorted(written)
    back = read_reserve_channels(second, "S", again)
    for mass, signal in kept.items():
        assert np.array_equal(back[mass], signal)
    with zipfile.ZipFile(first) as a, zipfile.ZipFile(second) as b:
        assert b.testzip() is None
        for mass in written:
            ia, ib = a.getinfo(entry_name("S", mass)), b.getinfo(entry_name("S", mass))
            assert (ia.CRC, ia.compress_size, ia.compress_type) == (ib.CRC, ib.compress_size, ib.compress_type)
