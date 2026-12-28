"""The pictures of the User Guide and their click areas."""

from pathlib import Path

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QApplication

from tools.guide_content import SECTIONS
from tools.interactive_guide import HotspotImage, InteractiveImagePage
from tools.theme import theme
from widget.modern_controls import marks_qss

IMAGES = Path(__file__).parent.parent / "images"
PAGES = [page for section in SECTIONS for page in section["pages"]]


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page["title"])
def test_every_page_is_complete(page):
    """A picture that exists, and areas inside it with a title and a text."""
    assert QImageReader(str(IMAGES / page["image"])).size().isValid()
    names = [spot["id"] for spot in page["hotspots"]]
    assert names and len(set(names)) == len(names)
    for spot in page["hotspots"]:
        x, y, w, h = spot["rect"]
        assert w > 0.01 and h > 0.01, spot["id"]
        assert 0 <= x and x + w <= 1.001 and 0 <= y and y + h <= 1.001, spot["id"]
        assert spot["title"].strip() and "<p>" in spot["body"] or "<ul>" in spot["body"], spot["id"]


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page["title"])
def test_every_area_can_be_clicked(page):
    """A small one on top of a large one too."""
    QApplication.instance() or QApplication([])
    picture = HotspotImage(IMAGES / page["image"], page["hotspots"])
    picture.resize(1000, int(1000 * picture._aspect()))
    for spot in page["hotspots"]:
        area = picture._hotspot_rect(spot).adjusted(1, 1, -1, -1)
        steps = [i / 20 for i in range(21)]
        found = {picture._spot_at(QPointF(area.x() + a * area.width(), area.y() + b * area.height()))["id"]
                 for a in steps for b in steps}
        assert spot["id"] in found, (spot["id"], found)
    picture.deleteLater()


def test_a_small_picture_does_not_fill_the_page():
    """A menu stays about as large as it is in the app."""
    QApplication.instance() or QApplication([])
    small = HotspotImage(IMAGES / "edit.png", [])
    large = HotspotImage(IMAGES / "mainwindow.png", [])
    assert small.maximumWidth() == 360 and large.maximumWidth() > 1500
    small.deleteLater()
    large.deleteLater()


def test_the_page_stays_still_at_every_width():
    """The scroll bar made some pictures larger and smaller without end at some widths."""
    app = QApplication.instance() or QApplication([])
    page = InteractiveImagePage(next(page for page in PAGES if page["image"] == "preview.png"))
    page.show()
    heights = []
    for width in range(420, 960, 6):
        page.resize(width, 760)
        app.processEvents()
        heights.append(page._image.height())
    assert min(heights) > 150 and max(heights) < 760
    page.close()
    page.deleteLater()


def test_checkboxes_get_a_box_with_their_tick():
    """Without the box Qt draws a white tick on nothing."""
    assert "indicator {" not in marks_qss(theme.palette)
    whole = marks_qss(theme.palette, "QDialog ", boxes=True)
    assert "QDialog QCheckBox::indicator {" in whole and "indicator:checked { image" in whole
