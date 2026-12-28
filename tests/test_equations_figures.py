"""The pictures of the Equations window: they are drawn, and they say the same as the texts and the app."""
from __future__ import annotations

import numpy as np
import pytest
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from core.calibration.regression import fit_zero
from core.calibration.sensitivity import counts_per_fg
from tools import equations_figures as pictures
from tools.equations_reference import TOPIC_SENSITIVITY, Prose
from tools.theme import theme


@pytest.fixture(autouse=True)
def app():
    """The running QApplication, and the theme of before at the end."""
    before = theme.is_dark
    yield QApplication.instance() or QApplication([])
    theme.set_theme("dark" if before else "light")


def texts(draw):
    """Every text of a picture."""
    figure = Figure((7, 3))
    draw(figure, pictures.Ink())
    parts = [figure, *figure.subfigs]
    return " | ".join(text.get_text().replace("\u202f", " ") for part in parts
                      for text in (*part.texts, *(one for axes in part.axes for one in axes.texts)))


def examples(topic):
    """The worked examples of a page as one text."""
    return " ".join(" ".join(text.split()) for kind, text in topic if kind == "ex")


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("topic, count", [("sensitivity", 1), ("transport", 2), ("clustering", 0)])
def test_every_picture_is_drawn(mode, topic, count, caplog):
    theme.set_theme(mode)
    found = pictures.figures_of(topic)
    assert len(found) == count
    for picture in found:
        for width in (420, 900):
            picture.resize(width, picture.height())
            image = picture.grab().toImage()
            assert len({image.pixel(x, image.height() // 2) for x in range(0, image.width(), 3)}) > 3
    assert not caplog.records


def test_the_theme_draws_them_again():
    theme.set_theme("light")
    picture, = pictures.figures_of("sensitivity")
    picture.grab()
    first = picture._picture
    theme.set_theme("dark")
    picture.grab()
    assert picture._picture is not first


def test_the_sensitivity_is_that_of_the_example():
    ppb, counts = np.array(pictures.SELENIUM, dtype=float).T
    fit = fit_zero(ppb, counts)
    shown, told = texts(pictures.draw_sensitivity), examples(TOPIC_SENSITIVITY)
    assert f"{fit['r_squared']:.4f}" == "1.0000" and "R² = 1.0000" in told
    assert "2 412 cps/ppb" in shown and "2 412 cps/ppb" in told
    assert "LOD 0.57 ppb" in shown and "0.567 ppb" in told and "LOQ 1.89 ppb" in shown and "1.89 ppb" in told


def test_the_transport_rate_has_its_two_pictures_with_their_texts():
    """The files are there, and Pace 2011 can be opened from the first one."""
    first, second = pictures.figures_of("transport")
    assert first.picture.width() == 467 and second.picture.width() == 934
    assert "https://doi.org/10.1021/ac201952t" in first.text.text() and "Pace 2011" in first.text.text()


def test_the_errors_are_those_of_the_app():
    """With a transport rate that is half the true one, the same counts give half the mass."""
    fit = {"slope": 2412.0}
    diameter = np.cbrt(counts_per_fg(fit, 0.4) / counts_per_fg(fit, 0.2))
    assert f"{100 * (1 - diameter):+.0f} %" == "+21 %" and "(+21 %)" in pictures.ERRORS
    assert f"{100 * (1 - 1 / 0.5):.0f}".replace("-", "−") + " %" in pictures.ERRORS


def test_the_links_can_be_read_in_every_theme():
    theme.set_theme("light")
    label = Prose("<a href='ref:x'>x</a>")
    light = theme.palette.accent
    assert light in label.text()
    theme.set_theme("dark")
    assert theme.palette.accent in label.text() and theme.palette.text_primary in label.styleSheet()
