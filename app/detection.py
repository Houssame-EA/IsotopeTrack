"""Detecting the particles of a project's samples.

Every isotope of every sample has its own settings, see
:mod:`core.detection.settings`. An isotope whose settings or exclusion regions
are not those of its last detection waits for the next one: :func:`waiting`
finds them and :func:`detect` goes through them. Nothing is read from what the
window shows; the open sample is a sample like the others.
"""
from __future__ import annotations

import logging
import os
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait

from app import coincidence
from app.amounts import update_amounts
from core.detection.exclusions import peaks_outside, regions_of, without_regions
from core.detection.settings import (
    alpha_is_automatic,
    change,
    default_settings,
    is_hash_of,
    settings_hash,
)
from processing.detection_registry import (
    AUTOMATIC_GAUSSIAN_ALPHA,
    DEFAULT_ALPHA,
    automatic_alpha,
)

_itk_log = logging.getLogger("IsotopeTrack.app.detection")

MAX_SAMPLES_AT_ONCE = 8
"""Samples whose particles are searched at the same time, at most."""

NOT_INCLUDED = {
    "threshold": 0, "background": 0, "LOD_counts": 0, "LOD_MDL": 0, "iterations": 0,
    "convergence": "element_excluded", "method_used": "Excluded", "window_applied": False,
    "window_size_used": None,
}
"""Thresholds of an isotope that the user left out of a sample."""


def add_settings(window, sample):
    """Give the default settings to the selected isotopes that have none in a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
    """
    settings = window.sample_parameters.setdefault(sample, {})
    for isotope in window.isotopes:
        if isotope.name not in settings:
            settings[isotope.name] = _first_settings(window, settings)


def _first_settings(window, others):
    """The settings of an isotope that has none yet. It is split like the others of its sample."""
    settings = default_settings(window._global_sigma)
    methods = {other.get("split_method", settings["split_method"]) for other in others.values()}
    if len(methods) == 1:
        settings["split_method"], = methods
    return settings


def choose_alphas(window, sample, isotopes):
    """Put the alpha that the automatic method takes in the settings, to show it.

    The detection does the same for the isotopes it goes through.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        isotopes (Iterable[Isotope]): Isotopes that have settings in the sample.
    """
    for isotope in isotopes:
        settings = window.sample_parameters[sample][isotope.name]
        if alpha_is_automatic(settings):
            signal = signal_of(window, sample, isotope)
            if signal is not None:
                change(settings, {"alpha": automatic_alpha(signal)})


def measured(window, sample):
    """The selected isotopes that a sample was measured with.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        list[Isotope]: By mass; all of them while the sample has no signals.
    """
    channels = window.data_by_sample.get(sample)
    return [isotope for isotope in sorted(window.isotopes)
            if channels is None or isotope.name in channels]


def included(window, sample):
    """The isotopes of a sample that the user does not leave out.

    Args:
        window (MainWindow): Window holding the project.
        sample (str | None): Its name.

    Returns:
        list[Isotope]: Those of :func:`measured` with "Include" ticked.
    """
    settings = window.sample_parameters.get(sample) or {}
    return [isotope for isotope in measured(window, sample)
            if (settings.get(isotope.name) or {}).get("include", True)]


def change_settings(window, sample, isotope, values):
    """Change detection settings of an isotope in a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        isotope (str): Its name, such as ``"56Fe"``.
        values (dict): New values by name.

    Returns:
        bool: Whether a setting is another one now.
    """
    settings = window.sample_parameters.setdefault(sample, {})
    if isotope not in settings:
        settings[isotope] = _first_settings(window, settings)
    changed = change(settings[isotope], values)
    if changed:
        window.unsaved_changes = True
    return changed


def is_own_sigma(window, sigma):
    """Whether the sigma of an isotope is another one than that of all isotopes.

    Args:
        window (MainWindow): Window holding the project.
        sigma (float): Spread of the counts of a single ion.

    Returns:
        bool: True when it differs in the first four decimals.
    """
    return abs(sigma - window._global_sigma) > 1e-4


