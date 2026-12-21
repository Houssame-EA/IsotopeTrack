"""Automatic detection limits and x range for histogram figures.

The limits are the ones the app already stores and reports for each sample
and isotope (see ``results.figure_builder.core.limits``): the net counts
limit ``LOD_MDL`` from peak detection, the MDL in mass from the ionic
calibration and the SDL in size. Moles are the MDL divided by the element's
atomic mass, as the particle moles are. Values are in the units the figure
shows.

When several samples share one panel, the highest limit is used.
"""

import numpy as np

AUTO_DL_TYPES = {
    'Counts': 'counts',
    'Element Mass (fg)': 'mass',
    'Element Moles (fmol)': 'moles',
    'Element Diameter (nm)': 'd',
}

LOW_PAD = 0.8
HIGH_PAD = 1.25


def supports_auto_dl(data_type):
    """True when a per-isotope detection limit can be drawn for this data type."""
    return data_type in AUTO_DL_TYPES


def member_samples(input_data):
    """Return ``{panel_name: [source samples]}`` for a histogram input.

    A single sample is one panel; summed replicates are one panel made of
    several samples; a multi-sample input has one panel per sample.
    """
    if not input_data:
        return {}
    if input_data.get('type') == 'multiple_sample_data':
        names = input_data.get('sample_names') or []
        return {sn: [sn] for sn in names}
    name = input_data.get('sample_name')
    if not name:
        return {}
    reps = input_data.get('replicate_samples') or []
    if input_data.get('sum_replicates') and reps:
        return {name: list(reps)}
    return {name: [name]}


def _labels(input_data):
    """Isotope labels present in the particles of the input."""
    out = set()
    for p in input_data.get('particle_data') or ():
        out.update((p.get('elements') or {}).keys())
    return sorted(out)


def _stored_limits(window, samples, labels, kind):
    """``{label: {sample: limit}}`` of one kind, in the app's display units."""
    from results.figure_builder.core.limits import detection_limits as read_limits
    from results.figure_builder.core.limits import isotope_keys
    from utils.unit import units
    found = read_limits(window, samples, labels)
    out = {}
    if kind == 'moles':
        keys = isotope_keys(window, labels)
        table = getattr(window, 'periodic_table_info', None)
        for label, per in found.items():
            key = keys.get(label)
            if not key or 'mass' not in per:
                continue
            symbol, mass = key.split('-')
            atomic = None
            if table is not None and hasattr(table, 'get_mass_by_element'):
                try:
                    atomic = table.get_mass_by_element(symbol)
                except Exception:
                    atomic = None
            atomic = atomic or float(mass)
            out[label] = {s: units.convert(v / atomic, 'moles') for s, v in per['mass'].items()}
        return out
    convert = {'mass': 'mass', 'd': 'diameter'}.get(kind)
    for label, per in found.items():
        values = per.get(kind)
        if not values:
            continue
        out[label] = ({s: units.convert(v, convert) for s, v in values.items()}
                      if convert else dict(values))
    return out


def detection_limits(input_data, data_type):
    """Per-panel detection limits in the figure's units.

    Returns:
        dict: ``{panel_name: {isotope_label: limit}}``; the highest limit of
        the panel's samples is kept, and isotopes without a stored limit are
        left out.
    """
    if not supports_auto_dl(data_type) or not input_data:
        return {}
    window = input_data.get('parent_window')
    if window is None:
        return {}
    panels = member_samples(input_data)
    samples = sorted({s for members in panels.values() for s in members})
    labels = _labels(input_data)
    if not samples or not labels:
        return {}
    per_label = _stored_limits(window, samples, labels, AUTO_DL_TYPES[data_type])
    out = {}
    for panel, members in panels.items():
        limits = {}
        for label, per_sample in per_label.items():
            values = [per_sample[s] for s in members
                      if s in per_sample and per_sample[s] and np.isfinite(per_sample[s])
                      and per_sample[s] > 0]
            if values:
                limits[label] = float(max(values))
        if limits:
            out[panel] = limits
    return out


def highest_limits(per_panel):
    """Combine per-panel limits into one dict, keeping the highest per isotope."""
    out = {}
    for limits in (per_panel or {}).values():
        for label, value in limits.items():
            if value > out.get(label, 0.0):
                out[label] = value
    return out


def auto_x_range(values, limits=(), log_x=True):
    """Default x range for a histogram, in data units.

    The range covers every particle and always includes the detection
    limits, with a small margin. On a linear axis it starts at zero.

    Returns:
        tuple: ``(low, high, n_outside)`` (``n_outside`` is always 0), or
        None when there is nothing to show.
    """
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr) & (arr > 0)]
    dls = [float(v) for v in limits if v is not None and np.isfinite(v) and v > 0]
    if arr.size == 0:
        return None
    v_lo, v_hi = float(arr.min()), float(arr.max())
    if log_x:
        low = min([v_lo] + dls) * LOW_PAD
        high = max([v_hi] + dls) * HIGH_PAD
    else:
        low = 0.0
        high = max([v_hi] + dls) * 1.05
    if not high > low:
        return None
    return float(low), float(high), 0
