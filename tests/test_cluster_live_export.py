"""The pictures of the live view of the clustering."""
import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from results.cluster.live_qt.export import render_widget


def opacity(image):
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return pixels[:, 3::4].copy()


@pytest.fixture
def widgets():
    """A plot, and a box with a title and a plot."""
    app = QApplication.instance() or QApplication([])
    plot, box, inside = pg.PlotWidget(background="#102030"), QWidget(), pg.PlotWidget(background="#102030")
    for each in (plot, inside):
        each.plot([1, 2, 3], [1, 3, 2])
    layout = QVBoxLayout(box)
    layout.addWidget(QLabel("Detail"))
    layout.addWidget(inside)
    for each in (plot, box):
        each.resize(300, 200)
        each.show()
    app.processEvents()
    yield plot, box
    for each in (plot, box):
        each.deleteLater()


def test_a_picture_with_and_without_its_background(widgets):
    """Saving the plot raised an error, and a transparent picture had its background all the same."""
    for widget in widgets:
        assert (opacity(render_widget(widget, 2, False)) == 255).all()
        clear = opacity(render_widget(widget, 2, True, font_boost=1.5))
        assert clear.shape == (400, 600) and (clear == 0).mean() > 0.6 and (clear > 0).any()
        assert (opacity(render_widget(widget, 2, False)) == 255).all()
    assert widgets[0].backgroundBrush().color().name() == "#102030"
