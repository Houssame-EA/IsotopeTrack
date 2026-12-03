"""Ordered map: replicate names, sample order, numbers and drawing."""

import matplotlib
import numpy as np
import pytest

matplotlib.use('Agg')

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from results.figure_builder.charts.ordered import ordered_summary
from results.figure_builder.core import engine
from results.figure_builder.core.expressions import ExpressionError, ParticleTable
from results.figure_builder.core.ordering import (
    merge_replicates,
    natural_key,
    ordered_positions,
)
from results.figure_builder.core.recipes import recipe_panel
from results.figure_builder.core.spec import make_panel, normalise_spec


def make_table(positions=4, replicates=3, n=200, seed=1):
    """Particles whose 107Ag fraction rises and 197Au fraction falls along the series."""
    rng = np.random.default_rng(seed)
    particles = []
    names = []
    for p in range(1, positions + 1):
        for r in range(1, replicates + 1):
            name = f'Pos{p}_{r}'
            names.append(name)
            for _ in range(n):
                values = {}
                if rng.random() < p / (positions + 1):
                    values['107Ag'] = 1.0
                if rng.random() < 1 - p / (positions + 1) or not values:
                    values['197Au'] = 1.0
                particles.append({'source_sample': name, 'elements': values})
    return ParticleTable(particles, 'counts', ['197Au', '107Ag'], names)


def test_natural_order_compares_numbers():
    assert sorted(['S10', 'S2', 'S1'], key=natural_key) == ['S1', 'S2', 'S10']


def test_replicates_merge_only_when_the_series_is_clear():
    names = [f'IMP{p}K_50x_{r}' for p in (1, 2, 3) for r in (1, 2)]
    merged = merge_replicates(names)
    assert set(merged.values()) == {'IMP1K_50x', 'IMP2K_50x', 'IMP3K_50x'}
    depths = [f'Depth_{i}' for i in range(1, 6)]
    assert merge_replicates(depths) == {d: d for d in depths}
    assert merge_replicates(['Soil (1)', 'Soil (2)']) == {'Soil (1)': 'Soil', 'Soil (2)': 'Soil'}


def test_given_order_selects_and_rejects_unknown_names():
    assert ordered_positions(['b', 'a', 'c'], 'c, a') == ['c', 'a']
    with pytest.raises(ValueError):
        ordered_positions(['a', 'b'], 'a, z')


def test_summary_follows_the_trend_along_the_series():
    data = ordered_summary(make_panel(kind='ordered_map'), make_table())
    assert data['positions'] == ['Pos1', 'Pos2', 'Pos3', 'Pos4']
    assert data['items'] == ['197Au', '107Ag']
    assert data['share'][1, -1] > data['share'][1, 0]
    assert data['particles'] == 4 * 3 * 200


def test_the_map_is_one_axis_with_its_colour_bar():
    table = make_table()
    spec = normalise_spec({'panels': [recipe_panel('ordered_map', table, rect=[0, 0, 1, 1])]})
    fig = Figure(figsize=(8, 6))
    FigureCanvasAgg(fig)
    report = engine.render(fig, spec, table)
    assert not report.errors
    assert len(fig.axes) == 1 and len(fig.axes[0].child_axes) == 1


def test_one_position_is_refused():
    with pytest.raises(ExpressionError):
        ordered_summary(make_panel(kind='ordered_map'), make_table(positions=1, replicates=1))


@pytest.mark.parametrize('overrides', [
    {}, {'title': 'Series'},
    {'cbar_loc': 'top', 'omap_order': 'Pos3, Pos1'}, {'isotopes': '107Ag', 'omap_merge': False},
])
def test_panel_draws_without_changing_its_settings(overrides):
    table = make_table()
    spec = normalise_spec({'panels': [recipe_panel('ordered_map', table, rect=[0, 0, 1, 1], **overrides)]})
    before = spec['panels'][0].get('cbar_loc')
    fig = Figure(figsize=(8, 6))
    FigureCanvasAgg(fig)
    report = engine.render(fig, spec, table)
    fig.canvas.draw()
    assert not report.errors
    assert spec['panels'][0].get('cbar_loc') == before
    assert report.stats


def test_quick_charts_start_from_the_most_frequent_isotope():
    from results.figure_builder.core.recipes import by_frequency
    table = make_table(positions=1, replicates=1)
    assert by_frequency(table, ['107Ag', '197Au']) == ['197Au', '107Ag']
    assert recipe_panel('histogram', table)['value'].endswith('197Au')


def test_bar_replicate_dots_show_each_replicate_and_their_median():
    table = make_table(replicates=3, n=200)
    spec = normalise_spec({'panels': [make_panel(kind='bar', rect=[0, 0, 1, 1], value='n_elements',
                                                 agg='count', group_by='sample',
                                                 bar_rep_dots=True)]})
    fig = Figure(figsize=(8, 5))
    FigureCanvasAgg(fig)
    report = engine.render(fig, spec, table)
    assert not report.errors
    ax = fig.axes[0]
    dots = [line for line in ax.lines if line.get_marker() == 'o']
    assert len(dots) == 12
    heights = sorted({round(p.get_height()) for p in ax.patches})
    assert heights == [200]


@pytest.mark.parametrize('angle, ha', [(45, 'right'), (0, 'center'), (90, 'center'), (-30, 'left')])
def test_map_x_labels_follow_the_chosen_angle(angle, ha):
    from results.figure_builder.ui.editor import FIELDS
    assert any(f[2] == 'xtick_rotation' and 'ordered_map' in f[5] for f in FIELDS)
    table = make_table()
    spec = normalise_spec({'panels': [recipe_panel('ordered_map', table, rect=[0, 0, 1, 1],
                                                   xtick_rotation=angle)]})
    fig = Figure(figsize=(8, 6))
    FigureCanvasAgg(fig)
    engine.render(fig, spec, table)
    label = fig.axes[0].get_xticklabels()[0]
    assert label.get_rotation() % 360 == angle % 360 and label.get_ha() == ha


def test_hovering_the_map_reads_a_cell_without_a_p_value():
    from types import SimpleNamespace

    from results.figure_builder.ui import direct
    table = make_table()
    spec = normalise_spec({'panels': [recipe_panel('ordered_map', table, rect=[0, 0, 1, 1])]})
    fig = Figure(figsize=(8, 6))
    FigureCanvasAgg(fig)
    report = engine.render(fig, spec, table)
    ax = report.artists[spec['panels'][0]['id']]['ax']
    fx, fy = fig.transFigure.inverted().transform(ax.transData.transform((0, 0)))
    win = SimpleNamespace(last_fig=fig, last_report=report)
    hit = SimpleNamespace(element='plot', panel_id=spec['panels'][0]['id'])
    text = direct.readout(win, hit, fx, 1.0 - fy)
    assert 'Pos1' in text and 'particles =' in text and 'p =' not in text
