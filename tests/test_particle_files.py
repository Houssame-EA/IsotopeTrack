"""Particles written to a project and read back, also by the versions before the tables."""
import gzip
import pickle
import random

import numpy as np
import pytest

from core.io.particles import (
    WHOLE_FIELDS,
    from_project,
    pickled,
    table_from,
    to_project,
    unpickled,
)
from core.model import RAW_KEY, ParticleTable
from save_export.project_reader import _unpack_metadata

LABELS = ["56Fe", "27Al", "48Ti", "208Pb"]


def read_by_1_15(saved):
    """What IsotopeTrack 1.12 to 1.15 make of the particles of a project."""
    count = saved.get("n", 0)
    if count == 0:
        return []
    labels = saved.get("element_labels", [])
    particles = [{} for _ in range(count)]
    for key, values in saved.get("scalars", {}).items():
        for p, value in zip(particles, np.asarray(values, dtype=float).tolist()):
            p[key] = int(value) if key in WHOLE_FIELDS else value
    for key, matrix in saved.get("element_arrays", {}).items():
        for p, row in zip(particles, np.asarray(matrix, dtype=float).tolist()):
            p[key] = {label: v for label, v in zip(labels, row) if v != 0}
    for p in particles:
        p.setdefault("elements", {})
    for i, p in enumerate(particles):
        if saved.get("totals"):
            p["totals"] = {k: float(v[i]) for k, v in saved["totals"].items()}
    for p, extra in zip(particles, saved.get("extras", [])):
        p.update(extra)
    return particles


def particles(count=60, seed=1, amounts=True):
    """Particles as the app makes them, with densities as nested dictionaries."""
    rng = random.Random(seed)
    shared = {label: {"element_density": 1.0 + i, "particle_density": 2.0 + i}
              for i, label in enumerate(LABELS)}
    out = []
    for i in range(count):
        held = rng.sample(LABELS, rng.randint(0 if i % 9 == 0 else 1, 4))
        p = {"start_time": i * 0.01, "end_time": i * 0.01 + 0.001,
             "elements": {label: rng.uniform(1, 900) for label in held}}
        if amounts:
            massive = sorted(held)[:3]
            p["element_mass_fg"] = {label: rng.uniform(0.1, 9) for label in massive}
            p["densities_used"] = {label: shared[label] for label in massive}
            p["totals"] = {"total_element_mass_fg": sum(p["element_mass_fg"].values())}
        out.append(p)
    return out


@pytest.mark.parametrize("amounts", [False, True])
def test_a_table_and_a_list_are_written_the_same_and_read_back(amounts):
    held = particles(amounts=amounts)
    for source in (held, ParticleTable.from_dicts(held)):
        saved = pickle.loads(pickled(to_project(source)))
        assert from_project(saved).to_dicts() == held
        assert read_by_1_15(saved) == held


def test_files_do_not_name_the_classes_of_the_app():
    table = ParticleTable.from_dicts(particles())
    for value in (to_project(table), {"canvas": [{"particle_data": table}]}):
        assert b"ParticleTable" not in pickled(value) and b"core.model" not in pickled(value)


def test_tables_among_the_settings_are_written_as_lists():
    held = particles()
    saved = pickle.loads(pickled({"S": ParticleTable.from_dicts(held), "n": 3}))
    assert saved == {"S": held, "n": 3}
    dicts = [p["densities_used"].get("56Fe") for p in saved["S"]]
    assert len({id(d) for d in dicts if d}) == 1


@pytest.mark.parametrize("at_once", [1, 7, 60, 1000])
def test_a_long_table_is_written_and_read_in_parts(at_once, monkeypatch):
    monkeypatch.setattr("core.io.particles.AT_ONCE", at_once)
    for held in (particles(), []):
        table = ParticleTable.from_dicts(held)
        data = pickled({"canvas": [{"particle_data": table}]})
        assert pickle.loads(data) == {"canvas": [{"particle_data": held}]}
        for read in (unpickled(data)["canvas"][0]["particle_data"], table_from(held)):
            assert isinstance(read, ParticleTable) and read.to_dicts() == held
            assert (read.labels, read.keys, read.total_names) == (table.labels, table.keys, table.total_names)
        assert table_from(table) is table


