"""Detecting the particles that a transport rate is calculated from.

The windows of the number and the mass method detect their samples here. A time
range that is left out on the plot counts for its whole sample: neither its
particles nor its time are used.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, QTimer

from calibration_methods.te_common import mark_project_unsaved
from core.detection.exclusions import excluded_time, peaks_outside, without_regions


def detect_sample(peak_detector, signal, time_array, params, regions=()):
    """Detect the particles of a sample outside the time ranges that are left out.

    Args:
        peak_detector (PeakDetection): Finds the threshold and the particles.
        signal (np.ndarray): Counts of the chosen isotope.
        time_array (np.ndarray): Time of each point, in seconds.
        params (dict): Detection settings of the sample.
        regions (list[dict]): Its time ranges that are left out, see
            :mod:`core.detection.exclusions`.

    Returns:
        dict: The ``particles`` with the ``signal`` and ``time_array`` they are
        in, the ``lambda_bkgd`` and ``threshold`` that were used, and ``params``.
    """
    searched = without_regions(signal, time_array, regions)
    _, background, threshold, _, _ = peak_detector.detect_peaks_with_poisson(
        peak_detector.optimize_data_types(np.asarray(searched)),
        alpha=params['alpha'],
        method=params['method'],
        manual_threshold=params['manual_threshold'],
        sigma=params.get('sigma', 0.55),
        iterative=params.get('iterative', True),
        use_window_size=params.get('use_window_size', False),
        window_size=params.get('window_size', 5000),
    )
    particles = peak_detector.find_particles(
        time_array, searched, background, threshold,
        min_continuous_points=params['min_continuous'],
        integration_method=params.get('integration_method', "Background"),
        split_method=params.get('split_method', "1D Watershed"),
        sigma=params.get('sigma', 0.55),
        min_valley_ratio=params.get('valley_ratio', 0.50),
    )
    return {
        'particles': peaks_outside(particles, time_array, regions),
        'signal': signal,
        'time_array': time_array,
        'lambda_bkgd': background,
        'threshold': threshold,
        'params': params,
    }


class DetectedSamples:
    """The part of a Transport Rate window that detects samples and leaves out time ranges.

    The window has the samples in ``folder_data`` and ``sample_combo``, and shows
    one of them in ``plot_widget``. Its ``fill_calibration_table()`` puts what was
    detected into the table that the calculation reads.
    """

    def _regions_of(self, folder_path):
        """The time ranges that are left out of a sample."""
        name = self.folder_data[folder_path].get('sample_name', Path(folder_path).name)
        return self._exclusion_regions_by_sample.get(name) or []

    def _time_left_out(self, folder_path):
        """How much of the measured time of a sample is not used, in seconds."""
        total = self.folder_data[folder_path].get('total_acquisition_time', 0)
        return excluded_time(self._regions_of(folder_path), 0.0, total)

    def _detect_sample(self, folder_path, params):
        """Detect one sample and keep the result.

        Args:
            folder_path (str): Path of the sample.
            params (dict): Its detection settings.
        """
        data = self.folder_data[folder_path]
        self.detection_results[folder_path] = {
            'sample_name': data.get('sample_name', Path(folder_path).name),
            **detect_sample(self.peak_detector, data['isotope_signal'], data['time_array'],
                            params, self._regions_of(folder_path)),
        }

    def _on_exclusion_regions_changed(self):
        """Keep the time ranges on the plot, and use the sample without them from now on."""
        name, folder_path = self.sample_combo.currentText(), self.sample_combo.currentData()
        if not name:
            return
        self._exclusion_regions_by_sample[name] = [
            {'bounds': (start, end), 'scope': 'sample', 'element_key': None}
            for start, end, _scope in self.plot_widget.get_exclusion_regions()]
        mark_project_unsaved(self)
        if folder_path in self.detection_results:
            self._detect_sample(folder_path, self.detection_results[folder_path]['params'])
            self.fill_calibration_table()
            count = len(self.detection_results[folder_path]['particles'])
            self.visualization_status_label.setText(
                f"{self._time_left_out(folder_path):.2f} s left out, {count} particles used. "
                "Calculate again.")
            QTimer.singleShot(0, self._draw_particles_again)

    def _draw_particles_again(self):
        """Draw the sample again after its particles changed, without moving the view."""
        across, up = self.plot_widget.getPlotItem().getViewBox().viewRange()
        self.update_sample_visualization()
        self.plot_widget.setXRange(*across, padding=0)
        self.plot_widget.setYRange(*up, padding=0)

    def _rebuild_plot_exclusion_regions(self):
        """Draw the time ranges that are left out of the sample that is shown."""
        name = self.sample_combo.currentText()
        regions = self._exclusion_regions_by_sample.get(name) or []
        shown = [bounds for *bounds, _scope in self.plot_widget.get_exclusion_regions()]
        if name and shown != [list(region['bounds']) for region in regions]:
            with QSignalBlocker(self.plot_widget):
                self.plot_widget.set_exclusion_regions(regions)
