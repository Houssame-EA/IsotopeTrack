"""Relations between two elements: slope range, fixed-ratio lines, ratio populations and their stories."""

from __future__ import annotations

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy.stats import spearmanr

from results.figure_builder.charts.xy import slope_range
from results.figure_builder.core.engine import make_panel, normalise_spec, render
from results.figure_builder.core.expressions import ParticleTable
from results.insights import evidence as ev
from results.insights.figures.build import figure_for
from results.insights.figures.context import FigureContext
from results.insights.suggestion import Suggestion

SENS = {'28Si': 6.0, '24Mg': 45.0, '56Fe': 90.0, '27Al': 70.0, '55Mn': 110.0}
EXTRA = ['139La', '140Ce', '88Sr', '137Ba', '90Zr', '48Ti', '52Cr', '60Ni', '63Cu', '66Zn']


def powder(seed=11, n=(1500, 4000), clay=(0.10, 0.22), clay_fe=(3.2, 3.2), other=False):
    """Two mineral samples: a main Si-Mg-Fe phase and an Al-bearing one with more Fe.

    Args:
        clay: Share of Al-bearing particles in each sample.
        clay_fe: Si/Fe mass ratio of the Al-bearing phase in each sample (20 in the main phase).
        other: Whether every particle also carries a heavy element making up most of its mass.
    """
    rng = np.random.default_rng(seed)
    parts = []
    for k, name in enumerate(('ASB', 'Js')):
        for i in range(n[k]):
            si = rng.lognormal(3.5, 0.9)
            if rng.random() < clay[k]:
                masses = {'28Si': si, '24Mg': si * 0.5 * rng.lognormal(0, 0.2),
                          '56Fe': si / clay_fe[k] * rng.lognormal(0, 0.25),
                          '27Al': si * 0.12 * rng.lognormal(0, 0.6)}
            else:
                masses = {'28Si': si, '24Mg': si * 0.9 * rng.lognormal(0, 0.2),
                          '56Fe': si / 20.0 * rng.lognormal(0, 0.28)}
            if other:
                masses['137Ba'] = si * 30 * rng.lognormal(0, 1.0)
            for lab in EXTRA:
                if lab not in masses and rng.random() < 0.01:
                    masses[lab] = rng.lognormal(-1.0, 0.5)
            el, mass = {}, {}
            for lab, fg in masses.items():
                c = float(rng.poisson(fg * SENS.get(lab, 80.0)))
                if c >= 6:
                    el[lab], mass[lab] = c, c / SENS.get(lab, 80.0)
            if el:
                parts.append({'source_sample': name, 'elements': el, 'element_mass_fg': mass,
                              'start_time': i * 0.012, 'end_time': i * 0.012 + 0.0006})
    return ParticleTable.from_input({'type': 'multiple_sample_data', 'particle_data': parts,
                                     'sample_names': ['ASB', 'Js']})


def one(t, figure=None, **panel):
    """Draw one panel; return its axes, artist record and report."""
    spec = normalise_spec({'figure': figure or {}, 'panels': [make_panel(**panel)]})
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    report = render(fig, spec, t)
    assert report.errors == {}
    canvas.draw()
    hd = report.artists[spec['panels'][0]['id']]
    return hd['ax'], hd, report


def context(t, quantities=('counts', 'mass')):
    """A two-group figure context over a table."""
    return FigureContext(set(quantities), table=t)


def card(key, elements, title='t'):
    """A finding of the given kind."""
    return Suggestion(title, 'r', key.split('_')[0], 0.8, 'x', elements=elements, explain_key=key)


def test_slope_range_brackets_the_truth_when_x_is_noisy():
    """A proportional relation with noise in x: y-on-x is too flat, the range still holds 1."""
    rng = np.random.default_rng(5)
    true = rng.normal(2, 0.5, 3000)
    lo, hi, cx, cy = slope_range(true + rng.normal(0, 0.3, 3000), true + rng.normal(0, 0.05, 3000))
    assert lo < 0.8 and lo < 1 < hi
    assert cx == pytest.approx(2, abs=0.05) and cy == pytest.approx(2, abs=0.05)
    exact = slope_range(true, 3 * true + 1)
    assert exact[0] == pytest.approx(3) and exact[1] == pytest.approx(3)
    assert slope_range(np.ones(10), true[:10]) is None and slope_range(true[:2], true[:2]) is None


def test_scatter_shades_the_slope_range_and_reports_it():
    """The wedge joins the legend and Statistics says whether a fixed ratio is ruled out."""
    t = powder(clay=(0.0, 0.0))
    ax, hd, report = one(t, kind='scatter', x='mass:56Fe', y='mass:28Si', log_x=True, log_y=True,
                         fit_range=True)
    label, lo, hi = hd['slope_range'][0]
    assert lo < 1 <= hi * 1.05 and lo < hi
    assert any('slope' in t.get_text() and ' to ' in t.get_text()
               for t in ax.get_legend().get_texts())
    line = next(s for s in report.stats if 'the slope lies between' in s)
    assert '(y on x)' in line and '(x on y)' in line and 'fixed ratio' in line


