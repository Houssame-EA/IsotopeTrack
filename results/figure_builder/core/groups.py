"""The groups of a panel and the values that belong to each."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from results.figure_builder.core.colors import panel_palette
from results.figure_builder.core.expressions import (
    UNCLASSIFIED,
    ExpressionError,
    ParticleTable,
    evaluate,
    pretty,
)
from results.figure_builder.core.spec import OTHER_COLOR
from results.figure_builder.core.values import (
    finite_mask,
    float_or_none,
    nonzero_mask,
    trim_bounds,
)
from results.figures.base.names import chosen_number
from utils.unit import units


@dataclass
class Group:
    """A subset of particles drawn with one colour.

    Attributes:
        key: Stable identity (sample name, class or rule name).
        label: What legends and tick labels show (user-renamable).
        mask: Boolean particle mask.
        color: Matplotlib colour.
    """

    key: str
    label: str
    mask: np.ndarray
    color: str

    @property
    def name(self) -> str:
        """Display name (alias of ``label``)."""
        return self.label


def candidate_groups(panel: dict, table: ParticleTable) -> list[Group]:
    """Every group the panel's grouping produces, before hiding and reordering."""
    n = len(table)
    base = np.ones(n, dtype=bool)
    if (panel.get('filter') or '').strip():
        base &= evaluate(panel['filter'], table, as_mask=True)
    saturation = float_or_none(panel.get('saturation'))
    if saturation and saturation > 0 and n:
        base &= table.column('max_counts') < saturation
    only = str(panel.get('type_only') or '').strip()
    if only and n:
        from results.figure_builder.core.types import table_types
        definition = panel.get('types') or {}
        names = [str(t.get('name')) for t in definition.get('types') or []]
        if only not in names:
            raise ExpressionError(f"Particle type '{only}' is not defined for this panel")
        base &= table_types(table, definition) == names.index(only)
    pal = panel_palette(panel)
    mode = panel.get('group_by', 'none')
    groups: list[Group] = []
    if mode == 'sample':
        for i, s in enumerate(table.samples()):
            groups.append(Group(str(s), (panel.get('_names') or {}).get(s, str(s)), base & table.having('sample', s), pal[i % len(pal)]))
    elif mode == 'cluster':
        names = table.clusters()
        if not names:
            raise ExpressionError('No clusters here; connect this node behind a Clustering node')
        for i, c in enumerate(names):
            color = OTHER_COLOR if c == UNCLASSIFIED else pal[i % len(pal)]
            groups.append(Group(c, c, base & table.having('cluster', c), color))
    elif mode == 'class':
        for i, c in enumerate(table.classes()):
            color = table.class_colors.get(c) or (
                OTHER_COLOR if c == 'Unclassified' else pal[i % len(pal)])
            groups.append(Group(str(c), str(c), base & table.having('class', c), color))
    elif mode == 'rules':
        remaining = base.copy()
        for i, rule in enumerate(panel.get('rules') or []):
            when = (rule.get('when') or '').strip()
            if not when:
                continue
            m = remaining & evaluate(when, table, as_mask=True)
            remaining &= ~m
            name = rule.get('name') or when
            groups.append(Group(name, name, m, rule.get('color') or pal[i % len(pal)]))
        if panel.get('show_other', True):
            other = panel.get('other_label') or 'Other'
            groups.append(Group('__other__', other, remaining, OTHER_COLOR))
    elif mode == 'types':
        from results.figure_builder.core.types import table_types
        definition = panel.get('types') or {}
        if not definition.get('types'):
            raise ExpressionError('No particle types are defined for this panel; they come from '
                                  'an Insights particle-type card')
        which = table_types(table, definition)
        for i, t in enumerate(definition['types']):
            name = str(t.get('name') or f'Type {i + 1}')
            groups.append(Group(name, name, base & (which == i), t.get('color') or pal[i % len(pal)]))
        if panel.get('show_other', True):
            other = panel.get('other_label') or 'No type'
            groups.append(Group('__other__', other, base & (which < 0), OTHER_COLOR))
    elif mode == 'size':
        groups.extend(size_groups(table, base))
    else:
        groups.append(Group('__all__', 'All particles', base, panel.get('color') or pal[0]))
    return groups


SIZE_COLORS = ('#93c5fd', '#3b82f6', '#1e3a8a')
"""Light to dark blue for small, medium and large particles."""


def particle_amount(table) -> tuple[np.ndarray, str]:
    """Total amount of each particle, in mass (fg) when calibrated, otherwise in counts."""
    if not len(table):
        return np.zeros(0), 'counts'
    mass = table.view('mass').column('total')
    if np.any(mass > 0):
        return mass, units.unit('mass')
    return table.view('counts').column('total'), 'counts'


