"""Long names go on to the next line, and are copied as they are."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui.widgets.breaking_label import BREAK, LONGEST, BreakingLabel, breakable

NAME = "LiqQuant_34kyrBP_TGN161DB_N136_4_2022-12-13_17h13m12s"


@pytest.fixture
def label():
    """A label with a long name in HTML."""
    QApplication.instance() or QApplication([])
    made = BreakingLabel(f"<b>Drift</b> in {NAME} of <sup>56</sup>Fe")
    made.setTextFormat(Qt.TextFormat.RichText)
    made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    yield made
    made.deleteLater()


@pytest.mark.parametrize("text", [NAME, f"<a href='{NAME}'>x</a>", "a &amp;&nbsp;b", "x" * 40, "signature and p = 4e-46"])
def test_nothing_but_breaks_is_added(text):
    """Tags and short words stay as they are."""
    assert breakable(text).replace(BREAK, "") == text


def test_only_long_words_are_broken():
    """After signs, and inside parts without any."""
    assert BREAK not in breakable("steady stream would <span style='color:#123456789abc'>x</span> &nbsp;&nbsp;&nbsp;&nbsp;")
    assert max(map(len, breakable(NAME).split(BREAK))) <= LONGEST
    assert breakable("LiqQuant_34kyrBP").split(BREAK) == ["LiqQuant_", "34kyrBP"]


def test_a_long_name_does_not_make_the_label_wide(label):
    """It needs only the width of its longest part."""
    assert label.minimumSizeHint().width() < 0.5 * label.fontMetrics().horizontalAdvance(NAME)
    assert label.heightForWidth(120) > label.heightForWidth(600)


def test_a_name_is_copied_as_it_is(label):
    """Without the breaks, or it could not be searched for."""
    assert NAME in label.text()
    label.select_all()
    assert label.selectedText() == f"Drift in {NAME} of 56Fe"
    label.copy()
    assert NAME in QApplication.clipboard().text() and BREAK not in QApplication.clipboard().text()
