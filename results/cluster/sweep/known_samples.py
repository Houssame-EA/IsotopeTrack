"""What is known to be in a sample, and which particles it stands for."""

from __future__ import annotations

import re

import numpy as np
from sklearn.metrics import (
    adjusted_mutual_info_score,
    adjusted_rand_score,
    fowlkes_mallows_score,
    homogeneity_completeness_v_measure,
    normalized_mutual_info_score,
)


def v_measure(truth, pred):
    """V-measure (harmonic mean of homogeneity and completeness)."""
    return float(homogeneity_completeness_v_measure(truth, pred)[2])


def homogeneity(truth, pred):
    """Homogeneity score: each cluster contains a single truth class."""
    return float(homogeneity_completeness_v_measure(truth, pred)[0])


def completeness(truth, pred):
    """Completeness score: each truth class falls into a single cluster."""
    return float(homogeneity_completeness_v_measure(truth, pred)[1])


EXTERNAL_METRICS = {
    'ARI': {
        'display': 'Adjusted Rand Index',
        'func': lambda t, p: float(adjusted_rand_score(t, p)),
        'direction': 'max', 'range': (-0.5, 1.0),
    },
    'AMI': {
        'display': 'Adjusted Mutual Information',
        'func': lambda t, p: float(adjusted_mutual_info_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'NMI': {
        'display': 'Normalized Mutual Information',
        'func': lambda t, p: float(normalized_mutual_info_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'V-measure': {
        'display': 'V-measure',
        'func': v_measure,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'Homogeneity': {
        'display': 'Homogeneity',
        'func': homogeneity,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'Completeness': {
        'display': 'Completeness',
        'func': completeness,
        'direction': 'max', 'range': (0.0, 1.0),
    },
    'FMI': {
        'display': 'Fowlkes-Mallows Index',
        'func': lambda t, p: float(fowlkes_mallows_score(t, p)),
        'direction': 'max', 'range': (0.0, 1.0),
    },
}


DEFAULT_EXTERNAL_METRICS = ['ARI', 'AMI', 'V-measure']


PRIMARY_EXTERNAL_METRIC = 'ARI'


OTHER_LABEL_NAME = 'other'


DEFAULT_COMPOSITION_TOL = 10.0


_TOL_RE = re.compile(r'\s*[~±]\s*([0-9]*\.?[0-9]+)\s*%?\s*$')


def parse_components(text):
    """Parse a component string into ``[(name, [elements], spec), ...]``.

    Groups are separated by ``;`` or newlines.  Within a group, elements may be
    joined with ``+`` (``Fe+Ni+Co``) or written fused (``FeNiCo``, split on
    capital-letter boundaries).  ``Name=El1+El2`` gives an explicit label; for a
    fused token the label is kept exactly as typed.

    An element token may carry a **target percentage** written after a colon,
    and the group may end with a tolerance in percentage points::

        AgAu(1) = 107Ag:80 + 197Au:20 ~5
        AgAu(2) = 107Ag:50 + 197Au:50 ~5

    This is what lets two standards made of the same elements stay separate:
    without percentages both entries describe the identical elemental
    combination and only one of them can survive :func:`resolve_components`.
    Targets are normalised to sum to 100, so ``Ag:8+Au:2`` means the same thing
    as ``Ag:80+Au:20``.  When no tolerance is written,
    :data:`DEFAULT_COMPOSITION_TOL` applies.  An unreadable percentage degrades
    that one token to presence-only rather than dropping the element.

    Args:
        text (str): The raw components field.

    Returns:
        list[tuple[str, list[str], dict | None]]: Ordered component definitions.
        ``spec`` is None for a presence-only component, otherwise
        ``{'targets': {token: percent}, 'tol': float, 'raw_sum': float}``.
    """
    comps = []
    raw = [c.strip() for c in re.split(r'[;\n]', text) if c.strip()]
    for token in raw:
        name = None
        body = token
        if '=' in token:
            name, body = token.split('=', 1)
            name = name.strip()
            body = body.strip()

        tol = None
        m = _TOL_RE.search(body)
        if m:
            tol = float(m.group(1))
            body = body[:m.start()].strip()

        if '+' in body or ':' in body:
            parts = [e.strip() for e in body.split('+') if e.strip()]
        else:
            parts = re.findall(r'\d*[A-Z][a-z]?', body)
            if not parts:
                parts = [body]

        elems, targets = [], {}
        for part in parts:
            if ':' in part:
                tok, pct = part.split(':', 1)
                tok = tok.strip()
                try:
                    targets[tok] = float(pct.strip().rstrip('%'))
                except ValueError:
                    pass
                elems.append(tok)
            else:
                elems.append(part)
        elems = [e for e in elems if e]

        spec = None
        if targets:
            raw_sum = float(sum(targets.values()))
            if raw_sum > 0:
                targets = {k: v / raw_sum * 100.0 for k, v in targets.items()}
            spec = {'targets': targets,
                    'tol': DEFAULT_COMPOSITION_TOL if tol is None else tol,
                    'raw_sum': raw_sum}

        if name is None:
            name = body
        comps.append((name, elems, spec))
    return comps


def _element_symbol(label):
    """Bare element symbol from a column or component token.

    ``107Ag`` -> ``Ag``, ``48Ti`` -> ``Ti``, ``Ce`` -> ``Ce``.

    Args:
        label (str): A column name or a component's element token.

    Returns:
        str: The element symbol, or the stripped input when none is found.
    """
    import re
    m = re.search(r'[A-Z][a-z]?', str(label))
    return m.group(0) if m else str(label).strip()


def resolve_components(components, elements):
    """Match parsed components to data columns and report what was dropped.

    A component's element tokens are matched to columns first by exact name
    (``107Ag`` to a ``107Ag`` column) and otherwise by bare symbol (``Ag`` to
    whichever silver column comes first), so isotope prefixes are optional.

    Three things cause a component — or part of one — to be discarded, and every
    one of them is recorded rather than applied silently:

    * an element token that matches no column in the data;
    * a component whose name was already used by an earlier entry;
    * a component whose element set is identical to an earlier component's **and
      neither declares target percentages**, since presence matching alone could
      never separate the two.

    Two components *may* share an element set when both declare percentages —
    that is how ``AgAu(1)`` and ``AgAu(2)`` coexist.  If one of a colliding pair
    declares percentages and the other does not, the bare one is rejected: it
    would swallow every particle of that combination before the composition
    stage ever ran.

    Args:
        components (list[tuple]): Output of :func:`parse_components`. Entries may
            be ``(name, elements)`` or ``(name, elements, spec)``; a 2-tuple is
            treated as presence-only.
        elements (list[str]): Active element column names.

    Returns:
        dict: ``{'names', 'colsets', 'specs', 'unknown_elements',
            'duplicate_names', 'duplicate_sets', 'empty_components',
            'partial_percentages', 'renormalised', 'issues'}``.  ``names``,
        ``colsets`` and ``specs`` are the accepted components, aligned; a
        ``specs`` entry is None for a presence-only component, otherwise
        ``{'targets': {column_index: percent}, 'tol': float}``.  ``issues`` is a
        list of human-readable strings suitable for showing under the input
        field.
    """
    elem_index = {e: i for i, e in enumerate(elements)}
    sym_index = {}
    for i, e in enumerate(elements):
        sym_index.setdefault(_element_symbol(e), i)

    names, colsets, specs = [], [], []
    unknown_elements, duplicate_names = [], []
    duplicate_sets, empty_components = [], []
    partial_percentages, renormalised = [], []
    seen_sets = {}

    for entry in components:
        if len(entry) >= 3:
            name, elems, spec = entry[0], entry[1], entry[2]
        else:
            name, elems, spec = entry[0], entry[1], None
        present, missing = [], []
        token_col = {}
        for e in elems:
            if e in elem_index:
                present.append(e)
                token_col[e] = elem_index[e]
            elif _element_symbol(e) in sym_index:
                col = sym_index[_element_symbol(e)]
                present.append(elements[col])
                token_col[e] = col
            else:
                missing.append(e)
        if not present:
            empty_components.append(name)
            continue
        if name in names:
            duplicate_names.append(name)
            continue
        cols = frozenset(elem_index[c] for c in present)
        prior = seen_sets.get(cols)
        if prior is not None and not (prior['spec'] and spec):
            duplicate_sets.append((name, prior['name']))
            continue
        for e in missing:
            if e not in unknown_elements:
                unknown_elements.append(e)

        resolved_spec = None
        if spec:
            targets = {}
            for tok, pct in spec.get('targets', {}).items():
                col = token_col.get(tok)
                if col is None:
                    col = elem_index.get(tok)
                    if col is None and _element_symbol(tok) in sym_index:
                        col = sym_index[_element_symbol(tok)]
                if col is not None and col in cols:
                    targets[col] = float(pct)
            uncovered = sorted(cols - set(targets))
            if uncovered:
                partial_percentages.append(
                    (name, [elements[c] for c in uncovered]))
                for c in uncovered:
                    targets[c] = 0.0
            raw_sum = float(spec.get('raw_sum') or 0.0)
            if raw_sum > 0 and abs(raw_sum - 100.0) > 0.5:
                renormalised.append((name, raw_sum))
            resolved_spec = {'targets': targets,
                             'tol': float(spec.get('tol',
                                                   DEFAULT_COMPOSITION_TOL))}

        seen_sets[cols] = {'name': name, 'spec': resolved_spec}
        names.append(name)
        colsets.append(cols)
        specs.append(resolved_spec)

    def _join(items):
        """Quote and comma-join a list of tokens for a message."""
        return ", ".join("'%s'" % i for i in items)

    issues = []
    if empty_components:
        issues.append("%s not in your data (ignored)" % _join(empty_components))
    if unknown_elements:
        issues.append("element%s %s not in your data (dropped from their group)"
                      % ('' if len(unknown_elements) == 1 else 's',
                         _join(unknown_elements)))
    if duplicate_names:
        issues.append("%s listed twice (ignored)" % _join(duplicate_names))
    if duplicate_sets:
        issues.append("; ".join(
            "'%s' has the same elements as '%s' with no percentages to tell "
            "them apart (ignored)" % (dup, first)
            for dup, first in duplicate_sets))
    if partial_percentages:
        issues.append("; ".join(
            "'%s' gives no percentage for %s (treated as 0%%)"
            % (nm, _join(cols)) for nm, cols in partial_percentages))
    if renormalised:
        issues.append("; ".join(
            "'%s' percentages sum to %g, rescaled to 100" % (nm, s)
            for nm, s in renormalised))
    return {
        'names': names,
        'colsets': colsets,
        'specs': specs,
        'composition_count': len([s for s in specs if s]),
        'unknown_elements': unknown_elements,
        'duplicate_names': duplicate_names,
        'duplicate_sets': duplicate_sets,
        'empty_components': empty_components,
        'partial_percentages': partial_percentages,
        'renormalised': renormalised,
        'issues': issues,
    }


def build_ground_truth(raw_matrix, elements, components, other_flags=None,
                       presence_threshold=0.0, composition_matrix=None):
    """Assign each particle to a named component or to ``"other"``.

    Matching runs in two stages.

    **Stage one — elemental combination.** The set of elements actually present
    in a particle must equal the set of elements named by the component.  This is
    what makes single-metal and alloy standards separable — ``107Ag`` matches
    particles carrying silver and nothing else, while ``107Ag+197Au`` matches
    particles carrying both.  An element counts as present when its share of that
    particle's total signal reaches ``presence_threshold``; the default of 0
    accepts any non-zero value.

    **Stage two — composition.** When several components claim the same elemental
    combination, every one of them declares target percentages (see
    :func:`parse_components`), and each particle in that combination goes to the
    nearest target — provided it lies inside that component's tolerance.  The
    distance is the largest absolute deviation, in percentage points, across the
    component's elements, so ``~5`` reads as "every element within 5 points of
    its target".  Percentages are taken over the component's **own** elements
    only, renormalised to 100, so a trace of an unrelated element cannot shift
    an alloy's ratio.  A particle inside no candidate's tolerance becomes
    ``"other"`` rather than being forced into the closer of two wrong answers.

    Particles matching no component — and particles with no signal — become
    ``"other"``.  An optional boolean ``other_flags`` mask forces rows to
    ``"other"`` regardless of composition; this is where a future
    coincidence/outlier tag plugs in.  Nothing is dropped.

    Args:
        raw_matrix (np.ndarray): Pre-scaling matrix ``(n_particles, n_elements)``
            of non-negative element intensities, used for presence matching.
        elements (list[str]): Column names aligned to ``raw_matrix`` columns.
        components (list[tuple]): Output of :func:`parse_components`.
        other_flags (np.ndarray or None): Optional boolean mask forcing rows to
            ``"other"``.
        presence_threshold (float): Minimum fraction (0–1) of a particle's total
            signal an element must carry to count as present.
        composition_matrix (np.ndarray or None): Matrix the stage-two
            percentages are computed from, same shape as ``raw_matrix``. Pass the
            element-mass matrix so targets read as mass %. Defaults to
            ``raw_matrix``, in which case they read as signal %.

    Returns:
        dict: ``{'labels', 'names', 'name_to_id', 'other_id', 'counts',
                 'unmatched', 'specs', 'composition_basis',
                 'outside_tolerance'}``. ``outside_tolerance`` counts particles
        sent to ``"other"`` by stage two alone.
    """
    resolved = resolve_components(components, elements)
    comp_names = resolved['names']
    comp_colsets = resolved['colsets']
    comp_specs = resolved.get('specs') or [None] * len(comp_names)

    names = comp_names + [OTHER_LABEL_NAME]
    name_to_id = {n: i for i, n in enumerate(names)}
    other_id = name_to_id[OTHER_LABEL_NAME]

    n = raw_matrix.shape[0]
    outside = 0
    basis = 'none'

    if n == 0 or raw_matrix.shape[1] == 0:
        labels = np.full(n, other_id, dtype=int)
    else:
        m = np.asarray(raw_matrix, dtype=float)
        m = np.where(np.isfinite(m) & (m > 0), m, 0.0)
        totals = m.sum(axis=1)
        with np.errstate(invalid='ignore', divide='ignore'):
            frac = np.where(totals[:, None] > 0, m / totals[:, None], 0.0)
        thr = max(float(presence_threshold), 0.0)
        mask = (m > 0) & (frac >= thr) if thr > 0 else (m > 0)
        empty = (~mask.any(axis=1)) & (totals > 0)
        if empty.any():
            mask[empty, np.argmax(m[empty], axis=1)] = True

        set_to_ids = {}
        for cid, cols in enumerate(comp_colsets):
            set_to_ids.setdefault(cols, []).append(cid)
        set_to_id = {cols: ids[0] for cols, ids in set_to_ids.items()}

        patterns, inverse = np.unique(mask, axis=0, return_inverse=True)
        pat_ids = np.array(
            [set_to_id.get(frozenset(np.flatnonzero(row).tolist()), other_id)
             for row in patterns], dtype=int)
        labels = pat_ids[inverse.ravel()]
        labels[totals <= 0] = other_id

        if any(comp_specs):
            cm = m if composition_matrix is None else np.asarray(
                composition_matrix, dtype=float)
            if cm.shape != m.shape:
                cm, basis = m, 'presence matrix (shape mismatch)'
            else:
                cm = np.where(np.isfinite(cm) & (cm > 0), cm, 0.0)
                basis = ('presence matrix' if composition_matrix is None
                         else 'supplied matrix')
                if not cm.any():
                    cm, basis = m, 'presence matrix (supplied was empty)'

            for cols, cands in set_to_ids.items():
                specced = [c for c in cands if comp_specs[c]]
                if not specced:
                    continue
                rows = np.flatnonzero(np.isin(labels, cands))
                if rows.size == 0:
                    continue
                idx = sorted(cols)
                sub = cm[np.ix_(rows, idx)]
                sub_tot = sub.sum(axis=1)
                with np.errstate(invalid='ignore', divide='ignore'):
                    pct = np.where(sub_tot[:, None] > 0,
                                   sub / np.where(sub_tot[:, None] > 0,
                                                  sub_tot[:, None], 1.0) * 100.0,
                                   np.nan)
                best = np.full(rows.size, other_id, dtype=int)
                best_dev = np.full(rows.size, np.inf)
                for c in specced:
                    tgt = np.array([comp_specs[c]['targets'].get(col, 0.0)
                                    for col in idx], dtype=float)
                    dev = np.max(np.abs(pct - tgt[None, :]), axis=1)
                    take = (np.isfinite(dev)
                            & (dev <= float(comp_specs[c]['tol']))
                            & (dev < best_dev))
                    best[take] = c
                    best_dev[take] = dev[take]
                labels[rows] = best
                outside += int(np.sum(best == other_id))
    labels = np.asarray(labels, dtype=int)

    if other_flags is not None:
        labels[np.asarray(other_flags, dtype=bool)] = other_id

    counts = {nm: int(np.sum(labels == name_to_id[nm])) for nm in names}
    return {
        'labels': labels,
        'names': names,
        'name_to_id': name_to_id,
        'other_id': other_id,
        'counts': counts,
        'unmatched': counts[OTHER_LABEL_NAME],
        'specs': comp_specs,
        'composition_basis': basis,
        'outside_tolerance': outside,
        'issues': resolved['issues'],
    }
