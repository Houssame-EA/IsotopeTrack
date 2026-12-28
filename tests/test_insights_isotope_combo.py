"""Isotope ratio by element combination: the finding, its figure and the shared counting band."""

from __future__ import annotations

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from results.figure_builder.core.engine import make_panel, normalise_spec, render
from results.figure_builder.core.expressions import ParticleTable
from results.insights.context import build_context, invalidate_context_cache
from results.insights.figures.build import figure_for
from results.insights.figures.context import FigureContext
from results.insights.figures.isotope_panels import (
    cut_line,
    cut_sentence,
    used_particles,
)
from results.insights.figures.layout import _lines
from results.insights.search import analyse
from results.insights.searches.isotope_combinations import (
    combination_name,
    combination_rule,
)
from results.insights.searches.isotope_values import (
    RATIO_TOP_BINS,
    ratio_cut,
    ratio_top,
)
from results.insights.suggestion import Suggestion, is_warning

OTHER = {'Zn': '66Zn', 'Fe': '56Fe', 'Cu': '63Cu'}


def particles(ratios, seed=3, n=900, stages=('Stage 6',)):
    """Pb particles whose 206Pb/207Pb depends on the other elements they carry.

    Args:
        ratios: Combination (tuple of symbols) to true 206Pb/207Pb.
    """
    rng = np.random.default_rng(seed)
    out = []
    t = 0
    for stage in stages:
        for combo, r in ratios.items():
            for _ in range(n):
                total = rng.lognormal(np.log(150 * (1.5 if combo else 1.0)), 0.7)
                share = np.array([1.0, 1.0 / r, 2.08])
                c = rng.poisson(total * share / share.sum()).astype(float)
                el = {k: v for k, v in zip(('206Pb', '207Pb', '208Pb'), c) if v > 0}
                for sym in combo:
                    el[OTHER[sym]] = float(rng.lognormal(3.5, 0.5))
                t += 1
                out.append({'source_sample': stage, 'elements': el, 'start_time': t * 1e-3,
                            'end_time': t * 1e-3 + 1e-4})
    return out


class _Scene:
    workflow_nodes = []

    def selectedItems(self):
        return []


class _Window:
    def __init__(self, pool):
        self.sample_particle_data = pool


def findings(parts):
    """The combination findings of the isotope detector over *parts*."""
    pool = {}
    for p in parts:
        pool.setdefault(p['source_sample'], []).append(
            {k: v for k, v in p.items() if k != 'source_sample'})
    invalidate_context_cache()
    ctx = build_context(_Scene(), _Window(pool))
    try:
        return [s for s in analyse(ctx, categories=['isotope'])
                if s.explain_key == 'isotope_combo']
    finally:
        invalidate_context_cache()


SHIFTED = {(): 1.16, ('Zn',): 1.10, ('Fe',): 1.16, ('Cu', 'Zn'): 1.08}


def test_combinations_with_different_ratios_make_a_card():
    """The highest and lowest combinations are named, with rules for the figure."""
    found = findings(particles(SHIFTED))
    assert len(found) == 1
    s = found[0]
    assert s.title == '206Pb/207Pb differs between particle combinations'
    assert s.elements[:2] == ('206Pb', '207Pb') and '66Zn' in s.elements
    names = [r['name'] for r in s.facts['combinations']]
    assert {'Pb only', 'Pb + Zn', 'Pb + Fe'} <= set(names)
    assert s.facts['combo_high'] in ('Pb only', 'Pb + Fe')
    assert s.facts['combo_low'] in ('Pb + Zn + Cu', 'Pb + Cu + Zn')
    assert s.facts['combo_gap'] > 0.04
    rule = next(r['when'] for r in s.facts['combinations'] if r['name'] == 'Pb + Zn')
    assert '66Zn > 0' in rule and '56Fe == 0' in rule and '63Cu == 0' in rule


def test_combinations_sharing_one_ratio_make_no_card():
    """Same isotope signature everywhere: different sizes alone do not make a finding."""
    same = {k: 1.15 for k in SHIFTED}
    assert findings(particles(same)) == []


def test_finding_seen_on_every_stage_keeps_its_facts():
    """Merging the stages' findings keeps the rules the figure needs."""
    found = findings(particles(SHIFTED, n=500, stages=('Stage 4', 'Stage 6', 'Stage 8')))
    assert found and found[0].facts.get('combinations')
    assert len(found[0].samples) == 3


