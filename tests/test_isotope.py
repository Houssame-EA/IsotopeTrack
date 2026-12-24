"""One isotope and its names: core/model/isotope.py."""
import pytest
from PySide6.QtWidgets import QApplication

from core.io.isotopes import lookup_for_older_versions
from core.model import Isotope, isotopes_of
from widget.periodic_table_widget import PeriodicTableWidget

_APP = QApplication.instance() or QApplication([])
IRON = Isotope(55.934942, "Fe")


def test_the_names_of_an_isotope():
    """Each name is the one that the app uses in that place."""
    assert (IRON.name, IRON.key, IRON.pair) == ("56Fe", "Fe-55.9349", ("Fe", 55.934942))


def test_an_isotope_is_found_from_its_key_or_pair():
    """The key gives the same names, with a mass of four decimals."""
    found = Isotope.of_key("Fe-55.9349")
    assert found == Isotope(55.9349, "Fe")
    assert (found.name, found.key) == (IRON.name, IRON.key)
    assert Isotope.of_pair(IRON.pair) == IRON


@pytest.mark.parametrize("text", ["56Fe", "Fe", "", "Fe-heavy", "Not Valid"])
def test_a_text_that_is_no_key_is_refused(text):
    """It is not taken for another isotope."""
    with pytest.raises(ValueError):
        Isotope.of_key(text)


def test_the_isotopes_of_a_selection():
    """They come in the order of the selection, and sort by mass."""
    selection = {"Pb": [205.974466, 207.976652], "Fe": [55.934942]}
    assert [i.name for i in isotopes_of(selection)] == ["206Pb", "208Pb", "56Fe"]
    assert [i.name for i in sorted(isotopes_of(selection))] == ["56Fe", "206Pb", "208Pb"]
    assert isotopes_of({}) == isotopes_of(None) == []


def test_every_isotope_of_the_periodic_table_has_its_own_names():
    """The names are those of the periodic table, and no two isotopes share one."""
    table = PeriodicTableWidget()
    isotopes = [(Isotope(isotope["mass"], element["symbol"]), isotope["label"])
                for element in table.get_elements()
                for isotope in element["isotopes"] if isinstance(isotope, dict)]
    assert len(isotopes) > 300
    assert [i.name for i, _ in isotopes] == [label for _, label in isotopes]
    assert all(Isotope.of_key(i.key).name == i.name for i, _ in isotopes)
    assert len({i.name for i, _ in isotopes}) == len({i.key for i, _ in isotopes}) == len(isotopes)


def test_a_project_keeps_the_lookup_of_older_versions():
    """Version 1.15 reads the element, the mass and the key of each name."""
    assert lookup_for_older_versions({"Fe": [55.934942]}) == {"56Fe": ("Fe", 55.934942, "Fe-55.9349")}