def size_groups(table, base) -> list[Group]:
    """Split particles into thirds of their total amount: small, medium and large.

    The cuts are the 33rd and 67th percentiles of the particles in *base*,
    so each class holds about a third of them. Labels quote the cuts in fg,
    or in counts when no mass calibration is available.
    """
    amount, unit = particle_amount(table)
    usable = base & (amount > 0)
    if int(usable.sum()) < 3:
        return [Group('__all__', 'All particles', base, SIZE_COLORS[1])]
    lo, hi = np.percentile(amount[usable], [100 / 3, 200 / 3])
    low, high = (chosen_number(cut, 'counts' if unit == 'counts' else 'mass', f'{float(f"{cut:.3g}"):g}') for cut in (lo, hi))
    return [
        Group('small', f'Small (< {low} {unit})', usable & (amount < lo), SIZE_COLORS[0]),
        Group('medium', f'Medium ({low}–{high} {unit})',
              usable & (amount >= lo) & (amount < hi), SIZE_COLORS[1]),
        Group('large', f'Large (≥ {high} {unit})', usable & (amount >= hi), SIZE_COLORS[2]),
    ]


def resolve_groups(panel: dict, table: ParticleTable) -> list[Group]:
    """Split the particles into the panel's groups, applying user overrides.

    The panel filter is applied first. Rule groups use first-match-wins, so
    "points below this threshold" and "everything else" never overlap.
    Per-group colours, display names, hidden groups and order chosen in the
    Groups tab are applied last.
    """
    groups = candidate_groups(panel, table)
    colors = panel.get('group_colors') or {}
    labels = panel.get('group_labels') or {}
    hidden = set(panel.get('hidden_groups') or [])
    order = list(panel.get('group_order') or [])
    single = panel.get('group_by', 'none') == 'none'
    out = []
    for g in groups:
        if g.key in hidden:
            continue
        if g.key in colors and not single:
            g.color = colors[g.key]
        if labels.get(g.key):
            g.label = labels[g.key]
        out.append(g)
    if order:
        rank = {k: i for i, k in enumerate(order)}
        out.sort(key=lambda g: rank.get(g.key, len(rank)))
    return out


GROUP_SORTS = {'none': 'As listed', 'median_desc': 'Largest median first',
               'median_asc': 'Smallest median first', 'count_desc': 'Most particles first',
               'alpha': 'Alphabetical'}
"""Automatic orders for groups along a category axis."""


def sort_pairs(pairs, how):
    """Sort ``[(group, values, ...), ...]`` by one of :data:`GROUP_SORTS`."""
    if how == 'median_desc':
        return sorted(pairs, key=lambda gv: -np.median(gv[1]) if gv[1].size else np.inf)
    if how == 'median_asc':
        return sorted(pairs, key=lambda gv: np.median(gv[1]) if gv[1].size else np.inf)
    if how == 'count_desc':
        return sorted(pairs, key=lambda gv: -gv[1].size)
    if how == 'alpha':
        return sorted(pairs, key=lambda gv: str(gv[0].label).lower())
    return list(pairs)


def value_groups(panel, table, with_weights=False, with_masks=False):
    """Evaluate ``value`` and split it by group, dropping non-finite values.

    The panel's percentile trim, minimum group size and automatic order are
    applied here, so every chart built on it behaves the same way. With
    ``with_weights`` each item is ``(group, values, weights)``, the weights
    being particles per mL when the panel counts in that unit. With
    ``with_masks`` each item is ``(group, values, mask)``, the mask picking
    those values' particles out of the table.
    """
    if not (panel.get('value') or '').strip():
        raise ExpressionError('Set the Value expression')
    v = evaluate(panel['value'], table)
    log = panel.get('log_y') if panel.get('kind') in ('box', 'violin', 'bar', 'strip') else panel.get('log_x')
    out = []
    nz = nonzero_mask(panel, v)
    min_n = int(float_or_none(panel.get('min_count')) or 0)
    w_all = particle_weights(panel, table) if with_weights else None
    nz = nz & finite_mask(v, log_flags=(log,))
    for g in resolve_groups(panel, table):
        m = g.mask & nz
        b = trim_bounds(v[m], panel.get('trim_pct'))
        if b is not None:
            m &= (v >= b[0]) & (v <= b[1])
        if min_n and int(m.sum()) < min_n:
            m = np.zeros_like(m)
        if with_masks:
            out.append((g, v[m], m))
        else:
            out.append((g, v[m], w_all[m]) if with_weights else (g, v[m]))
    return sort_pairs(out, panel.get('sort_groups') or 'none')


def particle_weights(panel, table, mask=None):
    """Weight of each particle when counting: 1, or its particles-per-mL factor."""
    if panel.get('per_ml') and len(table):
        w = np.asarray(table.column('per_ml'), dtype=float)
    else:
        w = np.ones(len(table), dtype=float)
    return w if mask is None else w[mask]


def item_label(panel: dict, expr: str, table: ParticleTable, style: str,
               short: bool = False) -> str:
    """Display name of an isotope or expression, honouring the panel's renames.

    ``short`` drops the quantity and unit (used for matrix tick labels).
    """
    custom = (panel.get('item_labels') or {}).get(expr)
    return custom if custom else pretty(expr, table, style, with_unit=not short)


def item_exprs(panel: dict, table: ParticleTable) -> list[str]:
    """Expressions listed in the panel's ``isotopes`` field, or every isotope."""
    from results.figure_builder.core.expressions import split_list
    exprs = split_list(panel.get('isotopes') or '')
    return exprs or list(table.labels)


def base_mask(panel: dict, table: ParticleTable) -> np.ndarray:
    """Particles kept by the panel filter and visible groups."""
    mask = np.zeros(len(table), dtype=bool)
    for g in resolve_groups(panel, table):
        mask |= g.mask
    return mask
