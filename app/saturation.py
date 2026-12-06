"""The detector non-linearity filter applied to a project's samples.

:class:`SaturationFilter` keeps the filter's settings and moves the particles
of non-linearity events out of the detection results, sample by sample, and
back again. The shape measures it relies on are in
:mod:`core.detection.saturation`; its button, menu and settings dialog are in
:mod:`ui.dialogs.saturation`.
"""
from __future__ import annotations

import logging
import weakref

import numpy as np
from PySide6.QtCore import QSettings

from core.detection.saturation import (
    clamp_top_frac,
    find_saturation_windows,
    split_by_windows,
    split_multi_by_windows,
)

_itk_log = logging.getLogger("IsotopeTrack.app.saturation")

SETTINGS_KEYS = {
    "fwhm_ms": ("filters/saturation_fwhm_ms", 1.5),
    "highlight": ("filters/saturation_highlight", True),
    "min_snr": ("filters/saturation_min_snr", 10.0),
    "flat_ratio": ("filters/saturation_flat_ratio", 0.5),
    "top_frac": ("filters/saturation_top_frac", 0.90),
}
"""Each saved setting -> (QSettings key, default)."""

WINDOW_ATTRIBUTES = {
    "saturation_filter_enabled": "enabled",
    "saturation_filter_ms": "fwhm_ms",
    "saturation_highlight": "highlight",
    "saturation_min_snr": "min_snr",
    "saturation_flat_ratio": "flat_ratio",
    "saturation_top_frac": "top_frac",
}
"""The main window's old setting attributes -> :class:`SaturationFilter` fields."""


def _sort_by_left(particles):
    particles.sort(key=lambda p: p.get('left_idx', 0) if p else 0)
    return particles


def _sort_by_start(particles):
    particles.sort(key=lambda mp: mp.get('start_time', 0.0))
    return particles


