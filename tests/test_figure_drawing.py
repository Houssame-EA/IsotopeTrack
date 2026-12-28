"""A figure is drawn again only where it changed, and fast calculations give what the slow ones gave."""

import copy

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy import stats

from results.compositional import multiplicative_replacement
from results.figure_builder.core import density
from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable


@pytest.fixture
def table():
    """Two samples with three isotopes."""
    rng = np.random.default_rng(4)
    return ParticleTable.from_input({
        "type": "multiple_sample_data", "sample_names": ["A", "B"],
        "selected_isotopes": [{"label": label} for label in ("56Fe", "48Ti", "27Al")],
        "particle_data": [{"elements": {label: float(value) for label, value in zip(
            ("56Fe", "48Ti", "27Al"), rng.lognormal(3, 1, 3)) if rng.random() > 0.3},
                           "source_sample": "AB"[number % 2]} for number in range(400)]})


def design():
    """Four panels, two of them on top of each other."""
    panel = E.make_panel
    return E.normalise_spec({"figure": {"title": "All"}, "panels": [
        panel(kind="scatter", x="56Fe", y="48Ti", rect=[0, 0, .5, .5], title="One"),
        panel(kind="histogram", value="56Fe", group_by="sample", rect=[.5, 0, .5, .5], facet="groups"),
        panel(kind="box", value="27Al", group_by="sample", rect=[0, .5, .5, .5], test="welch"),
        panel(kind="combinations", rect=[.4, .4, .6, .6])]})


def start():
    """An empty figure that remembers what is drawn on it."""
    fig = Figure(dpi=60)
    FigureCanvasAgg(fig)
    return E.drawing(fig)


def picture(drawing):
    """The pixels of a figure."""
    drawing.fig.canvas.draw()
    return np.asarray(drawing.fig.canvas.buffer_rgba()).copy()


CHANGES = {
    "a title": lambda spec: spec["panels"][0].update(title="Two"),
    "another kind": lambda spec: spec["panels"][2].update(kind="violin"),
    "a panel less": lambda spec: spec["panels"].pop(1),
    "a panel more": lambda spec: spec["panels"].append(E.make_panel(kind="ecdf", value="48Ti", rect=[.1, .1, .3, .3])),
    "another order": lambda spec: spec["panels"].reverse(),
    "one panel only": lambda spec: spec["panels"].__delitem__(slice(1, None)),
    "the figure": lambda spec: spec["figure"].update(font_size=15, title=""),
    "a variable": lambda spec: spec.update(variables=[{"name": "both", "expr": "56Fe + 48Ti"}]),
}


@pytest.mark.parametrize("change", CHANGES)
def test_a_changed_figure_is_the_same_as_a_new_one(table, change):
    """Point for point, with the same statistics, errors and counts, also when the change is taken back."""
    before = design()
    after = copy.deepcopy(before)
    CHANGES[change](after)
    changed = start()
    first = changed.update(before, table)
    one = picture(changed)
    for spec in (after, before):
        found = changed.update(spec, table)
        new = start()
        wanted = new.update(spec, table)
        assert np.abs(picture(changed).astype(int) - picture(new)).max() <= 60
        assert (found.stats, found.errors, found.counts, found.axes) == (
            wanted.stats, wanted.errors, wanted.counts, wanted.axes)
    assert (picture(changed) == one).all() or change in ("the figure", "a variable")
    assert found.stats == first.stats


def test_only_the_changed_panel_is_drawn(table):
    """The others stay as they are."""
    drawing, drawn = start(), []
    draw = drawing._draw_panel
    drawing._draw_panel = lambda fig, index, panel, *rest: (drawn.append(index), draw(fig, index, panel, *rest))
    spec = design()
    drawing.update(spec, table)
    assert drawn == [0, 1, 2, 3]
    drawn.clear()
    drawing.update(spec, table)
    assert drawn == []
    spec["panels"][2]["title"] = "New"
    drawing.update(spec, table)
    assert drawn == [2]
    drawn.clear()
    drawing.update(spec, ParticleTable.from_input({"particle_data": []}))
    assert drawn == [0, 1, 2, 3]


def test_a_chart_that_fails_can_be_mended(table):
    """Its message goes when the design is right again."""
    drawing, spec = start(), design()
    spec["panels"][0]["x"] = "nonsense ("
    assert list(drawing.update(spec, table).errors) == [spec["panels"][0]["id"]]
    spec["panels"][0]["x"] = "56Fe"
    assert not drawing.update(spec, table).errors


@pytest.mark.parametrize("values", [
    np.random.default_rng(1).normal(0, 1, 6000), np.exp(np.random.default_rng(2).normal(3, 1.2, 6000)),
    np.random.default_rng(3).poisson(30, 6000).astype(float)], ids=["normal", "skewed", "whole numbers"])
