"""Small style fixes in the clustering window: readable labels and boxes in both themes."""

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from results.cluster import params
from results.cluster.live_qt import equation as E
from results.cluster.look import bar_edge
from results.cluster.window.figure_tools import popout_button


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_pop_out_button_uses_the_toolbar_style_and_says_what_it_does(app):
    btn = popout_button(lambda: None)
    assert btn.objectName() == 'toolBtn'
    assert btn.text().startswith('Pop out')
    assert btn.styleSheet() == ''


def test_worked_example_text_keeps_apostrophes(app):
    row = E.MixedRow("worst cluster's contribution", 12, '#000000')
    texts = [l.text() for l in row.findChildren(QLabel) if l.text()]
    assert texts == ["worst cluster's contribution"]


def test_typeset_symbols_ask_for_their_own_width(app):
    lbl = E.MathLabel()
    lbl.set_math(r'n_k', 12, '#000000')
    if lbl._pm is not None:
        assert lbl.sizeHint().width() > 5
        assert lbl.minimumSizeHint().width() == 20


@pytest.mark.parametrize('algo', list(params.ALGO_SETTINGS))
def test_setting_labels_are_words_not_only_code_names(algo):
    for spec in params.ALGO_SETTINGS[algo]:
        label = spec['label'] if isinstance(spec, dict) else spec[2]
        assert label and (' ' in label or label[0].isupper()), (algo, label)


def test_bars_are_outlined_in_the_plot_colour_not_white():
    for theme in ({'plot_face': '#2d2d30', 'dark': True}, {'plot_face': '#eef2f6'}):
        assert bar_edge({'_theme': theme}) == theme['plot_face']