def test_combination_name_and_rule():
    """Names read Pb only, Pb + Zn; rules ask for each element present or absent."""
    assert combination_name('Pb', []) == 'Pb only'
    assert combination_name('Pb', ['Zn', 'Cu']) == 'Pb + Zn + Cu'
    rule = combination_rule('206Pb', '207Pb', [('Zn', '66Zn'), ('Fe', '56Fe')], {'Zn'})
    assert rule == '206Pb > 0 and 207Pb > 0 and 66Zn > 0 and 56Fe == 0'


def story(stages=('Stage 6',)):
    parts = particles(SHIFTED, n=500, stages=stages)
    s = findings(parts)[0]
    table = ParticleTable.from_input({'type': 'multiple_sample_data', 'particle_data': parts,
                                      'sample_names': list(stages)})
    ctx = FigureContext({'counts'}, {}, {}, len(stages) > 1, len(stages),
                        present={'206Pb', '207Pb', '208Pb'}, table=table)
    return figure_for(s, ctx), table


@pytest.mark.parametrize('stages', [('Stage 6',), ('Stage 4', 'Stage 6', 'Stage 8')])
def test_figure_compares_combinations_and_draws(stages):
    """Estimate by combination first, ratio against signal with one band, all drawn."""
    spec, table = story(stages)
    first, second = spec['panels'][0], spec['panels'][1]
    assert first['kind'] == 'estimate' and first['group_by'] == 'rules'
    assert second['kind'] == 'scatter' and second['band_shared'] and second['group_by'] == 'rules'
    legend = spec['panels'][-1]['text']
    assert '✗' not in legend.split('**(a')[0]
    assert 'Pb + Zn' in legend
    fig = Figure()
    FigureCanvasAgg(fig)
    assert render(fig, spec, table).errors == {}


def test_split_three_isotope_plots_keep_their_zoom():
    """One plot per stage keeps the window framed on the values and sources."""
    spec, _t = story(('Stage 4', 'Stage 6', 'Stage 8'))
    three = [p for p in spec['panels'] if str(p.get('title', '')).startswith('Three-isotope plot')]
    assert len(three) == 3
    assert all(float(p['x_max']) < 1.1 and float(p['y_max']) < 2.4 for p in three)


def test_shared_band_is_one_band_for_all_groups():
    """band_shared draws one grey band instead of one per group."""
    parts = particles(SHIFTED, n=300)
    t = ParticleTable.from_input({'type': 'multiple_sample_data', 'particle_data': parts,
                                  'sample_names': ['Stage 6']})
    rules = [{'name': 'Zn', 'when': '66Zn > 0'}, {'name': 'No Zn', 'when': '66Zn == 0'}]
    for shared, expected in ((True, 1), (False, 2)):
        panel = make_panel(kind='scatter', x='207Pb', y='206Pb / 207Pb', log_x=True,
                           poisson_band=2.0, band_shared=shared, group_by='rules', rules=rules,
                           show_other=False, filter='206Pb > 0 and 207Pb > 0')
        spec = normalise_spec({'panels': [panel]})
        fig = Figure()
        FigureCanvasAgg(fig)
        report = render(fig, spec, t)
        bands = [line for line in report.stats if 'counting-statistics band' in line]
        assert len(bands) == expected
        if shared:
            assert bands[0].startswith('All groups: mean ratio')