def test_the_fast_density_is_the_density(values):
    """To a thousandth of the highest place."""
    at = np.linspace(values.min(), values.max(), 200)
    wanted = stats.gaussian_kde(values)(at)
    assert np.abs(density.density_on(values, at) - wanted).max() < 1e-3 * wanted.max()


def test_the_fast_density_of_a_plane_is_the_density():
    """Also when both directions go together."""
    rng = np.random.default_rng(5)
    x = rng.normal(3, 1.2, 6000)
    points = np.vstack([x, 0.8 * x + rng.normal(0, 0.3, 6000)])
    at = np.vstack([side.ravel() for side in np.meshgrid(np.linspace(0, 6, 30), np.linspace(0, 5, 30))])
    wanted = stats.gaussian_kde(points)(at)
    assert np.abs(density.density_on_plane(points, at) - wanted).max() < 1e-3 * wanted.max()


def test_a_single_value_has_no_density():
    """And nothing fails."""
    assert (density.density_on(np.full(5000, 2.0), np.array([1.0, 2.0])) == 0).all()


def row_by_row(matrix, delta):
    """The replacement of zeros as it is written in the paper, one row after the other."""
    out = matrix.copy()
    for row in out:
        zero, total = row <= 0, row.sum()
        if not zero.any():
            continue
        if total <= 0:
            row[:] = delta
            continue
        scale = 1.0 - delta[zero].sum() / total
        row[~zero] *= scale if scale > 0 else 1.0
        row[zero] = delta[zero]
    return out


def test_zeros_are_replaced_as_row_by_row():
    """Exactly, also in empty rows and in rows with less than what replaces their zeros."""
    rng = np.random.default_rng(6)
    matrix = rng.lognormal(0, 2, (3000, 13)) * (rng.random((3000, 13)) > 0.6)
    matrix[:3] = 0
    matrix[3] = [1e-9] + [0] * 12
    floor = rng.random(13) + 0.1
    assert (multiplicative_replacement(matrix, threshold=floor) == row_by_row(matrix, 0.65 * floor)).all()


def test_too_many_groups_are_not_compared_each_with_each():
    """The user is told how many pairs it would be."""
    samples = [(f"S{number}", np.arange(5.0) + number) for number in range(25)]
    pairs, lines = E.run_tests(samples, {"test": "welch"})
    assert pairs == [] and "25 groups are 300 pairs" in lines[0]
    pairs, _ = E.run_tests(samples, {"test": "welch", "pairs": "first"})
    assert len(pairs) == 24


@pytest.fixture
def window(table):
    """The window of a Figure Builder with some particles."""
    from PySide6.QtWidgets import QApplication

    from results.figure_builder.node import FigureBuilderNode
    from results.figure_builder.ui.window.main import FigureBuilderDialog
    from widget.windows import release_window
    app = QApplication.instance() or QApplication([])
    node = FigureBuilderNode()
    node.config = design()
    node.process_data({"type": "multiple_sample_data", "sample_names": ["A", "B"],
                       "selected_isotopes": [{"label": "56Fe"}, {"label": "48Ti"}, {"label": "27Al"}],
                       "particle_data": table.particles})
    dialog = FigureBuilderDialog(node)
    dialog.show()
    app.processEvents()
    yield dialog
    dialog.close()
    release_window(dialog)


def test_undo_reads_the_particles_only_once(window):
    """An older design has the same particles."""
    window._render()
    window.spec["panels"][0]["title"] = "New"
    window._render()
    table = window.table
    window.undo()
    assert window.table is table and window.spec["panels"][0]["title"] == "One"
    window.data_type.setCurrentIndex(1)
    assert window.table is not table


def test_the_node_shows_what_the_window_drew(window, monkeypatch):
    """The canvas does not draw the figure a second time."""
    from results.figure_builder import node
    window._render()
    monkeypatch.setattr(node, "render_to_pixmap", lambda *_: pytest.fail("drawn again"))
    assert window.node._figure_thumbnail.width() == node.THUMBNAIL_WIDTH


def test_a_magnified_preview_is_the_same_drawing(window):
    """With more pixels, and nothing is worked out again."""
    window._render()
    drawing, small = window._panels_drawn, window.preview._pixmap.width()
    window.preview.set_zoom(3.0)
    window._render()
    assert window._panels_drawn is drawing and window.preview._pixmap.width() > small


def test_the_canvas_can_take_a_picture_of_the_window(window):
    """It does so when the window is closed, and asks the window for what is drawn."""
    from results.canvas.figure_windows import KeptWindow
    taken = []
    window._render()
    kept = KeptWindow(window, window.node, taken.append)
    window.close()
    assert taken and taken[-1].width() > 0 and kept is not None
