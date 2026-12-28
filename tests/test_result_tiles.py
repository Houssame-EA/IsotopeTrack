"""The cards with the results of a transport rate, and tables that are as high as their rows."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QTableWidget

from calibration_methods.result_tiles import ResultTiles, number_text
from calibration_methods.TE_number import NumberMethodWidget
from ui.widgets.tight_table import TightTable


@pytest.fixture(autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("value, digits, text", [
    (0.23218, 4, "0.2322"), (19349.4, 4, "19,349"), (83.333, 4, "83.33"), (0, 4, "0"), (1.2345e-5, 4, "1.234e-05"),
    (2.5e7, 4, "2.500e+07"), (-0.05, 2, "-0.050"), (float("nan"), 4, "—"), (None, 4, "—"), (5018.75, 7, "5,018.750")])
def test_numbers_that_can_be_read(value, digits, text):
    assert number_text(value, digits) == text


def test_the_cards_come_and_go():
    tiles = ResultTiles()
    assert tiles.texts() == [] and tiles.isHidden()
    results = [("Transport rate", "0.2", "µL/s"), ("Efficiency", "3.0", "%"), ("Samples used", "3", "")]
    tiles.show_results(results)
    assert tiles.texts() == results
    tiles.show_results(results[:1])
    assert tiles.texts() == results[:1]
    tiles.show_results([])
    assert tiles.texts() == []


def test_the_average_of_the_number_method():
    """With its spread; an old project keeps the same text as before."""
    number = NumberMethodWidget()
    number._rates = [0.1, 0.2, 0.3]
    number.flow_rate_ul_s = lambda: 10.0
    number.refresh_efficiency()
    titles, values, _ = zip(*number.tiles.texts())
    assert titles == ("Transport rate", "Efficiency", "Spread", "Range", "Samples used")
    assert values == ("0.2000", "2.0", f"{100 * np.std([1, 2, 3]) / 2:.1f}", "0.1000 – 0.3000", "3")
    assert "Transport Rate Calibration Summary" in number._more_state()["summary_html"]
    number._clear_results()
    assert number.tiles.texts() == [] and number._more_state()["summary_html"] == ""
    number.deleteLater()


def test_a_table_as_high_as_its_rows():
    table = QTableWidget(0, 2)
    TightTable(table, least=2, most=5)
    heights = []
    for rows in (0, 2, 4, 5, 50):
        table.setRowCount(rows)
        heights.append(table.height())
    assert heights[0] == heights[1] < heights[2] < heights[3] == heights[4]
    table.setRowCount(2)
    assert table.height() == heights[1]
    table.deleteLater()
