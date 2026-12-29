"""Figures with many samples, and particles without a mass."""
from __future__ import annotations

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import Normalize
from matplotlib.figure import Figure

from core.model import ParticleTable
from results.figures.base.missing import missing_amounts
from results.figures.base.pies import Pie, PieDrawing, Slice
from results.figures.base.tables import CellTable
from results.figures.composition.data import combination_shares
from results.figures.concentration.window import some_of
from results.figures.heatmap.data import UNKNOWN, cells, combination_rows

MASS = "Element Mass (fg)"


def particle(counts, factor, **more):
    """A particle whose masses are the counts times a factor; isotopes without a factor have a mass of 0."""
    return {"elements": counts, "element_mass_fg": {name: value * factor.get(name, 0.0)
                                                    for name, value in counts.items()}, **more}


@pytest.fixture
def batch():
    """Two windows: one is calibrated, and in the other nothing has a mass."""
    good = {"27Al": 0.1, "56Fe": 0.2}
    rows = ([particle({"27Al": 10.0, "28Si": 20.0}, good, source_sample="A", source_window="W1 (A)")] * 5
            + [particle({"27Al": 30.0}, good, source_sample="A", source_window="W1 (A)")] * 3
            + [particle({"56Fe": 40.0}, {}, source_sample="B", source_window="W2 (B)")] * 4)
    return {"type": "multiple_sample_data", "sample_names": ["A", "B"], "particle_data": ParticleTable.from_dicts(rows)}


def numbers(rows):
    return {key: row["particle_count"] for key, row in rows.items()}


def test_mass_and_counts_have_the_same_particles(batch):
    particles = batch["particle_data"]
    by_counts = numbers(combination_rows(particles, "elements"))
    assert by_counts == {"27Al, 28Si": 5, "27Al": 3, "56Fe": 4}
    for field in ("element_mass_fg", "particle_moles_fmol", "element_diameter_nm"):
        assert numbers(combination_rows(particles, field)) == by_counts


def test_an_isotope_without_a_mass_has_a_dash_and_does_not_lower_the_mean(batch):
    rows = combination_rows(batch["particle_data"], "element_mass_fg")
    values, texts = cells(rows, ["27Al, 28Si", "56Fe"], ["27Al", "28Si", "56Fe"], {"data_type_display": MASS})
    assert values[0, 0] == pytest.approx(1.0)
    assert np.isnan(values[0, 1]) and texts[0, 1] == UNKNOWN and texts[1, 2] == UNKNOWN
    assert (0, 2) not in texts


def test_the_pie_of_the_combinations_keeps_them_too(batch):
    config = {"data_type_display": MASS, "analysis_type": "Specific Isotope Combinations"}
    shares = combination_shares(batch, config)
    assert {key: share.particles for key, share in shares["A"].items()} == {"27Al, 28Si": 5, "27Al": 3}
    assert "B" not in shares


def test_the_message_names_the_window_and_the_isotope(batch):
    text = missing_amounts(batch, MASS)
    assert "4 particles have no mass: W2 (B)" in text and "No mass for 28Si" in text
    assert missing_amounts(batch, "Counts") == ""
    assert "moles" in missing_amounts(batch, "Particle Moles (fmol)")


def table(size, inches):
    figure = Figure(figsize=(inches, inches), dpi=100)
    canvas = FigureCanvasAgg(figure)
    names = [f"{place}X" for place in range(size)]
    made = CellTable(figure.add_subplot(), np.linspace(-1, 1, size * size).reshape(size, size),
                     dict(zip(names, names)), names, {"font_size": 12}, Normalize(-1, 1), "RdBu_r", square=True)
    made.write_numbers({(row, column): "0.87" for row in range(size) for column in range(size)})
    made.reset_names(0)
    made.fit_names()
    return canvas, made


def test_small_cells_have_no_numbers_until_the_user_zooms():
    canvas, made = table(60, 3)
    assert made.numbers.written() == []
    made.axes.set(xlim=(-0.5, 4.5), ylim=(4.5, -0.5))
    canvas.draw()
    assert len(made.numbers.written()) == 25


def test_the_lines_never_hide_the_cells():
    canvas, made = table(80, 2)
    canvas.draw()
    pixels = np.asarray(canvas.buffer_rgba())[:, :, :3].astype(int)
    box = made.axes.bbox
    inside = pixels[int(200 - box.y1) + 1:int(200 - box.y0) - 1, int(box.x0) + 1:int(box.x1) - 1]
    assert (inside.max(axis=2) - inside.min(axis=2) > 60).mean() > 0.3


def test_names_that_would_cover_each_other_are_left_out():
    _, small = table(60, 3)
    _, large = table(6, 5)
    shown = [name.get_visible() for name in small._row_names()]
    assert shown[0] and 5 < sum(shown) < 40
    assert all(name.get_visible() for name in large._row_names())


def test_crowded_pies_keep_only_the_largest_labels():
    def draw(count, slices):
        figure = Figure(figsize=(10, 6), dpi=100)
        FigureCanvasAgg(figure)
        pies = [Pie(f"S{k}", f"S{k}", [Slice(f"{j}X", f"{j}X", slices - j, ["10.0%", "n = 1,000"], "#336699")
                                       for j in range(slices)]) for k in range(count)]
        drawing = PieDrawing(figure, pies, {"font_size": 12})
        drawing.lay_out()
        return drawing, figure

    few, figure = draw(1, 5)
    assert not few.is_crowded and not figure.legends and len(few.movable) == 5
    many, figure = draw(20, 25)
    assert many.is_crowded and len(figure.legends) == 1
    assert len({len(drawn.labels) for drawn in many._drawn}) == 1


def test_fewer_dots_keep_the_smallest_and_the_largest():
    values = list(np.arange(5000.0))
    kept = some_of(values, 200, np.random.default_rng(0))
    assert len(kept) == 200 and kept.min() == 0 and kept.max() == 4999
    assert len(some_of(values[:50], 200, np.random.default_rng(0))) == 50


@pytest.mark.parametrize("samples, rows", [(3, 1), (12, 3)])
def test_many_matrices_go_on_several_rows(samples, rows):
    from PySide6.QtWidgets import QApplication
    from results.canvas.figure_windows import FigureView
    from results.figures.matrix.node import CorrelationMatrixNode
    from results.figures.matrix.window import CorrelationMatrixWindow

    app = QApplication.instance() or QApplication([])
    rng = np.random.default_rng(1)
    names = [f"S{place}" for place in range(samples)]
    particles = [particle({"27Al": rng.uniform(1, 9), "56Fe": rng.uniform(1, 9)}, {}, source_sample=name)
                 for name in names for _ in range(9)]
    node = CorrelationMatrixNode()
    node.process_data({"type": "multiple_sample_data", "sample_names": names, "particle_data": particles,
                       "selected_isotopes": [{"label": "27Al"}, {"label": "56Fe"}]})
    window = CorrelationMatrixWindow(FigureView(node, CorrelationMatrixWindow, None), None)
    app.processEvents()
    places = {table.axes.get_subplotspec().rowspan.start for table in window._tables}
    assert len(window._tables) == samples
    assert len(places) == rows
    window.close()
