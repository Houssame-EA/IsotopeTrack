"""Images that are pasted in the Figure Builder: their data, how they are drawn, and where they go on the page."""
from __future__ import annotations

import json

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from results.figure_builder import FigureBuilderDialog, FigureBuilderNode
from results.figure_builder.core import engine as E
from results.figure_builder.core import images
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.ui.clipboard import MIME, copied_images, copy_images
from results.figure_builder.ui.window.paste import image_rects
from tools.theme import theme


def a_panel(values=None, colors=("",), **settings):
    """The settings of a panel with an image of 3 lines and 20 pixels."""
    values = np.arange(60.0).reshape(3, 20) if values is None else values
    layers = [{"name": name, "values": images.pack(values), "top": 50.0, "color": color}
              for name, color in zip(("27Al", "88Sr", "43Ca"), colors)]
    image = {"layers": layers, "isotopes": ["27Al"], "width": 100.0, "height": 30.0, "rows": [], "unit": "counts/s",
             "x_name": "Along (µm)", "y_name": "Across (µm)", "length_unit": "µm"}
    return {"kind": "image", "title": "27Al", "image": image | settings.pop("image", {}), **settings}


def drawn(panel):
    """The plot of a panel, its handles and what went wrong."""
    spec = E.default_spec()
    spec["panels"] = [E.make_panel(**panel)]
    figure = Figure()
    FigureCanvasAgg(figure)
    report = E.render(figure, spec, ParticleTable.from_input(None, "Counts"))
    found = report.artists[spec["panels"][0]["id"]]
    return found["ax"], found, report.errors


@pytest.fixture
def builder():
    """A Figure Builder without a sample."""
    QApplication.instance() or QApplication([])
    made = FigureBuilderDialog(FigureBuilderNode())
    yield made
    made._timer.stop()
    made.deleteLater()


# ── The data ───────────────────────────────────────────────────────────


def test_pixels_become_text_and_come_back():
    values = np.array([[1.5, np.nan, -3.0], [0.0, 1e6, 2.0]])
    packed = json.loads(json.dumps(images.pack(values)))
    assert np.array_equal(images.unpack(packed), values, equal_nan=True)


def test_the_ends_of_a_scale():
    values = np.array([[np.nan, -5.0, 10.0, 1000.0]])
    assert images.limits(values, None, 800.0) == (0.0, 800.0)
    assert images.limits(values, 20.0, 800.0) == (20.0, 800.0)
    assert images.limits(values, 900.0, 800.0) == (900.0, 901.0)
    low, top = images.limits(values, None, 1000.0, log=True)
    assert top == 1000 and 1 <= low <= 100
    assert images.limits(np.full((2, 2), 900.0), None, 1000.0, log=True) == (100.0, 1000.0)
    assert images.limits(np.full((2, 2), np.nan)) == (0.0, 1.0)


def test_how_far_a_pixel_is_on_the_scale():
    values = np.array([-1.0, 1.0, 10.0, 100.0, 500.0, np.nan])
    assert np.allclose(images.levels(values, 0, 100)[:5], [0, 0.01, 0.1, 1, 1])
    assert np.allclose(images.levels(values, 1, 100, log=True)[:5], [0, 0, 0.5, 1, 1])
    assert np.isnan(images.levels(values, 1, 100, log=True)[5])


def test_colors_are_added():
    one, none = np.ones((1, 1)), np.zeros((1, 1))
    assert np.allclose(images.mixed([(one, "#ff0000"), (one, "#00ff00"), (none, "#0000ff")]), [[[1, 1, 0]]])


def test_colors_that_share_a_part_still_show_the_differences():
    weak, strong = images.mixed([(np.array([[0.6, 0.9]]), color) for color in ("#ffff00", "#ff00ff", "#00ffff")])[0]
    assert np.allclose(weak, 0.84) and np.allclose(strong, 0.99)


# ── The chart ──────────────────────────────────────────────────────────


