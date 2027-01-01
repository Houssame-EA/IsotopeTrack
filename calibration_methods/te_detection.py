"""Detecting the particles that a transport rate is calculated from.

The windows of the number and the mass method detect their samples here. A time
range that is left out on the plot counts for its whole sample: neither its
particles nor its time are used.
"""
from __future__ import annotations

import numpy as np

from core.checks.spikes import points_in_piece
from core.detection.background import dwell_of
from core.detection.exclusions import peaks_outside, without_regions


def detect_sample(peak_detector, signal, time_array, params, regions=()):
    """Detect the particles of a sample outside the time ranges that are left out.

    Args:
        peak_detector (PeakDetection): Finds the threshold and the particles.
        signal (np.ndarray): Counts of the chosen isotope.
        time_array (np.ndarray): Time of each point, in seconds.
        params (dict): Detection settings of the sample, under the names of
            :func:`core.detection.settings.default_settings`.
        regions (list[dict]): Its time ranges that are left out, see
            :mod:`core.detection.exclusions`.

    Returns:
        dict: The ``particles`` with the ``signal`` and ``time_array`` they are
        in, the ``lambda_bkgd`` and ``threshold`` that were used, and ``params``.
    """
    searched = without_regions(signal, time_array, regions)
    dwell = dwell_of(time_array)
    _, background, threshold, _, levels = peak_detector.detect_peaks_with_poisson(
        peak_detector.optimize_data_types(np.asarray(searched)),
        alpha=params['alpha'],
        method=params['method'],
        manual_threshold=params['manual_threshold'],
        sigma=params.get('sigma', 0.55),
        iterative=params.get('iterative', True),
        use_window_size=params.get('use_window_size', False),
        window_size=params.get('window_size', 5000),
        spike_window=points_in_piece(dwell) if params.get('follow_spikes') and dwell > 0 else 0,
    )
    ends = peak_detector.ends_for(searched, levels, dwell)
    particles = peak_detector.find_particles_safe(
        time_array, searched, background, threshold,
        min_continuous_points=params['min_continuous'],
        integration_method=params.get('integration_method', "Background"),
        split_method=params.get('split_method', "1D Watershed"),
        sigma=params.get('sigma', 0.55),
        min_valley_ratio=params.get('valley_ratio', 0.50),
        ends=ends,
    )
    return {
        'particles': peaks_outside(particles, time_array, regions),
        'signal': signal,
        'time_array': time_array,
        'lambda_bkgd': background,
        'threshold': threshold,
        'params': params,
    }