def saturating(seed=5, n=4000, top=1500.0, loss=0.05):
    """Pb particles whose 206Pb loses *loss* of its counts above *top* counts."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        total = rng.lognormal(np.log(3000), 0.9)
        c = rng.poisson(total * np.array([1.0, 1 / 1.15, 2.08]) / 4.95).astype(float)
        if c[0] > top:
            c[0] *= 1 - loss
        el = {k: v for k, v in zip(('206Pb', '207Pb', '208Pb'), c) if v > 0}
        out.append({'source_sample': 'S', 'elements': el, 'start_time': i * 1e-3,
                    'end_time': i * 1e-3 + 1e-4})
    return out


def _ctx(parts):
    pool = {}
    for p in parts:
        pool.setdefault(p['source_sample'], []).append(
            {k: v for k, v in p.items() if k != 'source_sample'})
    invalidate_context_cache()
    return build_context(_Scene(), _Window(pool))


def test_saturating_biggest_particles_are_left_out():
    """A ratio falling at high signal gets an upper cut; a steady one does not."""
    try:
        cut = ratio_cut(_ctx(saturating()), '206Pb', '207Pb')
        assert cut[0] == '206Pb' and cut[2] is not None and cut[2] > cut[1]
        top = ratio_top(_ctx(saturating()), '206Pb', '207Pb')
        assert top[1] < -0.02
        steady = ratio_cut(_ctx(saturating(loss=0.0)), '206Pb', '207Pb')
        assert steady[2] is None
    finally:
        invalidate_context_cache()


def test_window_reaches_the_figure_filter():
    """The explained figure keeps only the particles inside the window."""
    s = Suggestion('t', 'r', 'isotope', 0.5, 'x', elements=('206Pb', '207Pb'),
                   facts={'ratio_cut': ('206Pb', 100.0, 850.0), 'ratio_top_shift': -0.036})
    assert used_particles(s, '206Pb', '207Pb') == ('206Pb > 0 and 207Pb > 0 and 206Pb >= 100 '
                                           'and 206Pb < 850')
    assert '-3.6% off' in cut_sentence(s)
    assert cut_line(s, '206Pb') == {'vlines': '100, 850'}
    old = Suggestion('t', 'r', 'isotope', 0.5, 'x', elements=('206Pb', '207Pb'),
                     facts={'ratio_cut': ('206Pb', 100.0)})
    assert used_particles(old, '206Pb', '207Pb') == '206Pb > 0 and 207Pb > 0 and 206Pb >= 100'



def _found(parts, categories):
    pool = {}
    for p in parts:
        pool.setdefault(p['source_sample'], []).append(
            {k: v for k, v in p.items() if k != 'source_sample'})
    invalidate_context_cache()
    try:
        return analyse(build_context(_Scene(), _Window(pool)), categories=categories)
    finally:
        invalidate_context_cache()


def test_saturation_gets_its_own_card_beside_the_ratio_cards():
    """Saturation found over all samples makes one card per ratio, covering every sample."""
    parts = saturating() + [dict(p, source_sample='T') for p in saturating(seed=9)]
    found = _found(parts, ['isotope', 'isotope_saturation'])
    sat = [s for s in found if s.explain_key == 'isotope_saturation']
    assert sat and any(s.explain_key == 'isotope' for s in found)
    s = next(x for x in sat if x.elements == ('206Pb', '207Pb'))
    assert s.title == "206Pb/207Pb: the biggest particles exceed the detector's linear range"
    assert set(s.samples) == {'S', 'T'} and 'ADC' in s.reasoning
    assert s.node_type == 'figure_builder' and is_warning(s)
    classes = s.facts['saturation_classes']
    assert len(classes) == RATIO_TOP_BINS and classes[-1]['color'] == '#dc2626'
    assert classes[0]['color'] == '#6b7280'


def test_no_saturation_card_when_the_ratio_holds():
    """A steady ratio at high signal gives no saturation card."""
    found = _found(saturating(loss=0.0), ['isotope_saturation'])
    assert [s for s in found if s.explain_key == 'isotope_saturation'] == []


def test_saturation_figure_is_a_grid_with_a_short_legend():
    """Four panels side by side in two rows, one phrase each, and the window in one line."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    parts = saturating() + [dict(p, source_sample='T') for p in saturating(seed=9)]
    s = next(x for x in _found(parts, ['isotope_saturation']) if x.elements == ('206Pb', '207Pb'))
    table = ParticleTable.from_input({'type': 'multiple_sample_data', 'particle_data': parts,
                                      'sample_names': ['S', 'T']})
    ctx = FigureContext({'counts'}, {}, {}, True, 2, present={'206Pb', '207Pb', '208Pb'},
                        table=table)
    spec = figure_for(s, ctx)
    plots, legend = spec['panels'][:-1], spec['panels'][-1]['text']
    assert [p['kind'] for p in plots] == ['estimate', 'histogram', 'bar', 'estimate']
    tops = sorted({round(p['rect'][1], 3) for p in plots})
    assert len(tops) == 2
    assert '**(a)** 206Pb/207Pb in each class of 206Pb signal.' in legend
    assert 'The full method is in the card' in legend and 'detection limit' not in legend
    fig = Figure()
    FigureCanvasAgg(fig)
    assert render(fig, spec, table).errors == {}


def test_isotope_figures_pair_their_wide_panels():
    """Many groups no longer stack an isotope story's full-width panels one per line."""
    rows = [([{'kind': 'estimate', 'group_by': 'sample'}], '', 'wide') for _ in range(4)]
    assert _lines(rows, 10) == [[0], [1], [2], [3]]
    assert _lines(rows, 10, pair_all=True) == [[0, 1], [2, 3]]