def test_an_image_has_its_lengths_its_scale_and_its_name():
    ax, found, errors = drawn(a_panel(c_min="0", c_max="50"))
    assert errors == {}
    assert ax.get_xlim() == (0, 100) and ax.get_ylim() == (30, 0)
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Along (µm)", "Across (µm)")
    assert found["cbar"].mappable.get_clim() == (0, 50) and found["cbar"].ax.get_ylabel() == "counts/s"
    assert "{27}" in ax.get_title()


def test_the_colours_follow_the_settings():
    _, found, _ = drawn(a_panel(colormap="magma", reverse_cmap=True, missing_color="#112233"))
    assert found["cbar"].mappable.get_cmap().name == "magma_r"
    values = np.arange(60.0).reshape(3, 20)
    values[0, 0] = np.nan
    ax, found, errors = drawn(a_panel(values, log_color=True, c_min="", c_max=""))
    low, top = found["cbar"].mappable.get_clim()
    assert errors == {} and top == 50 and 0 < low <= 5
    assert ax.images[0].get_array().mask.sum() == 1


def test_lines_without_a_distance_have_their_names():
    ax, _, errors = drawn(a_panel(image={"rows": ["11:08", "11:11", "11:16"], "height": None}))
    assert errors == {} and [text.get_text() for text in ax.get_yticklabels()] == ["11:08", "11:11", "11:16"]
    assert ax.get_ylim() == (3, 0)


def test_three_in_one_image_have_a_legend_and_no_colour_bar():
    ax, found, errors = drawn(a_panel(colors=("#ff0000", "#00ff00", "#0000ff")))
    assert errors == {} and "cbar" not in found
    assert len(ax.get_legend().get_texts()) == 3 and ax.images[0].get_array().shape == (3, 20, 3)


def test_a_scale_bar_instead_of_the_axes():
    ax, _, errors = drawn(a_panel(scale_bar="25", no_axes=True, smooth=True))
    assert errors == {} and not ax.axison and ax.images[0].get_interpolation() == "bilinear"
    assert [text.get_text() for text in ax.texts] == ["25 µm"]
    left, right = ax.lines[0].get_xdata()
    assert right - left == pytest.approx(0.25)


def test_the_real_shape():
    ax, _, _ = drawn(a_panel(aspect_equal=True))
    ax.figure.canvas.draw()
    box = ax.get_window_extent()
    assert box.width / box.height == pytest.approx(100 / 30, rel=0.02) and ax.get_xlim() == (0, 100)


def test_a_panel_without_an_image_tells_how_to_get_one():
    _, _, errors = drawn({"kind": "image"})
    assert "paste it here" in next(iter(errors.values()))


# ── The clipboard and the page ─────────────────────────────────────────


def test_only_images_are_taken_from_the_clipboard(builder):
    copy_images([a_panel(), {"kind": "code", "code": "import os"}, {**a_panel(), "id": "x", "rect": [9, 9, 9, 9], "other": 1}],
                QPixmap(20, 10))
    first, second = copied_images()
    assert first["title"] == "27Al" and not {"id", "rect", "other"} & set(second)
    assert QApplication.clipboard().image().width() == 20
    QApplication.clipboard().mimeData().setData(MIME, b"broken")
    assert copied_images() == []


def test_pasting_fills_an_empty_page_and_can_be_undone(builder):
    builder._render()
    copy_images([a_panel() for _ in range(4)], QPixmap(20, 10))
    builder.paste_images()
    builder._render()
    assert [panel["kind"] for panel in builder.spec["panels"]] == ["image"] * 4 and builder.last_report.errors == {}
    assert [panel["rect"] for panel in builder.spec["panels"]] == [[0, 0, .5, .5], [.5, 0, .5, .5], [0, .5, .5, .5], [.5, .5, .5, .5]]
    assert "4 images pasted" in builder.status.text()
    builder.undo()
    assert [panel["kind"] for panel in builder.spec["panels"]] == ["scatter"]


