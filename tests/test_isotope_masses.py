"""Which measured mass each isotope takes: the rules, reading again, projects, and the window."""
from __future__ import annotations

import shutil
from types import SimpleNamespace

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QMessageBox

from app import isotope_masses
from core.model import Isotope, MassRules
from core.model.masses import NOT_MEASURED
from core.model.plasma_ions import ion_at
from save_export.fast_project_io import save_project_v2
from ui import importing
from ui.dialogs import isotope_masses as masses_window
from ui.dialogs import open_data

MASSES = (18.9984, 19.0178, 26.9200, 47.9474, 47.9520, 55.9344)
FE, TI, FLUORINE = {"Fe": [55.93494]}, {"Ti": [47.94795]}, {"F": [18.998403]}
OTHER_TI = MassRules(chosen={"48Ti": 47.9520})


def row_of(name, masses=MASSES):
    return next(row for row in isotope_masses.rows(masses) if row.isotope.name == name)


def test_the_closest_mass_unless_another_is_chosen():
    rules = MassRules()
    assert rules.measured("48Ti", 47.94795, MASSES) == 47.9474
    assert rules.measured("27Al", 26.98154, MASSES) == 26.9200
    assert MassRules(0.05).measured("27Al", 26.98154, MASSES) is None
    assert OTHER_TI.measured("48Ti", 47.94795, MASSES) == 47.9520
    assert OTHER_TI.measured("48Ti", 47.94795, (47.9535,)) == 47.9535
    assert OTHER_TI.measured("48Ti", 47.94795, (47.9,)) is None
    assert MassRules(chosen={"48Ti": NOT_MEASURED}).measured("48Ti", 47.94795, MASSES) is None
    assert rules.measured("48Ti", 47.94795, None) is None and rules.measured("48Ti", 47.94795, ()) is None


def test_the_rules_in_a_project():
    """Nothing is written for the default, so that a project stays as it was."""
    assert MassRules().to_project() is None and MassRules.from_project(None) == MassRules()
    for rules in (OTHER_TI, MassRules(0.02), MassRules(chosen={"19F": NOT_MEASURED})):
        assert MassRules.from_project(rules.to_project()) == rules


def test_the_rows():
    names = [row.isotope.name for row in isotope_masses.rows(MASSES)]
    assert names[:1] == ["19F"] and {"48Ti", "48Ca", "56Fe", "27Al"} <= set(names)
    assert row_of("48Ti").near == (47.9474, 47.9520)
    assert [row.isotope.name for row in isotope_masses.rows(None)] == []
    assert row_of("56Fe", (55.9344, 55.9345, 55.9346)).near == (55.9344,)


def test_what_is_said_about_an_isotope():
    rules = MassRules()
    assert isotope_masses.about(row_of("48Ti"), rules) == ("", "")
    assert isotope_masses.about(row_of("48Ti"), rules, ["⁴⁸Ca"]) == ("same signal as ⁴⁸Ca", "")
    assert isotope_masses.about(row_of("27Al"), rules) == ("far away", "check")
    assert isotope_masses.about(row_of("27Al"), MassRules(0.05))[1] == "none"
    assert isotope_masses.about(row_of("19F", (19.0178,)), rules) == ("far away, can be H₃O⁺", "check")
    assert isotope_masses.about(row_of("48Ti"), OTHER_TI) == ("changed by you", "changed")
    assert isotope_masses.about(row_of("48Ti"), MassRules(chosen={"48Ti": None}))[0].startswith("no signal")
    assert ion_at(19.0178) == "H₃O⁺" and ion_at(18.9984) is None


def test_choosing_what_is_suggested_is_no_choice():
    row = row_of("48Ti")
    rules = isotope_masses.with_choice(MassRules(), row, 47.9520)
    assert rules == OTHER_TI
    assert isotope_masses.with_choice(rules, row, 47.9474) == MassRules()
    assert isotope_masses.with_choice(rules, row, None).chosen == {"48Ti": None}


@pytest.fixture
def runs(tmp_path):
    return [write_run(tmp_path, name, every=60, seed=seed, masses=MASSES) for seed, name in enumerate("AB")]


