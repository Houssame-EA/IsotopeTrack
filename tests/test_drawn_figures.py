"""Figures of the AI assistant as panels of the Figure Builder whose parts can be changed."""
from __future__ import annotations

import io
import json

import matplotlib
import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PolyCollection
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from results.figure_builder.core import drawn
from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.core.from_matplotlib import panels_of

RNG = np.random.default_rng(0)
VALUES = RNG.normal(size=300)


def figure(rows=1, columns=1, **settings):
    fig = Figure(figsize=(6, 4))
    FigureCanvasAgg(fig)
    return fig, fig.subplots(rows, columns, **settings)


def drawn_again(panels, **changes):
    """Draw panels as the Figure Builder does, after they went through a project."""
    spec = E.default_spec()
    spec["panels"] = [E.make_panel(**{"rect": [0, 0, 1, 1], **json.loads(json.dumps(panel)), **changes})
                      for panel in panels]
    fig = Figure()
    FigureCanvasAgg(fig)
    report = E.render(fig, spec, ParticleTable.from_input(None, "Counts"))
    fig.savefig(io.BytesIO(), format="png")
    assert not report.errors
    return [report.artists[panel["id"]]["ax"] for panel in spec["panels"]]


def named(panel, name):
    return next(part for part in panel["parts"] if part["name"] == name)


def test_a_histogram_with_a_line_and_a_legend():
    fig, ax = figure()
    ax.hist(VALUES, bins=20, color="#1b9e77", alpha=0.5, label="River")
    ax.plot([-2, 0, 2], [1, 30, 1], "--", color="#d95f02", lw=2, label="fit")
    ax.axvline(0.5, color="red")
    ax.set_xlabel("log mass")
    ax.set_title("Ti")
    ax.legend(loc="upper left", title="Samples")
    panel, = panels_of(fig)
    assert [(part["what"], part["name"]) for part in panel["parts"]] == [("Bars", "River"), ("Line", "fit"), ("Line", "")]
    assert (panel["x_label"], panel["title"], panel["legend_loc"], panel["legend_title"]) == (
        "log mass", "Ti", "upper left", "Samples")
    again, = drawn_again([panel])
    bars = next(one for one in again.collections if isinstance(one, PolyCollection))
    assert len(bars.get_paths()) == 20 and bars.get_alpha() == 0.5
    assert [text.get_text() for text in again.get_legend().get_texts()] == ["River", "fit"]
    assert again.get_xlim() == pytest.approx(ax.get_xlim(), rel=1e-4) and again.get_xlabel() == "log mass"
    line = next(one for one in again.lines if one.get_label() == "fit")
    assert line.get_linestyle() == "--" and line.get_linewidth() == 2


def test_the_user_can_change_a_part():
    fig, ax = figure()
    ax.scatter(VALUES, VALUES ** 2, s=25, color="#1f77b4", label="A")
    ax.errorbar([0, 1], [1, 2], yerr=0.3, fmt="o", capsize=3, label="mean")
    ax.legend()
    panel, = panels_of(fig)
    part = named(panel, "A")
    part.update(color="#ff0000", alpha=0.3, size=10.0, marker="^", name="Changed")
    named(panel, "mean")["marker"] = "s"
    again, = drawn_again([panel], log_y=True, x_label="Mine", x_min="-1")
    points = next(one for one in again.collections if one.get_label() == "Changed")
    assert matplotlib.colors.to_hex(points.get_facecolor()[0]) == "#ff0000" and points.get_alpha() == 0.3
    assert points.get_sizes()[0] == pytest.approx(100) and len(points.get_paths()[0].vertices) == 4
    assert {line.get_marker() for line in again.lines} >= {"s", "_"}, "the caps of the error bars stay"
    assert again.get_yscale() == "log" and again.get_xlabel() == "Mine" and again.get_xlim()[0] == -1
    part["show"] = False
    hidden, = drawn_again([panel])
    assert "Changed" not in [one.get_label() for one in hidden.collections]


def test_values_in_colours_keep_their_scale():
    fig, ax = figure()
    dots = ax.scatter(VALUES, VALUES, c=np.arange(300), cmap="plasma_r")
    fig.colorbar(dots, label="time (s)")
    panel, = panels_of(fig)
    assert (panel["colormap"], panel["reverse_cmap"], panel["cbar_label"]) == ("plasma", True, "time (s)")
    again, = drawn_again([panel], colormap="viridis", reverse_cmap=False, c_max="100")
    assert again.collections[0].get_cmap().name == "viridis" and again.collections[0].get_clim() == (0, 100)
    panel["parts"][0]["color"] = "#123456"
    one_color, = drawn_again([panel])
    assert one_color.collections[0].get_array() is None