def test_more_images_go_beside_and_below_and_nothing_is_covered(builder):
    builder.spec["panels"] = [E.make_panel(rect=[0, 0, 1, 1], kind="scatter", x="Fe", y="Cu")]
    height = builder.spec["figure"]["height"]
    for _ in range(3):
        builder.add_images([a_panel()])
    chart, first, second, third = (panel["rect"] for panel in builder.spec["panels"])
    page = builder.spec["figure"]["height"]
    assert chart[3] * page == pytest.approx(height) and page > height
    assert first[1] == pytest.approx(second[1]) and second[0] == pytest.approx(first[2]) == 0.5
    assert third[0] == 0 and third[1] == pytest.approx(first[1] + first[3], abs=1e-3)
    assert third[1] + third[3] == pytest.approx(1, abs=1e-3)


def test_images_get_as_many_columns_as_suit_them():
    assert [rect[2] for rect in image_rects(3, [0, 0, 1, 1], (4, 6))] == [1, 1, 1]
    assert len({rect[0] for rect in image_rects(6, [0, 0, 1, 1], (8, 3))}) == 3


def test_without_an_image_on_the_clipboard_nothing_is_pasted(builder):
    QApplication.clipboard().setText("text")
    builder.paste_images()
    assert [panel["kind"] for panel in builder.spec["panels"]] == ["scatter"]
    assert builder.status.text() == "There is no copied image to paste"


def test_an_image_is_only_offered_where_one_was_pasted(builder):
    assert "image" not in E.KINDS_TO_ADD and "image" not in builder._kind_actions
    kinds = builder.editor.widgets["kind"][1]
    row = kinds.findData("image")
    assert kinds.view().isRowHidden(row)
    builder.add_images([a_panel()])
    assert not kinds.view().isRowHidden(row) and kinds.currentData() == "image"


def test_the_settings_suit_one_or_several_isotopes(builder):
    builder.add_images([a_panel()])
    editor = builder.editor
    seen = {key: editor._visible(key, editor._kinds(key)) for key in ("colormap", "c_min", "legend", "smooth", "scale_bar", "filter")}
    assert seen == {"colormap": True, "c_min": True, "legend": False, "smooth": True, "scale_bar": True, "filter": False}
    builder.add_images([a_panel(colors=("#ff0000", "#00ff00"))])
    assert not editor._visible("colormap", editor._kinds("colormap")) and editor._visible("legend", editor._kinds("legend"))


def test_an_image_is_saved_with_the_design():
    spec = E.normalise_spec({"panels": [a_panel(scale_bar="25")]})
    again = E.normalise_spec(json.loads(json.dumps(E.strip_spec(spec))))
    assert np.array_equal(images.unpack(again["panels"][0]["image"]["layers"][0]["values"]), np.arange(60.0).reshape(3, 20))
    assert again["panels"][0]["scale_bar"] == "25"


def test_large_images_have_fewer_steps_to_undo(builder, monkeypatch):
    builder._push_history()
    monkeypatch.setattr(type(builder), "HISTORY_LETTERS", 3 * len(builder._history[-1]))
    for number in range(10):
        builder.spec["figure"]["title"] = f"{number}"
        builder._push_history()
    assert len(builder._history) == 2 and builder.undo_btn.isEnabled()
    builder.undo()
    assert builder.spec["figure"]["title"] == "8"


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_ground_between_the_settings_is_that_of_the_sidebar(builder, mode):
    """It had the colour of the system, which is light when only the app is dark."""
    before = "dark" if theme.is_dark else "light"
    theme.set_theme(mode)
    try:
        builder.resize(1200, 760)
        builder.show()
        builder.add_images([a_panel()])
        QApplication.processEvents()
        shown = builder.left_panel.grab().toImage()
        ground = QColor(theme.palette.bg_secondary).lightness()
        assert all(abs(shown.pixelColor(6, y).lightness() - ground) < 25 for y in range(shown.height() // 2, shown.height() - 10, 20))
    finally:
        builder.hide()
        theme.set_theme(before)