@pytest.fixture
def window(runs, monkeypatch):
    """Two samples with iron and titanium that are detected. A message box fails the test."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[1:])))
    win = MainWindow()
    win.show()
    app.processEvents()
    win.import_samples(runs)
    win.handle_isotopes_selected(FE | TI)
    win.isotope_chooser.table.hide()
    win.detect_particles()
    yield win
    win.unsaved_changes = False
    win.close()


def signals(window):
    return {sample: dict(channels) for sample, channels in window.data_by_sample.items()}


def same(first, second):
    return first.keys() == second.keys() and all(
        first[sample].keys() == second[sample].keys()
        and all(np.array_equal(signal, second[sample][name]) for name, signal in first[sample].items())
        for sample in first)


def peaks(window):
    return sum(len(found or ()) for sample in window.sample_detected_peaks.values() for found in sample.values())


def test_another_mass_is_read_and_everything_detected_is_gone(window):
    before = signals(window)
    assert peaks(window) > 40 and len(window.sample_particle_data["A"])
    assert importing.change_masses(window, OTHER_TI)
    after = signals(window)
    assert all(after[sample]["56Fe"] is before[sample]["56Fe"] for sample in "AB")
    assert not any(np.array_equal(after[sample]["48Ti"], before[sample]["48Ti"]) for sample in "AB")
    assert not peaks(window) and not any(len(window.sample_particle_data.get(sample) or ()) for sample in "AB")
    assert window.unsaved_changes and not window.progress_bar.isVisible()
    window.detect_particles()
    assert peaks(window) > 40
    assert importing.change_masses(window, MassRules())
    assert same(signals(window), before) and not peaks(window)


def test_nothing_is_cleared_when_no_chosen_isotope_changes(window):
    before, found = signals(window), peaks(window)
    rules = MassRules(chosen={"19F": 19.0178})
    assert importing.change_masses(window, rules)
    assert window.mass_rules == rules and peaks(window) == found
    assert all(window.data_by_sample[s][name] is signal for s in before for name, signal in before[s].items())
    window.handle_isotopes_selected(FE | TI | FLUORINE)
    other = signals(window)["A"]["19F"]
    importing.change_masses(window, MassRules())
    assert not np.array_equal(signals(window)["A"]["19F"], other)


def test_no_signal(window):
    assert importing.change_masses(window, MassRules(chosen={"48Ti": None}))
    assert [sorted(channels) for channels in signals(window).values()] == [["56Fe"], ["56Fe"]]
    window.sample_table.open("B")
    window.detect_particles()
    assert importing.change_masses(window, MassRules())
    assert sorted(signals(window)["B"]) == ["48Ti", "56Fe"]


def test_giving_up_changes_nothing(window, runs, monkeypatch):
    before, found = signals(window), peaks(window)
    for run in runs:
        shutil.move(run, run + " gone")
    monkeypatch.setattr(open_data, "ask_to_reconnect", lambda *a: None)
    assert not importing.change_masses(window, OTHER_TI)
    assert window.mass_rules == MassRules() and peaks(window) == found
    assert all(window.data_by_sample[s][name] is signal for s in before for name, signal in before[s].items())


@pytest.mark.parametrize("away", ["moved", "unknown"])
def test_nothing_is_lost_when_the_runs_are_not_here(window, runs, monkeypatch, away):
    """The old signal was dropped before it was known that the new one cannot be read."""
    before, found, told = signals(window), peaks(window), []
    monkeypatch.setattr(open_data, "ask_to_reconnect", lambda *_: "skip")
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[2]))
    for run in runs[1:]:
        shutil.rmtree(run)
    if away == "unknown":
        window.samples[window.samples.names()[1]].info.source = None
    assert not importing.change_masses(window, OTHER_TI)
    assert same(signals(window), before) and peaks(window) == found and window.mass_rules == MassRules()
    assert "48Ti" in told[0] and window.samples.names()[1] in told[0] and window.samples.names()[0] not in told[0]


@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("rules", [OTHER_TI, MassRules(chosen={"48Ti": NOT_MEASURED})])
def test_going_back_needs_no_run(window, runs, tmp_path, rules, saved):
    before = signals(window)
    assert importing.change_masses(window, rules)
    changed = signals(window)
    for run in runs:
        shutil.rmtree(run)
    if saved:
        for number in (1, 2):
            path = tmp_path / f"p{number}.itproj"
            assert save_project_v2(str(path), window)
            assert window.project_manager.load_project(str(path))
        assert same(signals(window), changed) and window.mass_rules == rules
    assert importing.change_masses(window, MassRules())
    assert same(signals(window), before)
    assert importing.change_masses(window, rules)
    assert same(signals(window), changed)


def test_an_error_changes_nothing(window, monkeypatch):
    told, before, found = [], signals(window), peaks(window)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: told.append(a[2]))
    monkeypatch.setattr(importing, "_load_isotopes", lambda *a: 1 / 0)
    assert not importing.change_masses(window, OTHER_TI)
    assert len(told) == 1 and "division by zero" in told[0]
    assert window.mass_rules == MassRules() and peaks(window) == found and same(signals(window), before)


def test_an_isobaric_correction_is_taken_back(window):
    """It was made with the signals until now."""
    measured = signals(window)
    window._isobaric_raw_backup["A"] = {"48Ti": measured["A"]["48Ti"], "56Fe": measured["A"]["56Fe"]}
    for name in ("48Ti", "56Fe"):
        window.data_by_sample["A"][name] = measured["A"][name] * 0.5
    assert window.isobaric_corrector.applied
    importing.change_masses(window, OTHER_TI)
    assert not window.isobaric_corrector.applied
    assert np.array_equal(window.data_by_sample["A"]["56Fe"], measured["A"]["56Fe"])
    assert not np.array_equal(window.data_by_sample["A"]["48Ti"], measured["A"]["48Ti"])


def test_the_undo_steps_are_forgotten(window):
    """An earlier step would say that the new signals are detected already."""
    steps = window._undo_manager
    steps.stop()
    steps._maybe_record()
    importing.change_masses(window, OTHER_TI)
    steps._maybe_record()
    assert not steps.can_undo()


def test_a_project_keeps_the_masses(window, runs, tmp_path):
    """The other peak near a chosen isotope was lost when a project was saved a second time."""
    first = signals(window)
    importing.change_masses(window, OTHER_TI)
    other, project = signals(window), str(tmp_path / "p.itproj")
    for _ in range(2):
        assert save_project_v2(project, window)
        assert window.project_manager.load_project(project)
        assert window.mass_rules == OTHER_TI and same(signals(window), other)
    for run in runs:
        shutil.move(run, run + " gone")
    assert importing.change_masses(window, MassRules())
    assert same(signals(window), first)
    window.reset_data_structures()
    assert window.mass_rules == MassRules()


def test_the_window(window, monkeypatch):
    dialog = masses_window.IsotopeMassesDialog(window)
    assert dialog.which.currentText() == "Chosen isotopes (2)" and dialog._shown.rowCount() == 2
    assert not dialog.apply_button.isEnabled() and dialog.note.isHidden()
    dialog.which.setCurrentIndex(1)
    assert [dialog._shown.index(place, 0).data() for place in range(dialog._shown.rowCount())] == ["²⁷Al"]
    dialog.which.setCurrentIndex(3)
    dialog.search.setText("ti")
    assert dialog._shown.rowCount() == 1 and dialog._shown.index(0, 4).data() == "47.9474"
    dialog._choose(row_of("48Ti"), 47.9520)
    assert dialog._shown.index(0, 4).data() == "47.9520   +4.1 mu"
    assert dialog._shown.index(0, 5).data() == "changed by you"
    assert dialog.rules == OTHER_TI and dialog.apply_button.isEnabled()
    assert "⁴⁸Ti" in dialog.note.text() and "removes all detected particles" in dialog.note.text()
    dialog.reset_button.click()
    assert dialog.rules == MassRules() and not dialog.apply_button.isEnabled()
    dialog.largest.setValue(0.05)
    assert "No chosen isotope" in dialog.note.text() and window.mass_rules == MassRules()
    dialog.search.setText("nothing like this")
    assert dialog.table.isHidden() and not dialog._empty.isHidden()
    dialog.deleteLater()


def test_apply_from_the_periodic_table(window, monkeypatch):
    """The button is only in the periodic table of the main window."""
    before = signals(window)
    table = window.isotope_chooser.prepare()
    assert [button.text() for button in table._toolbar_buttons].count("Masses…") == 1
    window.isotope_chooser.prepare()
    assert [button.text() for button in table._toolbar_buttons].count("Masses…") == 1

    def choose(dialog):
        dialog._choose(row_of("48Ti"), 47.9520)
        return dialog.DialogCode.Accepted

    monkeypatch.setattr(masses_window.IsotopeMassesDialog, "exec", choose)
    next(button for button in table._toolbar_buttons if button.text() == "Masses…").click()
    assert window.mass_rules == OTHER_TI and not same(signals(window), before)


def test_the_periodic_table_offers_what_has_a_signal(window):
    table = window.isotope_chooser.prepare()
    assert table._measured("Al", window.all_masses)
    importing.change_masses(window, MassRules(0.05))
    assert table.mass_rules == MassRules(0.05) and not table._measured("Al", window.all_masses)
    assert table._measured("Ti", window.all_masses)


def test_the_standards_take_the_same_masses():
    """A sensitivity from another peak than that of the samples would be wrong."""
    from core.calibration.standards import Standard
    standard = Standard("S", np.array(MASSES), np.ones((3, len(MASSES))), {})
    assert standard.measured_mass(Isotope.named("48Ti")) == 47.9474
    standard.rules = OTHER_TI
    assert standard.measured_mass(Isotope.named("48Ti")) == 47.9520


def test_the_rules_of_a_calibration_window():
    from calibration_methods.te_runs import mass_rules_of
    top = SimpleNamespace(mass_rules=OTHER_TI, parentWidget=lambda: None)
    inner = SimpleNamespace(parentWidget=lambda: SimpleNamespace(parentWidget=lambda: top))
    assert mass_rules_of(inner) == OTHER_TI
    assert mass_rules_of(SimpleNamespace(parentWidget=lambda: None)) == MassRules()