def use_sigma(window, sigma, keep_own=False):
    """Use one sigma for all isotopes of all samples.

    Args:
        window (MainWindow): Window holding the project.
        sigma (float): Spread of the counts of a single ion.
        keep_own (bool): Leave the isotopes that have a sigma of their own as
            they are.
    """
    window._global_sigma = sigma
    for settings in window.sample_parameters.values():
        for values in settings.values():
            if not (keep_own and values.get("_sigma_from_sia")):
                change(values, {"sigma": sigma, "_sigma_from_sia": False})
    window.unsaved_changes = True


def _regions(window, sample, isotope):
    return regions_of(window._exclusion_regions_by_sample.get(sample), isotope)


def _hash(window, sample, isotope):
    settings = (window.sample_parameters.get(sample) or {}).get(isotope, {})
    return settings_hash(settings, _regions(window, sample, isotope))


def signal_of(window, sample, isotope):
    """The signal in which the particles of an isotope are searched.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        isotope (Isotope): The isotope.

    Returns:
        np.ndarray | None: Without what is in an exclusion region; None when
        the sample was measured without this isotope.
    """
    signal = (window.data_by_sample.get(sample) or {}).get(isotope.name)
    if signal is None:
        return None
    return without_regions(signal, window.time_array_by_sample.get(sample),
                           _regions(window, sample, isotope.name))


def waiting(window):
    """The isotopes that wait for a detection.

    All of them in a sample that was never detected, else those marked by
    :func:`mark` and those whose settings or exclusion regions are not the
    ones of their last detection.

    Args:
        window (MainWindow): Window holding the project.

    Returns:
        dict[str, list[Isotope]]: By sample, without the samples that are done.
    """
    isotopes = window.isotopes
    found = {}
    for sample in window.data_by_sample:
        mine = isotopes
        if sample not in window.needs_initial_detection:
            marked = window.detection_states.get(sample) or {}
            known = window.element_parameter_hashes.get(sample) or {}
            mine = [isotope for isotope in isotopes
                    if marked.get(isotope.name) == "changed"
                    or known.get(isotope.name) != _hash(window, sample, isotope.name)]
        if mine:
            found[sample] = mine
    return found


def mark(window, sample, isotopes):
    """Make isotopes wait for a detection although their settings did not change.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.
        isotopes (Iterable[str]): Their names, such as ``"56Fe"``.
    """
    window.detection_states.setdefault(sample, {}).update(dict.fromkeys(isotopes, "changed"))


def detect(window, jobs, progress=lambda done: None):
    """Detect isotopes, several samples at a time, and apply the linear-range filter.

    The thresholds are worked out here, one sample after the other, because
    some methods remember earlier ones. The particles are searched in threads,
    which use nothing of the window. An isotope that fails keeps its earlier
    peaks and goes on waiting.

    Args:
        window (MainWindow): Window holding the project.
        jobs (dict[str, list[Isotope]]): What to detect, such as :func:`waiting`.
        progress (callable): Called with the number of isotopes gone through,
            at least every 50 ms while the threads work, so that the window
            can be kept drawn.

    Returns:
        tuple[list[str], int]: The samples whose particles changed, and the
        particles that the filter took out or marked.
    """
    linear_range = window.saturation_filter
    windows, total = window.saturation_windows.copy(), sum(map(len, jobs.values()))
    if linear_range.enabled:
        linear_range.restore()
    _detect(window, jobs, progress)
    linear_range.forget_events()
    removed = linear_range.apply(alive=lambda: progress(total)) if linear_range.enabled else 0
    changed = [sample for sample in window.sample_detected_peaks
               if sample in jobs
               or (window.saturation_windows.get(sample) or []) != (windows.get(sample) or [])]
    return build_all(window, changed, lambda _: progress(total)), removed


