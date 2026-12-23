"""The detector linear-range filter applied to a project's samples.

:class:`SaturationFilter` keeps the filter's settings, works out each
isotope's count limit per sample and moves the particles of events above the
limit out of the detection results, and back again. The limits and windows
are computed in :mod:`core.detection.saturation`; its button, menu and
settings dialog are in :mod:`ui.dialogs.saturation`.
"""
from __future__ import annotations

import logging
import weakref

import numpy as np
from PySide6.QtCore import QSettings

from core.detection.saturation import (
    REF_ACCUMULATIONS,
    above_limit,
    find_saturation_windows,
    particle_apex_time,
    day_factor,
    isotope_pairs,
    linear_limit,
    overlaps_windows,
    pair_limit,
    run_accumulations,
    run_period_ns,
    split_by_windows,
)
from core.model import ParticleTable

_itk_log = logging.getLogger("IsotopeTrack.app.saturation")

SETTINGS_KEYS = {
    "highlight": ("filters/saturation_highlight", True),
}
"""Each setting saved for the next sessions -> (QSettings key, default)."""

WINDOW_ATTRIBUTES = {
    "saturation_filter_enabled": "enabled",
    "saturation_highlight": "highlight",
    "saturation_remove": "remove",
    "saturation_limit_overrides": "overrides",
}
"""The main window's setting attributes -> :class:`SaturationFilter` fields."""

SOURCE_EQUATION = "equation"
SOURCE_TYPED = "typed"
SOURCE_NONE = "none"


def isotope_label(key):
    """Name under which an isotope's typed limit is saved, e.g. ``'Pb-207.9767'``.

    Args:
        key (tuple): ``(element, mass)``.

    Returns:
        str: Label.
    """
    element, mass = key
    return f"{element}-{float(mass):.4f}"


def isotope_text(key):
    """Short isotope name, e.g. ``'208Pb'``.

    Args:
        key (tuple): ``(element, mass)``.

    Returns:
        str: Name.
    """
    element, mass = key
    return f"{round(float(mass))}{element}"


CHANNEL_MATCH_DA = 0.3


def _closest(masses, target, tol=CHANNEL_MATCH_DA):
    best = None
    for m in masses:
        try:
            d = abs(float(m) - float(target))
        except (TypeError, ValueError):
            continue
        if d <= tol and (best is None or d < best[0]):
            best = (d, m)
    return None if best is None else best[1]


def _sort_by_left(particles):
    particles.sort(key=lambda p: p.get('left_idx', 0) if p else 0)
    return particles


def _in_time_order(*parts):
    """Several groups of particles as one table, by their start time."""
    table = ParticleTable.joined([ParticleTable.of(part) for part in parts])
    return table.take(np.argsort(table.scalar('start_time'), kind='stable'))