class SaturationFilter:
    """Settings and actions of the non-linearity filter of one main window.

    The filter works on the window's per-sample data (detected peaks,
    signals, time arrays and the filter's own per-sample stores) and on the
    current sample's multi-element particles.

    Attributes:
        enabled (bool): Whether the filter is on.
        fwhm_ms (float): Widest normal peak, in milliseconds.
        highlight (bool): Whether filtered particles are highlighted in the plot.
        min_snr (float): Smallest SNR that can be flagged.
        flat_ratio (float): Smallest flat-top ratio flagged; 0 disables it.
        top_frac (float): Level of the top width, between 0.50 and 0.99.
    """

    def __init__(self, window):
        """Create the filter of *window*, off, with the saved settings.

        Args:
            window: The main window whose samples the filter works on.
        """
        self._window_ref = weakref.ref(window)
        self.enabled = False
        self.fwhm_ms = 1.5
        self.highlight = True
        self.min_snr = 10.0
        self.flat_ratio = 0.5
        self.top_frac = 0.90
        self.load_settings()

    @property
    def _window(self):
        """The main window, held weakly so the filter never keeps a closed window alive."""
        return self._window_ref()

    def load_settings(self):
        """Read the saved settings; a missing or unreadable one keeps its default."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        for field, (key, default) in SETTINGS_KEYS.items():
            if field == "highlight":
                self.highlight = settings.value(key, default, type=bool)
                continue
            try:
                setattr(self, field, float(settings.value(key, default)))
            except (TypeError, ValueError):
                _itk_log.exception("Handled exception reading setting %s", key)
                setattr(self, field, default)
        self.top_frac = clamp_top_frac(self.top_frac)

    def save_settings(self):
        """Save the settings for the next sessions."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        for field, (key, _default) in SETTINGS_KEYS.items():
            settings.setValue(key, getattr(self, field))

    def _signal_lookup(self, sample_name):
        w = self._window
        sample_data = w.data_by_sample.get(sample_name, {})

        def signal_for(key):
            try:
                _el, iso = key
                ik = w.find_closest_isotope(iso)
                return sample_data.get(ik) if ik is not None else None
            except Exception:
                _itk_log.exception("Handled exception in signal_for")
                return None

        return signal_for

    def _merge_back(self, sample_name, detected):
        w = self._window
        old_store = w.saturation_filtered_peaks.pop(sample_name, {})
        for key, removed in old_store.items():
            if key in detected and removed:
                detected[key] = _sort_by_left(list(detected[key]) + list(removed))
        old_multi = w.saturation_filtered_multi.pop(sample_name, None)
        if old_multi and sample_name == w.current_sample:
            w.multi_element_particles = _sort_by_start(
                list(getattr(w, 'multi_element_particles', [])) + list(old_multi))
        w.saturation_windows.pop(sample_name, None)
        w.saturation_excluded_time_s.pop(sample_name, None)

    def apply(self, samples=None):
        """Re-evaluate the filter from scratch for each sample.

        Previously filtered particles are first merged back (entries whose
        isotope is no longer selected are discarded). Then a time window is
        flagged for every large, wide, flat-topped peak on any isotope, and
        every particle whose apex falls inside a window, on all isotopes,
        plus every overlapping multi-element particle of the current sample,
        is moved out of the results. The union duration of the windows is
        stored per sample and is subtracted from the analysis time when
        particle number concentrations are computed.

        Args:
            samples (list | None): Samples to evaluate; every sample with
                detection results when None.

        Returns:
            int: Number of particle events excluded.
        """
        w = self._window
        max_s = float(self.fwhm_ms) / 1000.0
        target = samples if samples is not None else list(w.sample_detected_peaks.keys())
        n_removed = 0
        for sname in target:
            detected = w.sample_detected_peaks.get(sname)
            time_arr = w.time_array_by_sample.get(sname)
            if detected is None or time_arr is None:
                continue
            time_arr = np.asarray(time_arr)
            self._merge_back(sname, detected)
            windows = find_saturation_windows(
                detected, time_arr, self._signal_lookup(sname), max_s,
                self.min_snr, self.flat_ratio, self.top_frac)
            w.saturation_windows[sname] = windows
            w.saturation_excluded_time_s[sname] = float(sum(t1 - t0 for t0, t1 in windows))
            if not windows:
                continue
            store = w.saturation_filtered_peaks.setdefault(sname, {})
            for key, particles in list(detected.items()):
                if not particles:
                    continue
                kept, removed = split_by_windows(particles, windows, time_arr)
                if removed:
                    detected[key] = kept
                    store.setdefault(key, []).extend(removed)
                    n_removed += len(removed)
            if sname == w.current_sample and getattr(w, 'multi_element_particles', None):
                kept, removed = split_multi_by_windows(w.multi_element_particles, windows)
                if removed:
                    w.multi_element_particles = kept
                    w.saturation_filtered_multi.setdefault(sname, []).extend(removed)
                    n_removed += len(removed)
        return n_removed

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
        target = samples if samples is not None else list(w.saturation_filtered_peaks.keys())
        n_restored = 0
        for sname in list(target):
            store = w.saturation_filtered_peaks.get(sname)
            if not store:
                continue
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
                w.multi_element_particles = _sort_by_start(
                    list(getattr(w, 'multi_element_particles', [])) + list(removed))
        if w.current_sample in w.sample_detected_peaks:
            w.detected_peaks = w.sample_detected_peaks[w.current_sample]
        return n_restored

    def excluded_time(self, sample_name=None):
        """Time the filter removes from a sample's analysis, in seconds.

        Args:
            sample_name (str | None): Sample; the current one when None.

        Returns:
            float: Excluded time, 0.0 when the filter is off.
        """
        sname = sample_name or self._window.current_sample
        if not self.enabled:
            return 0.0
        return float(self._window.saturation_excluded_time_s.get(sname, 0.0))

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
    """Class decorator: give *cls* its old setting attributes, backed by ``saturation_filter``.

    Each name in :data:`WINDOW_ATTRIBUTES` becomes a property reading and
    writing the matching field of the instance's :class:`SaturationFilter`,
    so code that reads or sets ``window.saturation_filter_ms`` keeps working.

    Args:
        cls (type): The main window class.

    Returns:
        type: *cls*.
    """
    def make(field):
        def fget(obj):
            return getattr(obj.saturation_filter, field)

        def fset(obj, value):
            setattr(obj.saturation_filter, field, value)

        return property(fget, fset, doc=f"``saturation_filter.{field}``.")

    for name, field in WINDOW_ATTRIBUTES.items():
        setattr(cls, name, make(field))
    return cls
