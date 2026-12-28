"""What can be chosen in the periodic table, and what a click on an element chooses."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.model.elements import element_data, is_natural
from ui.isotope_chooser import mark_isotopes

RADIOACTIVE = {"Tc", "Pm", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Pa", "Np", "Pu", "Am"}


@pytest.fixture
def table():
    """A periodic table for a run in which every mass from 20 to 250 was measured."""
    QApplication.instance() or QApplication([])
    from widget.periodic_table_widget import PeriodicTableWidget
    table = PeriodicTableWidget()
    table.update_available_masses(list(np.arange(20.0, 251.0)))
    yield table
    table.close()


def first_mass(symbol):
    return next(element for element in element_data() if element["symbol"] == symbol)["isotopes"][0]["mass"]


def click(table, symbol):
    QTest.mouseClick(table.buttons[symbol], Qt.MouseButton.LeftButton)
    return sorted(mass for _symbol, mass in table.buttons[symbol].isotope_display.selected_isotopes)


def test_which_elements_are_left_in_nature():
    gone = {element["symbol"] for element in element_data() if not is_natural(element["symbol"])}
    assert RADIOACTIVE <= gone and not gone & {"Bi", "Th", "U", "Nd", "Sm", "Ru", "Mo"}
    assert len(gone) == 118 - 83 and not is_natural("Xx")


def test_an_element_that_is_gone_cannot_be_chosen(table):
    """Promethium took the signal of neodymium, and polonium that of bismuth."""
    assert [symbol for symbol in RADIOACTIVE if table.buttons[symbol].isEnabled()] == []
    assert "Radioactive" in table.buttons["Pm"].toolTip()
    assert click(table, "Pm") == [] and table.buttons["Nd"].isEnabled() and table.buttons["U"].isEnabled()
    count, missing = table.update_selection({symbol: [first_mass(symbol)] for symbol in ("Pm", "Nd")})
    assert (count, missing) == (1, ["Pm"])


def test_an_old_project_with_such_an_element_can_be_cleaned(table):
    """It is shown as chosen, and one click takes it away."""
    mark_isotopes(table, {symbol: [first_mass(symbol)] for symbol in ("Po", "Bi")})
    table.update_available_masses(table.all_masses)
    masses = [mass for _symbol, mass in table.buttons["Po"].isotope_display.selected_isotopes]
    assert masses and table.buttons["Po"].isEnabled()
    table.buttons["Po"].is_selected = True
    assert click(table, "Po") == []
    table.update_available_masses(table.all_masses)
    assert not table.buttons["Po"].isEnabled() and table.buttons["Bi"].isEnabled()


def test_a_click_chooses_what_was_measured(table):
    """Nothing happened when the isotope with little interference was not measured."""
    assert click(table, "Si") == [28.97649]
    click(table, "Si")
    table.update_available_masses([27.977, 29.974, 47.948])
    assert click(table, "Si") == [27.97693]
    assert table.usual_isotope("Fe") is None