def test_fixed_ratio_lines_follow_the_values_asked_for():
    """`median` gives the particles' median ratio; numbers give those ratios, named in the legend."""
    t = powder()
    ax, _hd, report = one(t, kind='scatter', x='mass:56Fe', y='mass:28Si', log_x=True, log_y=True,
                          ratio_lines='median, 3.2, nonsense', ratio_lines_label='28Si/56Fe')
    labels = [x.get_text() for x in ax.get_legend().get_texts()]
    assert '$^{28}$Si/$^{56}$Fe = 3.2' in labels and sum('Si/' in x for x in labels) == 2
    lines = [ln for ln in ax.lines if len(ln.get_xdata()) == 2]
    for ln in lines:
        x, y = np.asarray(ln.get_xdata()), np.asarray(ln.get_ydata())
        assert (y / x)[0] == pytest.approx((y / x)[1])
    assert sum(s.startswith('Fixed-ratio line') for s in report.stats) == 2


def test_percent_histogram_gives_every_group_the_same_area():
    """Each group's bars add to 100 whatever its size, and the axis says so."""
    _ax, hd, _report = one(powder(), kind='histogram', value='56Fe', group_by='sample',
                           log_x=True, hist_percent=True)
    for _label, _edges, heights in hd['hist']:
        assert heights.sum() == pytest.approx(100.0, abs=0.5)
    assert hd['ax'].get_ylabel() == '% of each group'
    _ax, hd, _report = one(powder(), kind='histogram', value='56Fe', group_by='sample')
    assert hd['ax'].get_ylabel() == 'Particle count'


def test_log_axis_of_about_a_decade_gets_plain_1_2_5_ticks():
    """An axis from 0.2 to 3 is labelled 0.2, 0.5, 1, 2 instead of a lone 10⁰."""
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.set_yscale('log')
    ax.plot([1, 2], [0.2, 3.0])
    from results.figure_builder.core.axes import tidy_log_ticks
    tidy_log_ticks(ax)
    canvas.draw()
    lo, hi = ax.get_ylim()
    shown = [t.get_text() for t, v in zip(ax.get_yticklabels(), ax.get_yticks()) if lo <= v <= hi]
    assert sorted(shown, key=float) == ['0.2', '0.5', '1', '2']
    ax.set_ylim(0.01, 1000)
    canvas.draw()
    assert any('10^' in t.get_text() for t in ax.get_yticklabels())


def test_legend_entries_raise_isotopes():
    """`With 27Al` in a legend is written like the axis labels."""
    ax, _hd, _report = one(powder(), kind='histogram', value='56Fe', group_by='rules', rules=[
        {'name': 'With 27Al', 'when': '27Al > 0', 'color': '#c2410c'},
        {'name': 'Without 27Al', 'when': '27Al == 0', 'color': '#64748b'}])
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels[0].startswith('With $^{27}$Al') and labels[1].startswith('Without $^{27}$Al')


def test_network_names_sit_outside_their_nodes_and_legend_shows_only_signs_present():
    """Labels are offset from the node by its radius; no `r < 0` entry without such a link."""
    ax, hd, _report = one(powder(), kind='network', isotopes='28Si, 56Fe, 24Mg, 27Al',
                          net_r_min=0.3, log_values=True, data_type='Element Mass (fg)')
    notes = [t for t in ax.texts if getattr(t, 'xyann', None) is not None]
    assert len(notes) == 4
    assert all(np.hypot(*t.xyann) > 8 for t in notes)
    assert all('mass' not in t.get_text() for t in notes)
    assert hd['network']['edges'] and all(e[2] > 0 for e in hd['network']['edges'])
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ['r > 0']


@pytest.mark.parametrize('name, two', [('one', False), ('tails', False), ('two', True),
                                       ('close', False), ('few', False)])
def test_ratio_peaks_tells_two_populations_from_one(name, two):
    """Two well-separated peaks are found; long tails, close peaks and a tiny second one are not."""
    rng = np.random.default_rng(3)
    data = {
        'one': 10 ** rng.normal(0.1, 0.15, 3000),
        'tails': 10 ** (rng.standard_t(3, 3000) * 0.12),
        'two': np.r_[10 ** rng.normal(0.5, 0.12, 2500), 10 ** rng.normal(1.3, 0.15, 700)],
        'close': np.r_[10 ** rng.normal(0.5, 0.15, 2500), 10 ** rng.normal(0.7, 0.15, 1500)],
        'few': np.r_[10 ** rng.normal(0.5, 0.12, 2500), 10 ** rng.normal(1.3, 0.15, 100)],
    }[name]
    found = ev.ratio_peaks(data)
    assert found['two'] is two
    if two:
        assert found['centres'][0] == pytest.approx(10 ** 0.5, rel=0.05)
        assert found['centres'][1] == pytest.approx(10 ** 1.3, rel=0.05)
        assert found['shares'][0] == pytest.approx(2500 / 3200, abs=0.03)
    assert ev.ratio_peaks(data[:20]) is None


