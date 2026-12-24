"""Tests for the automatic histogram detection limits and x range."""

import numpy as np
import pytest

from core.model import Calibration
from results import hist_auto as H


class _Table:
    def get_mass_by_element(self, symbol):
        return 55.845

    def get_density_by_element(self, symbol):
        return 7.874


class _Window:
    def __init__(self, thresholds, factor=None, stored=None):
        self.element_thresholds = thresholds
        self.element_limits = stored or {}
        self.selected_isotopes = {'Fe': [55.9349]}
        self.periodic_table_info = _Table()
        self.calibration = Calibration()
        if factor is not None:
            self.calibration.results["Ionic Calibration"] = {
                'Fe-55.9349': {'zero': {'slope': factor * 1000}}}
            self.calibration.transport_rate = 1.0

    def get_formatted_label(self, key):
        sym, mass = key.split('-')
        return f"{int(round(float(mass)))}{sym}"

    def mass_to_diameter(self, mass_fg, density):
        return 10.0 * mass_fg ** (1 / 3)


def _thr(threshold, background):
    return {'threshold': threshold, 'background': background,
            'LOD_MDL': threshold - background}


FE = [{'elements': {'56Fe': 50.0}}]


def _single(window, particles=FE, name='A'):
    return {'type': 'sample_data', 'sample_name': name,
            'particle_data': particles, 'parent_window': window}


def test_counts_limit_is_stored_net_limit():
    w = _Window({'A': {'Fe-55.9349': _thr(33.5, 8.5)}})
    out = H.detection_limits(_single(w), 'Counts')
    assert out == {'A': {'56Fe': pytest.approx(25.0)}}


def test_mass_limit_uses_calibration_factor():
    w = _Window({'A': {'Fe-55.9349': _thr(30.0, 10.0)}}, factor=2.0)
    out = H.detection_limits(_single(w), 'Element Mass (fg)')
    assert out['A']['56Fe'] == pytest.approx(10.0)


def test_mass_limit_falls_back_to_stored_mdl():
    w = _Window({'A': {'Fe-55.9349': _thr(30.0, 10.0)}},
                stored={'A': {'Fe-55.9349': {'MDL': 7.0}}})
    out = H.detection_limits(_single(w), 'Element Mass (fg)')
    assert out['A']['56Fe'] == pytest.approx(7.0)


def test_moles_limit_is_mdl_over_atomic_mass():
    w = _Window({'A': {'Fe-55.9349': _thr(30.0, 10.0)}}, factor=2.0)
    out = H.detection_limits(_single(w), 'Element Moles (fmol)')
    assert out['A']['56Fe'] == pytest.approx(10.0 / 55.845)


def test_size_limit_is_stored_sdl():
    w = _Window({'A': {'Fe-55.9349': _thr(18.0, 10.0)}}, factor=1.0)
    out = H.detection_limits(_single(w), 'Element Diameter (nm)')
    assert out['A']['56Fe'] == pytest.approx(20.0)


def test_no_calibration_means_no_mass_limit():
    w = _Window({'A': {'Fe-55.9349': _thr(30.0, 10.0)}})
    assert H.detection_limits(_single(w), 'Element Mass (fg)') == {}


def test_particle_level_types_have_no_auto_limit():
    w = _Window({'A': {'Fe-55.9349': _thr(30.0, 10.0)}})
    assert H.detection_limits(_single(w), 'Particle Mass (fg)') == {}


def test_summed_replicates_use_highest_limit():
    w = _Window({'R1': {'Fe-55.9349': _thr(20.0, 2.0)},
                 'R2': {'Fe-55.9349': _thr(44.0, 17.0)}})
    data = {'type': 'sample_data', 'sample_name': 'Summed: R1, R2',
            'sum_replicates': True, 'replicate_samples': ['R1', 'R2'],
            'particle_data': FE, 'parent_window': w}
    out = H.detection_limits(data, 'Counts')
    assert out == {'Summed: R1, R2': {'56Fe': pytest.approx(27.0)}}


def test_multi_sample_limits_are_per_sample_and_highest_combines():
    w = _Window({'S1': {'Fe-55.9349': _thr(20.0, 2.0)},
                 'S2': {'Fe-55.9349': _thr(44.0, 17.0)}})
    data = {'type': 'multiple_sample_data', 'sample_names': ['S1', 'S2'],
            'particle_data': FE, 'parent_window': w}
    out = H.detection_limits(data, 'Counts')
    assert out['S1']['56Fe'] == pytest.approx(18.0)
    assert out['S2']['56Fe'] == pytest.approx(27.0)
    assert H.highest_limits(out) == {'56Fe': pytest.approx(27.0)}


def test_no_window_gives_no_limits():
    assert H.detection_limits({'type': 'sample_data', 'sample_name': 'A'}, 'Counts') == {}


def test_auto_range_log_covers_every_particle_and_limits():
    vals = np.concatenate([np.full(995, 100.0), np.full(5, 1e6)])
    low, high, n_out = H.auto_x_range(vals, [10.0], log_x=True)
    assert low == pytest.approx(8.0)
    assert high == pytest.approx(1.25e6)
    assert n_out == 0


def test_auto_range_linear_starts_at_zero():
    low, high, _ = H.auto_x_range([10.0, 20.0, 30.0], [50.0], log_x=False)
    assert low == 0.0
    assert high == pytest.approx(52.5)


def test_auto_range_empty_is_none():
    assert H.auto_x_range([], [5.0]) is None
