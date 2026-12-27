"""The mass fraction calculator: what it shows, what it changes, and what a project keeps."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QPushButton

from save_export.fast_project_io import save_project_v2
from tools.mass_fraction_calculator import MassFractionCalculator
from tools.mass_fraction_table_model import MassFractionColumn as Column
from tools.mass_fraction_utils.compound import Compound

pytestmark = pytest.mark.usefixtures("no_errors")

TIO2 = 47.867 / (47.867 + 2 * 15.999)


@pytest.fixture
def window(project_window):
    return project_window


def calculator(window):
    dialog = MassFractionCalculator(window)
    dialog.mass_fractions_updated.connect(window.handle_mass_fractions_updated)
    return dialog


def row_of(dialog, element):
    return next(number for number, row in enumerate(dialog.model.rows) if row.element == element)


def shown(dialog, element, column):
    return dialog.model.index(row_of(dialog, element), column).data()


def give(dialog, element, formula, density):
    dialog.model.set_compound(row_of(dialog, element), Compound(formula=formula, density=density))


def test_all_samples_get_the_compound(window):
    dialog = calculator(window)
    assert shown(dialog, "Ti", Column.FORMULA) == "Ti" and "all samples" in dialog.note.text()
    give(dialog, "Ti", "TiO2", 4.23)
    assert float(shown(dialog, "Ti", Column.MASS_FRACTION)) == pytest.approx(TIO2, abs=1e-3)
    dialog.apply_button.click()
    service = window.mass_fraction_service
    for sample in window.samples.names():
        assert service.get_mass_fraction("Ti", sample) == pytest.approx(TIO2, abs=1e-3)
        assert service.get_element_density("Ti", sample) == 4.23
    assert not service.sample_mass_fractions


def test_all_samples_means_all_samples(window):
    """A sample that had its own compound kept it."""
    first, second = window.samples.names()
    dialog = calculator(window)
    dialog.samples.choose([second])
    give(dialog, "Ti", "TiC", 4.9)
    dialog.apply_button.click()
    assert window.mass_fraction_service.get_mass_fraction("Ti", first) == 1.0
    dialog = calculator(window)
    assert "different" in shown(dialog, "Ti", Column.REMARK)
    give(dialog, "Ti", "TiO2", 4.23)
    dialog.apply_button.click()
    for sample in (first, second):
        assert window.mass_fraction_service.get_element_density("Ti", sample) == 4.23


def test_what_differs_and_is_not_touched_stays(window):
    first, second = window.samples.names()
    dialog = calculator(window)
    dialog.samples.choose([second])
    give(dialog, "Ti", "TiC", 4.9)
    dialog.apply_button.click()
    dialog = calculator(window)
    give(dialog, "Fe", "Fe2O3", 5.24)
    dialog.apply_button.click()
    service = window.mass_fraction_service
    assert service.get_formula("Ti", second) == "TiC" and service.get_formula("Ti", first) == "Ti"
    assert service.get_formula("Fe", first) == service.get_formula("Fe", second) == "Fe2O3"


def test_the_window_shows_what_a_project_has(window, tmp_path):
    """It showed pure elements for every project that was opened, and Apply then used them."""
    dialog = calculator(window)
    give(dialog, "Ti", "TiO2", 4.23)
    dialog.apply_button.click()
    project = str(tmp_path / "p.itproj")
    assert save_project_v2(project, window) and window.project_manager.load_project(project)
    dialog = calculator(window)
    assert (shown(dialog, "Ti", Column.FORMULA), shown(dialog, "Ti", Column.COMPOUND_DENSITY)) == ("TiO2", "4.23")
    assert not dialog._touched


def test_a_project_without_the_formulas(window):
    """One of an older version: the values stay when another element is changed."""
    service = window.mass_fraction_service
    service.set_element_infos({"Ti": 0.6, "Fe": 1.0}, {"Ti": 4.2}, {"Ti": 79.9})
    dialog = calculator(window)
    assert shown(dialog, "Ti", Column.FORMULA) == "" and shown(dialog, "Ti", Column.MASS_FRACTION) == "0.6000"
    assert "not known" in shown(dialog, "Ti", Column.REMARK) and dialog.apply_button.isEnabled()
    give(dialog, "Fe", "Fe2O3", 5.24)
    dialog.apply_button.click()
    assert service.get_mass_fraction("Ti") == 0.6 and service.get_element_density("Ti") == 4.2


def test_a_formula_that_cannot_be_used(window):
    """Its mass fraction was 1 without a word."""
    dialog = calculator(window)
    give(dialog, "Ti", "Fe2O3", 5.24)
    assert "no Ti" in shown(dialog, "Ti", Column.REMARK) and not dialog.apply_button.isEnabled()
    give(dialog, "Ti", "TiXx2", 0)
    assert "Xx" in shown(dialog, "Ti", Column.REMARK) and not dialog.apply_button.isEnabled()
    dialog.reset_button.click()
    assert dialog.apply_button.isEnabled() and shown(dialog, "Ti", Column.FORMULA) == "Ti"


def test_a_density_that_is_not_known_any_more(window):
    """The old one was used with the new compound."""
    service, sample = window.mass_fraction_service, window.samples.names()[0]
    service.set_sample_infos({"Ti": 0.6}, {"Ti": 4.2}, {"Ti": 79.9}, [sample], {"Ti": "TiO2"})
    service.set_sample_infos({"Ti": 0.8}, {}, {"Ti": 59.9}, [sample], {"Ti": "TiC"})
    assert service.get_element_density("Ti", sample) == window.periodic_table_info.get_density_by_element("Ti")


def test_typing_in_the_table(window):
    dialog = calculator(window)
    index = dialog.model.index(row_of(dialog, "Ti"), Column.FORMULA)
    editor = dialog.table_widget.itemDelegateForColumn(Column.FORMULA).createEditor(dialog, None, index)
    editor.setText("TiO2")
    assert shown(dialog, "Ti", Column.FORMULA) == "TiO2" and dialog._touched
    dialog.model.setData(dialog.model.index(row_of(dialog, "Ti"), Column.COMPOUND_DENSITY), "4.1")
    assert dialog.model.export_values()["densities"]["Ti"] == 4.1
    assert not dialog.model.setData(dialog.model.index(0, Column.COMPOUND_DENSITY), "-1")


def test_drawing_the_table_makes_no_widgets(window):
    """Every drawing left a hidden button for each row behind."""
    dialog = calculator(window)
    dialog.show()
    before = len(dialog.findChildren(QPushButton))
    for _ in range(3):
        dialog.table_widget.viewport().repaint()
    assert len(dialog.findChildren(QPushButton)) == before
    dialog.close()