def test_a_table_of_numbers_with_names():
    fig, ax = figure()
    ax.imshow(np.arange(16.0).reshape(4, 4), cmap="RdBu_r")
    ax.set_xticks(range(4), ["Fe", "Ti", "Al", "Ce"])
    for row in range(4):
        for column in range(4):
            ax.text(column, row, f"{row}", ha="center")
    panel, = panels_of(fig)
    assert [part["what"] for part in panel["parts"]] == ["Colour map", "Texts"] and panel["invert_y"]
    again, = drawn_again([panel])
    assert [label.get_text() for label in again.get_xticklabels()] == ["Fe", "Ti", "Al", "Ce"]
    assert again.collections[0].get_array().reshape(4, 4)[0, 3] == 3 and again.yaxis_inverted()
    assert len(again.texts) == 16


def test_few_texts_become_notes():
    fig, ax = figure()
    ax.plot([1, 10], [1, 10])
    ax.set_xscale("log")
    ax.text(2, 5, "a peak", ha="right", rotation=30)
    ax.annotate("here", xy=(3, 3), xytext=(0.5, 0.1), textcoords="axes fraction", arrowprops={"arrowstyle": "->"})
    panel, = panels_of(fig)
    first, second = panel["annotations"]
    assert (first["text"], first["coords"], first["ha"], first["turn"]) == ("a peak", "data", "right", 30)
    assert float(second["arrow_x"]) == pytest.approx(3) and float(second["x"]) == pytest.approx(10 ** 0.5, rel=0.01)
    again, = drawn_again([panel])
    assert [text.get_text() for text in again.texts] == ["a peak", "here"] and again.texts[0].get_rotation() == 30


def test_several_plots_keep_their_places():
    fig, axes = figure(2, 2)
    for number, ax in enumerate(axes.ravel()):
        ax.plot([0, 1], [0, number])
        ax.set_title(f"{number}")
    fig.suptitle("All")
    panels = panels_of(fig)
    assert len(panels) == 4 and panels[0]["drawn"]["heading"] == "All"
    left = [panel["rect"][0] for panel in panels]
    top = [panel["rect"][1] for panel in panels]
    assert left[0] == pytest.approx(left[2], abs=0.08) and left[1] > 0.4 and top[2] > 0.4 and min(top) > 0.05
    drawn_again(panels)


def twice(ax):
    ax.plot([1, 2])
    ax.twinx().plot([3, 4])


def contours(ax):
    ax.contour(np.outer(np.arange(5), np.arange(5)))


def own_scale(ax):
    ax.set_yscale("symlog")
    ax.plot([1, 2])


@pytest.mark.parametrize("draw", [twice, contours, own_scale, lambda ax: ax.axline((0, 0), slope=1), lambda ax: None])
def test_what_cannot_be_read_stays_a_picture(draw):
    fig, ax = figure()
    draw(ax)
    assert panels_of(fig) is None


def test_a_field_that_is_read_is_still_the_same_figure():
    """Reading must not change the figure in the chat."""
    fig, ax = figure()
    ax.hist(VALUES)
    before = io.BytesIO()
    fig.savefig(before)
    panels_of(fig)
    after = io.BytesIO()
    fig.savefig(after)
    assert before.getvalue() == after.getvalue()


def test_small_differences_of_the_boxes_are_no_changes():
    was = {"color": "#123456", "alpha": 0.333, "size": 4.4721, "line": 1.0, "style": "-", "marker": ""}
    assert drawn.changes({**was, "alpha": 0.33, "size": 4.47, "marker": None}, was) == {}
    assert drawn.changes({**was, "alpha": 0.5}, was) == {"alpha": 0.5}


def test_the_table_of_parts_in_the_window():
    from results.figure_builder.ui.editor import PanelEditor
    QApplication.instance() or QApplication([])
    fig, ax = figure()
    ax.hist(VALUES, label="A")
    ax.plot([0, 1], [0, 1], marker="|", label="B")
    ax.text(0, 0, "x", ha="right")
    panel, = panels_of(fig)
    panel = E.make_panel(**panel)
    before = json.dumps(panel)
    editor = PanelEditor()
    editor.set_panel(panel)
    table = editor.widgets["parts"][1]
    assert json.dumps(panel) == before
    assert not table.isHidden() and editor.widgets["x"][1].isHidden() and editor.widgets["colormap"][1].isHidden()
    rows = table.rows()
    assert [row["data"] for row in rows] == [0, 1] or [row["data"] for row in rows] == [1, 0]
    table.set_rows(rows)
    table.table.cellWidget(0, 1).set_color("#00ff00")
    table.table.cellWidget(0, 1).color_changed.emit("#00ff00")
    assert panel["parts"][0]["color"] == "#00ff00" and panel["parts"][0]["data"] == rows[0]["data"]
    again, = drawn_again([panel])
    assert {line.get_marker() for line in again.lines} == {"|"}
    notes = editor.widgets["annotations"][1]
    assert notes.rows()[0]["ha"] == "right"
    editor.deleteLater()
