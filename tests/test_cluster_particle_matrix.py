"""② Cluster, ③ Clusters and the sweep prepare the same matrix, with exact values."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from results.cluster.dialog import DATA_KEY_MAP, ClusteringDisplayDialog
from results.cluster.live import build_view
from results.cluster.particle_matrix import (
    SHARES,
    common_types,
    particle_matrix,
)
from results.cluster.tools import Preprocessor

ELEMENTS = [f"{i}X" for i in range(11)]


def make_particles(count, seed=0):
    """Particles with 0 to 4 elements and every quantity."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        mine = rng.choice([*ELEMENTS, "other"], rng.integers(0, 5), replace=False).tolist()
        p = {key: dict(zip(mine, rng.lognormal(2, 1, len(mine)).tolist()))
             for key in set(DATA_KEY_MAP.values())}
        p["source_sample"] = "AB"[i % 2]
        out.append(p)
    return out


@pytest.mark.parametrize("data_type", list(DATA_KEY_MAP))
def test_values_match_reading_every_element(data_type):
    particles = make_particles(300)
    key = DATA_KEY_MAP[data_type]
    expected = []
    for p in particles:
        row = [p[key].get(e, 0) for e in ELEMENTS]
        if data_type in SHARES:
            total = sum(row)
            row = [v / total * 100 if total > 0 else 0 for v in row]
        expected.append(row)
    assert np.array_equal(particle_matrix(particles, data_type, key, ELEMENTS), expected)


def test_particle_mass_share_uses_the_compound_masses():
    """2 fg of Fe as 3 fg of oxide next to 1 fg of Ti oxide is 75 % and 25 %."""
    particle = {"element_mass_fg": {"56Fe": 2.0, "48Ti": 0.6},
                "particle_mass_fg": {"56Fe": 3.0, "48Ti": 1.0}}
    matrix = particle_matrix([particle, {}], "Particle Mass %", "particle_mass_fg", ["48Ti", "56Fe"])
    assert matrix.tolist() == [[25.0, 75.0], [0.0, 0.0]]


@pytest.mark.parametrize("data_type", SHARES)
def test_every_share_can_be_prepared_for_clustering(data_type):
    data = {"type": "sample_data", "particle_data": make_particles(300)}
    config = {"data_type_display": data_type, "scaling": "None", "min_particle_type_count": 1}
    dlg = SimpleNamespace(node=SimpleNamespace(config=config, input_data=data))
    matrix = ClusteringDisplayDialog._scaled_matrix(dlg, ELEMENTS)[0]
    assert len(matrix) > 0 and np.allclose(matrix.sum(axis=1), 100)
    assert np.array_equal(build_view(data, config, ELEMENTS)["raw"], matrix)


def test_common_types_counts_each_combination():
    matrix = particle_matrix(make_particles(400), "Counts", "elements", ELEMENTS)
    kinds = [frozenset(np.flatnonzero(row > 0)) for row in matrix]
    held = Counter(kinds)
    for least in (1, 2, 5, 1000):
        assert common_types(matrix, least).tolist() == [held[k] >= least for k in kinds]
    assert common_types(matrix[:0], 5).tolist() == []


def test_the_three_places_agree():
    particles = make_particles(500)
    config = {"scaling": "CLR", "min_particle_type_count": 3}
    data = {"type": "multiple_sample_data", "particle_data": particles, "sample_names": ["A", "B"]}
    dlg = SimpleNamespace(node=SimpleNamespace(config=config, input_data=data))
    scaled, samples, kept, raw, _ = ClusteringDisplayDialog._scaled_matrix(dlg, ELEMENTS)
    view = build_view(data, config, ELEMENTS)
    sweep = Preprocessor(particles, ELEMENTS, min_type_count=3)
    assert 0 < len(raw) < 500
    assert np.array_equal(view["scaled"], scaled) and np.array_equal(view["raw"], raw)
    assert np.array_equal(view["kept_index"], kept) and view["samples"].tolist() == samples.tolist()
    assert np.array_equal(sweep.counts_matrix(), raw)
    assert np.flatnonzero(sweep.keep_mask).tolist() == kept.tolist()