def _detect(window, jobs, progress):
    """Go through the jobs, and keep the peaks of each sample."""
    workers = max(1, min(len(jobs), (os.cpu_count() or 2) - 1, MAX_SAMPLES_AT_ONCE))
    pool = ThreadPoolExecutor(max_workers=workers)
    running = deque()
    done = 0

    def finish_first():
        """Wait for the sample that was started first."""
        nonlocal done
        sample, searches, job = running.popleft()
        while not wait([job], timeout=0.05).done:
            progress(done)
        try:
            _keep(window, sample, jobs[sample], searches, job.result())
        except Exception:
            _itk_log.exception("Could not detect the particles of %s", sample)
        done += len(jobs[sample])
        progress(done)

    try:
        for sample, isotopes in jobs.items():
            try:
                searches = _searches(window, sample, isotopes)
                job = pool.submit(window.peak_detector.find_in_signals,
                                  window.time_array_by_sample[sample], searches)
            except Exception:
                _itk_log.exception("Could not work out the thresholds of %s", sample)
                done += len(isotopes)
                continue
            running.append((sample, searches, job))
            while running and (len(running) > workers or running[0][2].done()):
                finish_first()
        while running:
            finish_first()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _searches(window, sample, isotopes):
    """What is needed to find the particles of a sample, read from the window.

    Returns:
        dict[str, tuple]: The signal, settings and thresholds of each isotope
        that is included and was measured, see
        :meth:`processing.peak_detection.PeakDetection.find_in_signals`.
    """
    add_settings(window, sample)
    settings = window.sample_parameters[sample]
    signals = {isotope.name: signal_of(window, sample, isotope) for isotope in isotopes
               if settings[isotope.name].get("include", True)}
    missing = [name for name, signal in signals.items() if signal is None]
    if missing:
        _itk_log.warning("%s was measured without %s", sample, ", ".join(missing))
        signals = {name: signal for name, signal in signals.items() if signal is not None}
    thresholds = window.peak_detector.calculate_thresholds_batch_safe(
        signals, {name: settings[name] for name in signals})
    return {name: (signal, dict(settings[name]), thresholds[name])
            for name, signal in signals.items()}


def _keep(window, sample, isotopes, searches, found):
    """Give a sample what was detected in it, in place of its earlier peaks."""
    time = window.time_array_by_sample[sample]
    settings = window.sample_parameters[sample]
    peaks = {name: peaks_outside(mine, time, _regions(window, sample, name))
             for name, mine in found.items()}
    thresholds = {name: searches[name][2] for name in found}
    for isotope in isotopes:
        if not settings[isotope.name].get("include", True):
            peaks[isotope.name] = []
            thresholds[isotope.name] = dict(NOT_INCLUDED)
    window.sample_detected_peaks.setdefault(sample, {}).update(peaks)
    window.element_thresholds.setdefault(sample, {}).update(thresholds)

    window.needs_initial_detection.discard(sample)
    marked = window.detection_states.get(sample) or {}
    hashes = window.element_parameter_hashes.setdefault(sample, {})
    for isotope in isotopes:
        if isotope.name in found or isotope.name not in searches:
            hashes[isotope.name] = _hash(window, sample, isotope.name)
            marked.pop(isotope.name, None)


def build_particles(window, sample):
    """Put the peaks of a sample together into particles with their amounts, after its peaks changed.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name. Without a time axis it keeps its particles.
    """
    time = window.time_array_by_sample.get(sample)
    if time is None:
        return
    window.sample_particle_data[sample] = coincidence.particles(window, sample)
    update_amounts(window, sample)


def build_all(window, samples, progress=lambda done: None):
    """Put the peaks of samples together into particles, after several changed.

    Args:
        window (MainWindow): Window holding the project.
        samples (Iterable[str]): Their names.
        progress (callable): Called with the number of samples gone through.

    Returns:
        list[str]: The samples that were put together again. With the peak
        centre method these are all, when the allowed distance is another now.
    """
    samples = list(samples)
    if coincidence.learn(window, lambda: progress(0)):
        samples = list(window.sample_detected_peaks)
    for done, sample in enumerate(samples, 1):
        build_particles(window, sample)
        progress(done)
    return samples