def test_correlation_with_two_ratios_names_and_colours_both():
    """Two lines in the cloud are two kinds of particles, not one correlation."""
    t = powder()
    spec = figure_for(card('correlation', ('28Si', '56Fe'), '28Si vs 56Fe'), context(t))
    assert [p['kind'] for p in spec['panels']] == ['scatter', 'histogram', 'bar', 'text']
    cloud, hist, share, text = spec['panels']
    assert cloud['rules'] == hist['rules'] and hist['y2'] == '27Al'
    split = float(cloud['rules'][0]['when'].rsplit('>= ', 1)[1].rstrip(')'))
    assert 3.2 < split < 20 and share['value'].endswith(f'>= {split:.6g}')
    assert text['text'].startswith('**28Si / 56Fe has two values in every sample: there are two kinds')
    assert 'are around 3.' in text['text'] and text['text'].endswith('also have 27Al, of the others 100%.')
    fig = Figure()
    FigureCanvasAgg(fig)
    report = render(fig, spec, t)
    assert report.errors == {}


def test_two_ratios_in_one_sample():
    """With one sample there is nothing to compare, so the panel for the samples is left out."""
    t = powder(n=(0, 4000), clay=(0.22, 0.22))
    ctx = FigureContext({'counts', 'mass'}, table=t)
    spec = figure_for(card('correlation', ('28Si', '56Fe'), '28Si vs 56Fe'), ctx)
    assert [p['kind'] for p in spec['panels']] == ['scatter', 'histogram', 'text']
    assert spec['panels'][-1]['text'].startswith('**28Si / 56Fe has two values: ')
    fig = Figure()
    FigureCanvasAgg(fig)
    assert render(fig, spec, t).errors == {}


def test_ratio_peaks_split_sits_between_the_two_centres():
    """The split falls in the valley between the two peaks, nearer the smaller, narrower one."""
    rng = np.random.default_rng(3)
    data = np.r_[10 ** rng.normal(0.5, 0.12, 2500), 10 ** rng.normal(1.3, 0.15, 700)]
    found = ev.ratio_peaks(data)
    lo, hi = found['centres']
    assert lo < found['split'] < hi
    assert 10 ** 0.8 < found['split'] < 10 ** 1.1


def test_correlation_with_one_ratio_says_it():
    """One ratio population is one kind of particle: both rise together, with the median ratio."""
    t = powder(clay=(0.0, 0.0))
    text = figure_for(card('correlation', ('28Si', '56Fe')), context(t))['panels'][-1]['text']
    assert text.startswith('**28Si and 56Fe rise together in every sample.**')
    assert float(text.split('28Si / 56Fe is ')[1].split(' ')[0]) == pytest.approx(20, rel=0.1)




def test_network_can_use_the_rank_correlation_of_the_matrix_beside_it():
    """With Spearman chosen, the links are the pairs the rank matrix shows above the threshold."""
    t = powder()
    els = ['28Si', '56Fe', '24Mg', '27Al']
    _ax, hd, _report = one(t, kind='network', isotopes=', '.join(els), net_r_min=0.5,
                           log_values=True, net_method='spearman', data_type='Element Mass (fg)')
    linked = {frozenset((els[i], els[j])) for i, j, _r, _n in hd['network']['edges']}
    amounts = {el: np.nan_to_num(t.column(f'mass:{el}')) for el in els}
    expected = set()
    for place, a in enumerate(els):
        for b in els[place + 1:]:
            both = (amounts[a] > 0) & (amounts[b] > 0)
            if both.sum() >= 10 and abs(spearmanr(amounts[a][both], amounts[b][both])[0]) >= 0.5:
                expected.add(frozenset((a, b)))
    assert linked == expected and linked


def test_scatter_writes_each_groups_median_and_fit_numbers():
    """median_lines writes one median per group; show_rho writes slope, ρ and n per fit."""
    t = powder()
    ax, _hd, _rep = one(t, kind='scatter', x='mass:56Fe', y='mass:28Si', log_x=True, log_y=True,
                        group_by='sample', median_lines=True, show_fit=True, show_rho=True)
    texts = [x.get_text() for x in ax.texts]
    assert sum(x.startswith('median ') for x in texts) == 2
    assert sum(x.startswith('slope ') and 'ρ = ' in x and 'n = ' in x for x in texts) == 2


def test_violin_on_log_axis_names_the_limit_in_its_own_units():
    """A violin drawn in log10 space still writes the detection limit as the real value."""
    t = powder()
    ax, _hd, _rep = one(t, kind='violin', value='mass:56Fe', group_by='sample', log_y=True,
                        dl_value='0.05', dl_label='MDL', marks_in_legend=True)
    texts = [x.get_text() for x in ax.get_legend().get_texts()]
    assert 'MDL (0.05)' in texts