class SaturationFilter:
    """Settings and actions of the linear-range filter of one main window.

    The filter works on the window's per-sample data (detected peaks, run
    info, stored spectra, time arrays and the filter's own per-sample
    stores) and on the current sample's multi-element particles.

    Attributes:
        enabled (bool): Whether the filter is on.
        highlight (bool): Whether particles above the limit are highlighted in the plot.
        remove (bool): True to remove events above the limit on all isotopes
            and take their time out; False to keep them and only highlight them.
        overrides (dict): Typed limits, ``{isotope label: counts per point}``.
    """

    def __init__(self, window):
        """Create the filter of *window*, off, with the saved settings.

        Args:
            window: The main window whose samples the filter works on.
        """
        self._window_ref = weakref.ref(window)
        self.enabled = False
        self.highlight = True
        self.remove = True
        self.overrides = {}
        self._triggers = {}
        self._factor_cache = None
        self.load_settings()

    @property
    def _window(self):
        """The main window, held weakly so the filter never keeps a closed window alive."""
        return self._window_ref()

    def load_settings(self):
        """Read the saved settings; a missing one keeps its default."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        key, default = SETTINGS_KEYS["highlight"]
        self.highlight = settings.value(key, default, type=bool)

    def save_settings(self):
        """Save the settings for the next sessions."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        for field, (key, _default) in SETTINGS_KEYS.items():
            settings.setValue(key, getattr(self, field))

    def _isotope_table(self):
        try:
            from utils.interference_detection import default_elements, isotope_table
            return isotope_table(default_elements())
        except Exception:
            _itk_log.exception("Handled exception reading the natural isotope table")
            return {}

    def _channel(self, sample_name, mass):
        """Signal of one mass in a sample: selected, deselected this session, or stored reserve.

        Args:
            sample_name (str): Sample.
            mass (float): Isotope mass.

        Returns:
            ndarray | None: Counts per point, or None when the sample has no
            channel within :data:`CHANNEL_MATCH_DA` of *mass*.
        """
        w = self._window
        sources = [
            (getattr(w, 'data_by_sample', {}) or {}).get(sample_name) or {},
            (getattr(w, 'session_reserve', {}) or {}).get(sample_name) or {},
        ]
        for source in sources:
            hit = _closest(source.keys(), mass)
            if hit is not None:
                return np.asarray(source[hit])
        path = getattr(w, '_project_filepath', None)
        stored = (getattr(w, 'sample_reserve_masses', {}) or {}).get(sample_name) or []
        hit = _closest(stored, mass)
        if path and hit is not None:
            try:
                from save_export.isotope_reserve import read_reserve_channel
                return np.asarray(read_reserve_channel(path, sample_name, hit))
            except Exception:
                _itk_log.exception("Handled exception reading reserve mass %s of %s", hit, sample_name)
        return None

    def _factor_key(self):
        w = self._window
        data = getattr(w, 'data_by_sample', {}) or {}
        return (
            tuple(sorted((name, id(d), len(d)) for name, d in data.items())),
            tuple(sorted((getattr(w, 'selected_isotopes', {}) or {}).keys())),
            getattr(w, '_project_filepath', None),
        )

    def factor_info(self):
        """The project's day correction ``k`` and the isotope pairs it was measured on.

        For every selected element with a usable pair of isotopes (see
        :func:`core.detection.saturation.isotope_pairs`), each sample's
        large particles give a measured limit of the major isotope; ``k`` is
        the median of measured / equation over all pairs and samples. The
        isotopes may be selected or come from the project's reserve. The
        result is kept until the samples, the selection or the project
        file change.

        Returns:
            dict: ``{'factor', 'measured', 'pairs'}``; ``factor`` is 1.0 and
            ``measured`` False when no pair could be measured. Each pair is
            ``{'sample', 'element', 'major', 'reference', 'measured', 'equation'}``.
        """
        key = self._factor_key()
        if self._factor_cache is not None and self._factor_cache[0] == key:
            return self._factor_cache[1]
        info = self._measure_factor()
        self._factor_cache = (key, info)
        return info

    def _measure_factor(self):
        w = self._window
        elements = list((getattr(w, 'selected_isotopes', {}) or {}).keys())
        pairs = isotope_pairs(self._isotope_table(), elements) if elements else []
        measured = []
        for sample_name in list((getattr(w, 'data_by_sample', {}) or {}).keys()):
            run_info = (getattr(w, 'sample_run_info', {}) or {}).get(sample_name) or {}
            acc = run_accumulations(run_info)
            period = run_period_ns(run_info)
            if acc is None:
                continue
            for symbol, major, reference, ratio in pairs:
                try:
                    a = self._channel(sample_name, major)
                    if a is None or a.size == 0:
                        continue
                    if float(np.max(a) - np.median(a)) < 0.5 * linear_limit(major, 1.0, acc, period):
                        continue
                    b = self._channel(sample_name, reference)
                    if b is None:
                        continue
                    result = pair_limit(a, b, major, ratio, acc, period)
                except Exception:
                    _itk_log.exception("Handled exception measuring %s in %s", symbol, sample_name)
                    continue
                if result is not None:
                    measured.append({
                        'sample': sample_name, 'element': symbol, 'major': major,
                        'reference': reference, 'measured': result[0], 'equation': result[1]})
        k = day_factor([(p['measured'], p['equation']) for p in measured])
        return {'factor': 1.0 if k is None else k, 'measured': k is not None, 'pairs': measured}

    def limit_info(self, sample_name, keys=None):
        """Each isotope's limit in a sample, with where it comes from.

        Args:
            sample_name (str): Sample.
            keys (iterable | None): ``(element, mass)`` keys; the sample's
                detected isotopes when None.

        Returns:
            dict: ``{key: {'limit', 'source', 'accumulations'}}``; ``limit``
            is None when the sample has no Nu run info and nothing was typed.
        """
        w = self._window
        if keys is None:
            keys = list((w.sample_detected_peaks.get(sample_name) or {}).keys())
        run_info = (getattr(w, 'sample_run_info', {}) or {}).get(sample_name) or {}
        acc = run_accumulations(run_info)
        nu = 'MassCalCoefficients' in run_info and acc is not None
        period = run_period_ns(run_info) if nu else None
        factor = None
        out = {}
        for key in keys:
            typed = self.overrides.get(isotope_label(key))
            if typed is not None:
                limit, source = float(typed), SOURCE_TYPED
            elif nu:
                if factor is None:
                    factor = self.factor_info()['factor']
                limit = linear_limit(float(key[1]), factor, acc, period)
                source = SOURCE_EQUATION
            else:
                limit, source = None, SOURCE_NONE
            out[key] = {'limit': limit, 'source': source, 'accumulations': acc if nu else None}
        return out

    def limits(self, sample_name, keys=None):
        """Each isotope's limit in a sample, in counts per point.

        Args:
            sample_name (str): Sample.
            keys (iterable | None): Isotopes; the sample's detected ones when None.

        Returns:
            dict: ``{(element, mass): counts per point or None}``.
        """
        return {k: v['limit'] for k, v in self.limit_info(sample_name, keys).items()}

    def accumulations_measured(self, sample_name):
        """Whether a sample was acquired at the accumulations the limits were measured at.

        Args:
            sample_name (str): Sample.

        Returns:
            bool: True at 8 accumulations, or when the run does not say.
        """
        run_info = (getattr(self._window, 'sample_run_info', {}) or {}).get(sample_name) or {}
        acc = run_accumulations(run_info)
        return acc is None or acc == REF_ACCUMULATIONS

    def particles_above(self, sample_name, key, limit):
        """Particles of one isotope above *limit*, kept or already removed.

        Args:
            sample_name (str): Sample.
            key (tuple): ``(element, mass)``.
            limit (float | None): Counts per point.

        Returns:
            list: Particle dictionaries.
        """
        w = self._window
        kept = (w.sample_detected_peaks.get(sample_name) or {}).get(key) or []
        removed = (w.saturation_filtered_peaks.get(sample_name) or {}).get(key) or []
        return [p for p in list(kept) + list(removed) if above_limit(p, limit)]

    def _merge_back(self, sample_name, detected):
        w = self._window
        self._triggers.pop(sample_name, None)
        old_store = w.saturation_filtered_peaks.pop(sample_name, {})
        for key, removed in old_store.items():
            if key in detected and removed:
                detected[key] = _sort_by_left(list(detected[key]) + list(removed))
        old_multi = w.saturation_filtered_multi.pop(sample_name, None)
        if old_multi and sample_name == w.current_sample:
            w.multi_element_particles = _in_time_order(
                getattr(w, 'multi_element_particles', []), old_multi)
        w.saturation_windows.pop(sample_name, None)
        w.saturation_excluded_time_s.pop(sample_name, None)

    def apply(self, samples=None):
        """Re-evaluate the filter from scratch for each sample.

        Previously filtered particles are first merged back (entries whose
        isotope is no longer selected are discarded). A time window is then
        flagged for every particle whose highest point is above its
        isotope's limit. When :attr:`remove` is True, every particle whose
        apex falls inside a window, on all isotopes, plus every overlapping
        multi-element particle of the current sample, is moved out of the
        results, and the union duration of the windows is stored per sample
        and subtracted from the analysis time used for particle number
        concentrations. When it is False, nothing is moved and no time is
        taken out; the particles above the limit are only counted.

        Args:
            samples (list | None): Samples to evaluate; every sample with
                detection results when None.

        Returns:
            int: Number of particle events excluded, or flagged when
            :attr:`remove` is False.
        """
        w = self._window
        target = samples if samples is not None else list(w.sample_detected_peaks.keys())
        n_out = 0
        for sname in target:
            detected = w.sample_detected_peaks.get(sname)
            time_arr = w.time_array_by_sample.get(sname)
            if detected is None or time_arr is None:
                continue
            time_arr = np.asarray(time_arr)
            self._merge_back(sname, detected)
            limits = self.limits(sname, detected.keys())
            if not self.remove:
                n_out += sum(
                    1 for key, plist in detected.items()
                    for p in plist or [] if above_limit(p, limits.get(key)))
                continue
            windows = find_saturation_windows(detected, time_arr, limits)
            w.saturation_windows[sname] = windows
            if not windows:
                continue
            w.saturation_excluded_time_s[sname] = float(sum(t1 - t0 for t0, t1 in windows))
            store = w.saturation_filtered_peaks.setdefault(sname, {})
            for key, particles in list(detected.items()):
                if not particles:
                    continue
                kept, removed = split_by_windows(particles, windows, time_arr)
                if removed:
                    detected[key] = kept
                    store.setdefault(key, []).extend(removed)
                    n_out += len(removed)
            if sname == w.current_sample and getattr(w, 'multi_element_particles', None):
                particles = ParticleTable.of(w.multi_element_particles)
                out = overlaps_windows(
                    particles.scalar('start_time'), particles.scalar('end_time'), windows)
                if out.any():
                    w.multi_element_particles = particles.take(~out)
                    w.saturation_filtered_multi[sname] = particles.take(out)
                    n_out += int(out.sum())
        self._sync_current_sample()
        return n_out

    def restore(self, samples=None):
        """Merge previously filtered particles back into the results, in time order.

        Entries whose isotope is no longer in the detection results are
        discarded rather than brought back.

        Args:
            samples (list | None): Samples to restore; every sample with
                filtered particles when None.

        Returns:
            int: Number of particle events restored.
        """
        w = self._window
        target = samples if samples is not None else list(
            set(w.saturation_filtered_peaks.keys()) | set(w.saturation_windows.keys()))
        n_restored = 0
        for sname in list(target):
            self._triggers.pop(sname, None)
            store = w.saturation_filtered_peaks.get(sname)
            if store:
                detected = w.sample_detected_peaks.setdefault(sname, {})
                for key, removed in store.items():
                    if not removed or key not in detected:
                        continue
                    detected[key] = _sort_by_left(list(detected.get(key, [])) + list(removed))
                    n_restored += len(removed)
            w.saturation_filtered_peaks.pop(sname, None)
            w.saturation_windows.pop(sname, None)
            w.saturation_excluded_time_s.pop(sname, None)
        for sname in (samples if samples is not None
                      else list(w.saturation_filtered_multi.keys())):
            removed = w.saturation_filtered_multi.pop(sname, None)
            if not removed:
                continue
            n_restored += len(removed)
            if sname == w.current_sample:
                w.multi_element_particles = _in_time_order(
                    getattr(w, 'multi_element_particles', []), removed)
        self._sync_current_sample()
        return n_restored

    def _sync_current_sample(self):
        """Point the window's displayed peaks at the current sample's stored peaks.

        After a project load the displayed peaks are a separate copy, so
        without this the selected sample keeps showing its old particles
        while every other sample follows the filter.
        """
        w = self._window
        if w.current_sample in w.sample_detected_peaks:
            w.detected_peaks = w.sample_detected_peaks[w.current_sample]

    def excluded_time(self, sample_name=None):
        """Time the filter removes from a sample's analysis, in seconds.

        Args:
            sample_name (str | None): Sample; the current one when None.

        Returns:
            float: Excluded time, 0.0 when the filter is off or only highlights.
        """
        sname = sample_name or self._window.current_sample
        if not self.enabled or not self.remove:
            return 0.0
        return float(self._window.saturation_excluded_time_s.get(sname, 0.0))

    def highlighted(self, sample_name, key):
        """Particles of one isotope to highlight in the signal plot.

        Args:
            sample_name (str): Sample.
            key (tuple): ``(element, mass)``.

        Returns:
            list: The isotope's removed particles when :attr:`remove` is
            True, otherwise its particles above the limit.
        """
        w = self._window
        if self.remove:
            return list((w.saturation_filtered_peaks.get(sample_name) or {}).get(key) or [])
        limit = self.limits(sample_name, [key]).get(key)
        return [p for p in (w.sample_detected_peaks.get(sample_name) or {}).get(key) or []
                if above_limit(p, limit)]

    def trigger_events(self, sample_name):
        """Every particle of a sample above its own isotope's limit.

        Kept and already removed particles are both looked at. The result is
        cached per sample until the filter runs again.

        Args:
            sample_name (str): Sample.

        Returns:
            list: ``(t0, t1, key, height, limit)`` tuples, times in seconds.
        """
        if sample_name in self._triggers:
            return self._triggers[sample_name]
        w = self._window
        time_arr = w.time_array_by_sample.get(sample_name)
        events = []
        if time_arr is not None:
            time_arr = np.asarray(time_arr)
            n = len(time_arr)
            kept = w.sample_detected_peaks.get(sample_name) or {}
            removed = w.saturation_filtered_peaks.get(sample_name) or {}
            keys = set(kept) | set(removed)
            limits = self.limits(sample_name, keys)
            for key in keys:
                limit = limits.get(key)
                if limit is None:
                    continue
                for p in list(kept.get(key) or []) + list(removed.get(key) or []):
                    if above_limit(p, limit):
                        left = max(0, min(int(p.get('left_idx', 0)), n - 1))
                        right = max(left, min(int(p.get('right_idx', left)), n - 1))
                        events.append((float(time_arr[left]), float(time_arr[right]), key,
                                       float(p.get('max_height', 0.0)), float(limit)))
        self._triggers[sample_name] = events
        return events

    def highlight_groups(self, sample_name, key):
        """Particles of one isotope to mark in the signal plot, split by cause.

        Args:
            sample_name (str): Sample.
            key (tuple): ``(element, mass)`` of the isotope shown.

        Returns:
            tuple[list, list]: ``(own, others)``, each a list of
            ``(particle, reason)``. *own* holds the isotope's particles above
            its own limit; *others* the particles removed because another
            isotope of the same event was above its limit (empty when only
            highlighting). *reason* names the isotopes, e.g. ``'28Si: 996 > 610'``.
        """
        w = self._window
        time_arr = w.time_array_by_sample.get(sample_name)
        if time_arr is None:
            return [], []
        time_arr = np.asarray(time_arr)
        events = self.trigger_events(sample_name)

        def reason(p, only_other):
            t = particle_apex_time(p, time_arr)
            names = []
            for t0, t1, k, height, limit in events:
                if t0 <= t <= t1 and not (only_other and k == key):
                    text = f"{isotope_text(k)}: {height:,.0f} > {limit:,.0f}"
                    if text not in names:
                        names.append(text)
            return "; ".join(names)

        limit = self.limits(sample_name, [key]).get(key)
        kept = (w.sample_detected_peaks.get(sample_name) or {}).get(key) or []
        removed = ((w.saturation_filtered_peaks.get(sample_name) or {}).get(key) or []
                   if self.remove else [])
        own, others = [], []
        for p in list(kept) + list(removed):
            if p is None:
                continue
            if above_limit(p, limit):
                own.append((p, reason(p, False)))
            elif any(p is q for q in removed):
                others.append((p, reason(p, True)))
        return own, others

    def isotopes_removed(self, removed_isotopes):
        """Forget the filtered particles of isotopes removed from the selection.

        When the filter is on it is then re-evaluated, so windows flagged by a
        removed isotope disappear and the particles of the remaining isotopes
        inside them come back.

        Args:
            removed_isotopes (set): ``(element, mass)`` keys removed.

        Returns:
            int | None: Particle events excluded after re-evaluating, or None
            when nothing was re-evaluated.
        """
        if not removed_isotopes:
            return None
        for store in self._window.saturation_filtered_peaks.values():
            for key in list(store.keys()):
                if key in removed_isotopes:
                    del store[key]
        if self.enabled:
            return self.apply()
        return None


def install_window_attributes(cls):
    """Class decorator: give *cls* its setting attributes, backed by ``saturation_filter``.

    Each name in :data:`WINDOW_ATTRIBUTES` becomes a property reading and
    writing the matching field of the instance's :class:`SaturationFilter`,
    so code that reads or sets ``window.saturation_filter_enabled`` keeps
    working and projects save and load the filter's settings.

    Args:
        cls (type): The main window class.

    Returns:
        type: *cls*.
    """
    def make(field):
        def fget(obj):
            return getattr(obj.saturation_filter, field)

        def fset(obj, value):
            if field == "overrides":
                value = dict(value or {})
            setattr(obj.saturation_filter, field, value)

        return property(fget, fset, doc=f"``saturation_filter.{field}``.")

    for name, field in WINDOW_ATTRIBUTES.items():
        setattr(cls, name, make(field))
    return cls