def use_coincidence(window, method, percentage, progress=lambda done: None):
    """Put peaks together in another way, and do so in all samples.

    Args:
        window (MainWindow): Window holding the project.
        method (str): One of :data:`app.coincidence.LABELS`.
        percentage (float): Part of a peak that has to overlap.
        progress (callable): See :func:`build_all`.

    Returns:
        list[str]: The samples whose particles were made again; empty when it
        is what the project uses already.
    """
    if (method, percentage) == (window.coincidence_method, window.overlap_threshold_percentage):
        return []
    window.coincidence_method, window.overlap_threshold_percentage = method, percentage
    window.unsaved_changes = True
    return build_all(window, window.sample_detected_peaks, progress)


def clear(window, samples):
    """Forget what was detected in samples whose signals changed.

    Args:
        window (MainWindow): Window holding the project.
        samples (Iterable[str]): Their names.

    Returns:
        list[str]: Those in which something had been detected.
    """
    samples = list(samples)
    detected = [sample for sample in samples if window.sample_detected_peaks.get(sample)]
    for sample in samples:
        for held in (window.sample_detected_peaks, window.sample_particle_data,
                     window.detection_states, window.saturation_filtered_peaks,
                     window.saturation_windows, window.saturation_excluded_time_s):
            held.pop(sample, None)
        window.needs_initial_detection.add(sample)
    return detected


def drop_isotopes(window, names, progress=lambda done: None):
    """Forget what was detected of isotopes that are not selected any more.

    Their settings stay, for when they are selected again.

    Args:
        window (MainWindow): Window holding the project.
        names (Iterable[str]): Their names, such as ``"56Fe"``.
        progress (callable): Called with the number of samples gone through,
            while their particles are put together again.
    """
    names = list(names)
    for held in (window.sample_detected_peaks, window.element_thresholds,
                 window.element_parameter_hashes):
        for mine in held.values():
            for name in names:
                mine.pop(name, None)
    window.saturation_filter.isotopes_removed(names)
    build_all(window, window.sample_detected_peaks, progress)


def update_opened_project(window):
    """Bring what an older version saved in a project up to date.

    Up to version 1.15, a sample that was only opened had its settings written
    in another way and lost which isotopes have a sigma of their own, and
    samples and isotopes that were taken out kept their hashes. The particles
    of the samples that were not open missed the isotopes that were left out
    of the open one, and kept what the linear-range filter had taken out.

    Args:
        window (MainWindow): Window that was just given a project.
    """
    if window._sigma_mode == "per_isotope":
        for settings in window.sample_parameters.values():
            for values in settings.values():
                if is_own_sigma(window, values["sigma"]):
                    change(values, {"_sigma_from_sia": True})
    names = {isotope.name for isotope in window.isotopes}
    for sample, hashes in list(window.element_parameter_hashes.items()):
        if sample not in window.data_by_sample:
            del window.element_parameter_hashes[sample]
            continue
        settings = window.sample_parameters.get(sample) or {}
        for name, known in list(hashes.items()):
            now = _hash(window, sample, name)
            if name not in names:
                del hashes[name]
            elif known != now and name in settings and is_hash_of(
                    known, settings[name], _regions(window, sample, name),
                    (DEFAULT_ALPHA, AUTOMATIC_GAUSSIAN_ALPHA)):
                hashes[name] = now
    for sample, peaks in window.sample_detected_peaks.items():
        detected = {name for name, mine in peaks.items() if mine and name in names}
        particles = window.sample_particle_data.get(sample)
        if (window.saturation_filter.enabled
                or detected.difference(particles.labels if particles else ())):
            build_particles(window, sample)
