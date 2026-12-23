"""Exported files and the assistant's data hold what the particles hold."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results.ai.data import Dataset
from results.detected import detected
from results.results_matrix import CorrelationMatrixNode
from save_export.element_values import ElementValues, method_data
from save_export.export_utils import (
    export_sample_file_with_mass_fractions, export_summary_file_with_mass_fractions,
)
from tests.test_classifier_table import LABELS, classifier, expected, particles
from tests.test_export_integration import (
    ALL_ELEMENTS, DISPLAY_LABEL, ELEMENT_KEY, SAMPLE, _FakeMainWindow,
)
from tools.particle_classifier_relabel import BUCKET_KEY
from utils.unit import ExportUnits

STORES = [list, ParticleTable.from_dicts]


@pytest.fixture(autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def window(store):
    """A project with plain numbers and some unusual particles."""
    w = _FakeMainWindow()
    held = [{"start_time": i / 100, "end_time": i / 100 + 0.001,
             "elements": {DISPLAY_LABEL: c, "56Fe": 3.0}} for i, c in
            enumerate((420.0, 610.5, 0.0, -2.0))]
    held.append({"start_time": 0.9, "end_time": 0.91, "elements": {"56Fe": 5.0}})
    w.sample_particle_data = {SAMPLE: store(held)}
    return w


def exported(w, path, data_type, units):
    """The text of a sample file, without the lines that hold the time."""
    export_sample_file_with_mass_fractions(
        w, SAMPLE, str(path), ALL_ELEMENTS, w.calibration_results["Ionic Calibration"],
        w.element_thresholds[SAMPLE], 2.0, data_type, units)
    return [line for line in path.read_text(encoding="utf-8").splitlines()
            if "Time:" not in line]


@pytest.mark.parametrize("data_type", ["element", "particle"])
@pytest.mark.parametrize("units", [ExportUnits(), ExportUnits(mass_unit="ag")])
def test_sample_file(tmp_path, data_type, units):
    a = exported(window(ParticleTable.from_dicts), tmp_path / "a.csv", data_type, units)
    totals = a[a.index("Totals:") + 2].split(",")
    assert totals[1] == f"{420.0 + 610.5 + 0.0 - 2.0:.4f}"
    rows = a[a.index("Results:") + 2:]
    assert float(totals[1]) == sum(float(r.split(",")[3]) for r in rows)
    assert len(rows) == 5
    assert rows[2].split(",")[3:] == ["0.0000", "0", "0", "0", "0.0000", "0.000000"]
    assert rows[3].split(",")[3:7] == ["-2.0000", "0", "0", "0"]
    assert rows[4].split(",")[3:7] == ["0.0000", "0", "0", "0"]


def test_values_follow_the_calibration():
    w = window(list)
    ionic = {ELEMENT_KEY: {"zero": {"slope": 1000.0}, "weighted": {"slope": 500.0}}}
    w.average_transport_rate = 10.0
    key, _, element, _, mass = ALL_ELEMENTS[0]

    def values(data_type):
        return ElementValues.of(w, SAMPLE, key, element, mass, data_type, ionic)

    fg, fmol = values("element").mass_and_moles(np.array([5.0]))
    assert fg[0] == pytest.approx(5.0 / (1000.0 / (10.0 * 1000)))
    assert fmol[0] == pytest.approx(fg[0] / mass)
    fraction = float(np.ravel(w.mass_fraction_service.get_mass_fraction(key))[0])
    assert values("particle").mass_and_moles(np.array([5.0]))[0][0] == \
        pytest.approx(fg[0] / fraction)
    w.average_transport_rate = 0
    assert values("element") is None


def test_calibration_method_falls_back_to_one_that_exists():
    found = {"weighted": {"slope": 2}, "manual": {"slope": 4}}
    assert method_data(found, "Manual") == {"slope": 4}
    assert method_data(found, "Simple linear") == {"slope": 2}
    assert method_data({"zero": {}, "manual": {"slope": 4}}, "Force through zero") == {}
    assert method_data({}, "Weighted") == {}


def test_summary_uses_every_signal(tmp_path, caplog):
    w = window(list)
    w.find_closest_isotope = lambda isotope, *_: isotope
    w.data_by_sample = {SAMPLE: {106.9051: np.ones(10)}}
    w.time_array_by_sample = {SAMPLE: np.linspace(0, 1, 10)}
    with open(tmp_path / "s.csv", "w", encoding="utf-8") as f:
        export_summary_file_with_mass_fractions(
            w, f, [SAMPLE], ALL_ELEMENTS, [DISPLAY_LABEL], {}, "element", ExportUnits())
    text = (tmp_path / "s.csv").read_text(encoding="utf-8")
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    slope, rate = 1234.5, 12.5
    assert f"{420.0 / (slope / (rate * 1000)):.4f}" in text


def test_assistant_table():
    held = particles("A") + particles("B", seed=1)
    held[3]["original_sample"] = "first"
    held[4]["totals"] = {"total_element_mass_fg": 2.5}
    del held[5]["source_sample"]
    a = Dataset({"type": "sample_data", "sample_name": "S",
                 "particle_data": ParticleTable.from_dicts(held)})
    assert set(a.elements) == set(LABELS) and set(a.samples) == {"A", "B", "S"}
    for column, field in (("counts", "elements"), ("mass_fg", "element_mass_fg"),
                          ("diameter_nm", "element_diameter_nm")):
        for e in LABELS:
            found = a.df[f"{column}_{e}"]
            values = [p[field].get(e, 0) for p in held]
            assert found.fillna(0).tolist() == values
            assert found.notna().tolist() == [v > 0 for v in values]
    for i, p in enumerate(held):
        found = sorted(k for k, v in p["elements"].items() if v > 0)
        assert a.df["combo"][i] == " + ".join(found)
        assert a.df["n_elements"][i] == len(found)
    assert a.df["run"][3] == "first" and a.df["sample"][5] == "S"
    assert a.df["total_mass_fg"].notna().sum() == 1
    assert len(a.particles) == len(held) and a.particles[0] == held[0]
    assert [p["start_time"] for p in a.particles] == [p["start_time"] for p in held]


def test_assistant_sees_the_groups_of_a_classifier():
    node, sent = classifier(ParticleTable.from_dicts, unmatched="passthrough")
    shown = Dataset(sent).df["class"].tolist()
    assert shown == [p[BUCKET_KEY] or "Unclassified" for p in expected(node)]
    assert {"G", "!(56Fe)"} <= set(shown)


def test_names_per_particle_without_values():
    names, count = detected([{"elements": {}}, {}], "elements").names_per_particle()
    assert names.tolist() == ["", ""] and count.tolist() == [0, 0]


@pytest.mark.parametrize("store", STORES)
def test_matrix_with_a_group_named_like_an_isotope(store):
    """Such a group gave an error; it must give what any other name gives."""
    found = []
    for name in ("G", "56Fe"):
        node = CorrelationMatrixNode()
        node.config = dict(node.config, classifier_role="series", min_particles=5)
        node.process_data(classifier(store, group=name)[1])
        found.append(node.extract_matrix_data()["A"])
    plain, same = found
    assert "56Fe (group)" in same["elements"]
    assert [e.replace("56Fe (group)", "G") for e in same["elements"]] == plain["elements"]
    np.testing.assert_array_equal(same["matrix"], plain["matrix"])
    np.testing.assert_array_equal(same["exact_trivial"], plain["exact_trivial"])
    np.testing.assert_array_equal(same["partial_trivial"], plain["partial_trivial"])
