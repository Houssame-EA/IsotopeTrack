"""A ParticleTable holds exactly what the particle dictionaries held."""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pytest

from core.model import ISOTOPE_FIELDS, ParticleTable

DATA = Path(__file__).parent / "data"


@pytest.fixture
def particles():
    """Four particles covering full, partial, empty and unusual ones."""
    return [
        {"start_time": 0.1, "end_time": 0.2, "left_idx": 3,
         "elements": {"56Fe": 120.0, "48Ti": 35.0},
         "element_mass_fg": {"56Fe": 0.8},
         "totals": {"total_element_mass_fg": 0.8}, "source_sample": "A"},
        {"start_time": 0.3, "end_time": 0.4, "left_idx": 9,
         "elements": {"197Au": 90.0}, "element_mass_fg": {},
         "totals": {}, "source_sample": "A", "is_summed": True},
        {"start_time": 0.5, "end_time": 0.6, "elements": {}},
        {"start_time": 0.7, "end_time": 0.8, "left_idx": 12,
         "elements": {"48Ti": 0.0, "56Fe": 10.0},
         "_classifier_raw": {"elements": {"56Fe": 10.0}}, "source_sample": "B"},
    ]


def random_particles(count, seed=0):
    """Particles with 1 to 4 of 30 isotopes each."""
    rng = np.random.default_rng(seed)
    labels = [f"iso{i}" for i in range(30)]
    out = []
    for i in range(count):
        mine = rng.choice(labels, rng.integers(1, 5), replace=False).tolist()
        out.append({"start_time": float(i), "end_time": i + 0.5,
                    "elements": {e: float(rng.integers(0, 50)) for e in mine},
                    "element_mass_fg": {e: float(rng.random()) for e in mine[:2]}})
    return out


def test_dicts_come_back_unchanged(particles):
    assert ParticleTable.from_dicts(particles).to_dicts() == particles


def test_whole_numbers_and_missing_values_are_kept(particles):
    back = ParticleTable.from_dicts(particles).to_dicts()
    assert type(back[0]["left_idx"]) is int
    assert "left_idx" not in back[2]
    assert back[3]["elements"]["48Ti"] == 0.0
    assert "element_mass_fg" not in back[3]


def test_nan_is_kept():
    back = ParticleTable.from_dicts([{"elements": {"56Fe": float("nan")}}]).to_dicts()
    assert np.isnan(back[0]["elements"]["56Fe"])


def test_no_particles():
    table = ParticleTable.from_dicts([])
    assert len(table) == 0 and table.to_dicts() == []
    assert table.matrix("elements", ["56Fe"]).shape == (0, 1)
    assert len(table.take([])) == 0


def test_real_project_particles_come_back_unchanged():
    """Every particle of the saved test project survives the round trip."""
    with open(DATA / "old_project_v2_expected.pkl", "rb") as f:
        samples = pickle.load(f)["sample_particle_data"]
    assert sum(map(len, samples.values())) > 0
    for original in samples.values():
        assert ParticleTable.from_dicts(original).to_dicts() == original


def test_matrix_matches_reading_the_dicts():
    source = random_particles(500)
    table = ParticleTable.from_dicts(source)
    labels = ["iso3", "not measured", "iso0", "iso29"]
    for field in ("elements", "element_mass_fg", "densities_used"):
        expected = [[p.get(field, {}).get(e, 0) for e in labels] for p in source]
        assert np.array_equal(table.matrix(field, labels), expected)
    assert np.array_equal(table.column("elements", "iso3"),
                          table.matrix("elements", ["iso3"])[:, 0])


def test_rows_with_matches_the_canvas_filter():
    source = random_particles(500)
    wanted = ["iso1", "iso2", "not measured"]
    expected = [i for i, p in enumerate(source)
                if any(p["elements"].get(e, 0) > 0 for e in wanted)]
    assert ParticleTable.from_dicts(source).rows_with(wanted).tolist() == expected


def test_take_matches_picking_from_the_list(particles):
    table = ParticleTable.from_dicts(particles)
    for rows in ([2, 0], [3, 3, 1], [], [-1]):
        assert table.take(rows).to_dicts() == [particles[i] for i in rows]
    mask = np.array([True, False, False, True])
    assert table.take(mask).to_dicts() == [particles[0], particles[3]]
    assert table.take([3, 0]).take([1]).to_dicts() == [particles[0]]
    with pytest.raises(IndexError):
        table.take([4])
    with pytest.raises(IndexError):
        table.take([True, False])


def test_scalar(particles):
    table = ParticleTable.from_dicts(particles)
    assert table.scalar("start_time").tolist() == [0.1, 0.3, 0.5, 0.7]
    assert table.scalar("left_idx", default=-1).tolist() == [3, 9, -1, 12]
    assert table.scalar("SNR").tolist() == [0, 0, 0, 0]


def test_the_table_cannot_be_changed(particles):
    table = ParticleTable.from_dicts(particles)
    with pytest.raises(ValueError):
        table.scalar("start_time")[0] = 5
    table.to_dicts()[0]["elements"]["56Fe"] = 0
    assert table.column("elements", "56Fe")[0] == 120.0


def test_pickle(particles):
    table = pickle.loads(pickle.dumps(ParticleTable.from_dicts(particles)))
    assert table.to_dicts() == particles


def test_isotope_fields_match_the_project_file():
    from save_export.fast_project_io import _ELEMENT_DICT_KEYS
    assert set(ISOTOPE_FIELDS) == set(_ELEMENT_DICT_KEYS)