def test_the_results_of_other_windows_are_a_table_as_soon_as_a_project_is_read():
    held = particles()
    for written in (held, ParticleTable.from_dicts(held)):
        project = {"canvas_workflow": {"workflow_nodes": [
            {"id": 1}, {"id": 2, "batch_output_snapshot": {"particle_data": written}}]}}
        read = _unpack_metadata(gzip.compress(pickled(project)), "gzip")
        found = read["canvas_workflow"]["workflow_nodes"][1]["batch_output_snapshot"]["particle_data"]
        assert isinstance(found, ParticleTable) and found.to_dicts() == held
    assert _unpack_metadata(gzip.compress(pickled({"n": 1})), "gzip") == {"n": 1}


def test_keys_that_fit_nowhere_are_kept_apart():
    held = particles()
    for i, p in enumerate(held):
        p["source_sample"] = "AB"[i % 2]
        if i % 3 == 0:
            p["note"], p["score"] = [i, None], i / 4
        p["_cache"] = object()
    saved = to_project(ParticleTable.from_dicts(held))
    kept = [{k: v for k, v in p.items() if k != "_cache"} for p in held]
    assert from_project(saved).to_dicts() == kept == read_by_1_15(saved)


def test_extras_that_replace_a_quantity_win():
    saved = to_project(particles(8, amounts=False))
    saved["extras"] = [{"elements": {"56Fe": "high"}} if i == 2 else {} for i in range(8)]
    assert from_project(saved).to_dicts() == read_by_1_15(saved)


def test_groups_of_a_classifier_are_left_out():
    held = particles(5, amounts=False)
    for p in held:
        p[RAW_KEY] = {"elements": p["elements"]}
        p["elements"] = {"Group": 1.0}
    assert "extras" not in to_project(ParticleTable.from_dicts(held))


def test_a_sample_without_particles():
    for empty in ([], ParticleTable.from_dicts([])):
        assert to_project(empty)["n"] == 0
        assert len(from_project(to_project(empty))) == 0


def test_whole_numbers_and_missing_values():
    held = [{"start_time": 1.0, "left_idx": 3, "elements": {"a": float("nan"), "b": 0.0}},
            {"start_time": 2.0, "left_idx": 0, "elements": {"b": -1.0}}]
    out = from_project(to_project(held)).to_dicts()
    assert list(out[0]["elements"]) == ["a"] and out[1]["elements"] == {"b": -1.0}
    assert [type(p["left_idx"]) for p in out] == [int, int]


def test_an_autosave_from_before_the_tables_is_restored(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from save_export.autosave import AutosaveManager
    from save_export.fast_project_io import build_metadata
    from ui.main_window import MainWindow
    held = particles()
    w = MainWindow()
    try:
        w.sample_particle_data = {"S": ParticleTable.from_dicts(held)}
        for store in (dict(w.sample_particle_data), {"S": held}):
            payload = {"metadata": build_metadata(w), "sample_particle_data": store}
            (tmp_path / "r.light").write_bytes(pickle.dumps(payload))
            w.sample_particle_data = {}
            AutosaveManager.apply_light_overlay(w, tmp_path / "r.itproj")
            assert isinstance(w.sample_particle_data["S"], ParticleTable)
            assert w.sample_particle_data["S"].to_dicts() == held
    finally:
        w.unsaved_changes = False
        w.close()


def test_the_particles_of_a_batch_come_back_as_a_table():
    from types import SimpleNamespace

    from save_export.project_manager import ProjectManager
    held = [{**p, "source_sample": "a [W1]", "source_window": "W1"} for p in particles()]
    manager = ProjectManager.__new__(ProjectManager)
    manager.main_window = None
    node = SimpleNamespace(selected_windows=None, _kept_parts=None, _saved_output_snapshot={
        "particle_data": ParticleTable.from_dicts(held), "sample_names": ["a [W1]"],
        "mean_signal": {"a [W1]": {}}})
    data = {}
    manager._serialize_batch_output(node, data)
    data = pickle.loads(pickled(data))
    assert data["batch_output_snapshot"]["particle_data"] == held
    back = ParticleTable.of(data["batch_output_snapshot"]["particle_data"])
    assert back.to_dicts() == held
