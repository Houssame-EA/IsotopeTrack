"""Mass, moles and diameter follow the calibration."""

import math
import pickle

import numpy as np
import pytest

from app.amounts import isotope_factors, update_amounts
from app.calibration import install_window_attributes
from core.calibration.amounts import AMOUNT_FIELDS, IsotopeFactors, with_amounts
from core.model import Calibration, ParticleTable
from tests import one_by_one

STORES = [list, ParticleTable.from_dicts]
IRON = IsotopeFactors(4.0, 55.845, 0.7, 159.69, 7.874, 5.24)
TITANIUM = IsotopeFactors(2.0, 47.867, 1.0, 47.867, 4.506, None)
UNCALIBRATED = IsotopeFactors(None, 107.868, 1.0, None, 10.49, 10.49)
FACTORS = {"56Fe": IRON, "48Ti": TITANIUM, "107Ag": UNCALIBRATED}


def particles():
    """Particles as detection makes them, with some unusual counts."""
    return [
        {"start_time": 0.1, "elements": {"56Fe": 80.0, "48Ti": 10}},
        {"start_time": 0.2, "elements": {"107Ag": 30.0}},
        {"start_time": 0.3, "elements": {"56Fe": 0.0, "48Ti": -3.0, "208Pb": 9.0}},
        {"start_time": 0.4, "elements": {}},
        {"start_time": 0.5, "elements": {"107Ag": 30.0, "56Fe": 12.0}},
    ]


def close(a, b):
    """Whether two particles hold the same keys and, but for rounding, values."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    return a == b or (isinstance(a, float) and math.isclose(a, b, rel_tol=1e-12))


@pytest.mark.parametrize("store", STORES)
def test_amounts_follow_the_formulas(store):
    p, silver, none, empty, both = with_amounts(store(particles()), FACTORS).to_dicts()
    mass = 80.0 / 4.0
    assert p["element_mass_fg"] == {"56Fe": mass, "48Ti": 5.0}
    assert p["particle_mass_fg"]["56Fe"] == pytest.approx(mass / 0.7)
    assert p["mass_fg"] == p["particle_mass_fg"]
    assert p["element_moles_fmol"]["56Fe"] == pytest.approx(mass / 55.845)
    assert p["particle_moles_fmol"]["56Fe"] == pytest.approx(mass / 0.7 / 159.69)
    size = p["element_diameter_nm"]["56Fe"]
    assert 7.874 * math.pi / 6 * (size * 1e-7) ** 3 * 1e15 == pytest.approx(mass)
    size = p["particle_diameter_nm"]["56Fe"]
    assert 5.24 * math.pi / 6 * (size * 1e-7) ** 3 * 1e15 == pytest.approx(mass / 0.7)
    assert p["particle_diameter_nm"]["48Ti"] == p["element_diameter_nm"]["48Ti"]
    assert p["totals"]["total_element_mass_fg"] == pytest.approx(25.0)
    assert p["mass_percentages"] == pytest.approx({"56Fe": 80.0, "48Ti": 20.0})
    assert sum(p["mole_percentages"].values()) == pytest.approx(100.0)
    assert p["densities_used"]["48Ti"] == {"element_density": 4.506, "compound_density": None}
    assert all(silver[name] == {"107Ag": 0} for name in AMOUNT_FIELDS)
    assert silver["molar_masses"] == {"107Ag": 107.868}
    for unknown in (none, empty):
        assert all(unknown[name] == {} for name in AMOUNT_FIELDS)
        assert set(unknown["totals"].values()) == {0}
        assert "mass_percentages" not in unknown
    assert both["mass_percentages"] == {"107Ag": 0, "56Fe": 100.0}


@pytest.mark.parametrize("again", [
    {"56Fe": TITANIUM, "48Ti": IRON, "107Ag": UNCALIBRATED},
    {"56Fe": IsotopeFactors(None, 55.845), "48Ti": TITANIUM},
    {"48Ti": IRON}, {}])
def test_a_second_calibration(again):
    """Isotopes without new factors keep what they had."""
    held = one_by_one.with_amounts(one_by_one.with_amounts(particles(), FACTORS), again)
    table = with_amounts(with_amounts(particles(), FACTORS), again)
    assert all(map(close, table.to_dicts(), held))
    if len(again) == 3:
        assert table.to_dicts() == with_amounts(particles(), again).to_dicts()


def test_a_table_does_not_change():
    table = ParticleTable.from_dicts(particles())
    assert with_amounts(table, FACTORS) is not table
    assert table.to_dicts() == particles()


def test_densities_are_kept_once():
    held = with_amounts(particles() * 500, FACTORS).to_dicts()
    table = ParticleTable.from_dicts(held)
    assert not table.irregular
    assert table.to_dicts() == held
    dicts = table.to_dicts()
    dicts[0]["densities_used"]["56Fe"]["element_density"] = 0
    assert table.to_dicts()[0] == held[0]
    assert pickle.loads(pickle.dumps(table)).to_dicts() == held
    some = np.arange(0, len(held), 7)
    assert table.take(some).to_dicts() == [held[i] for i in some]
    other = with_amounts(ParticleTable.from_dicts(particles()),
                         {"56Fe": IsotopeFactors(1.0, 55.845, 1.0, None, 1.5, 2.5)})
    joined = ParticleTable.joined([table, other, ParticleTable.from_dicts(particles())])
    assert joined.to_dicts() == held + other.to_dicts() + particles()
    with pytest.raises(TypeError):
        table.entries("densities_used", ["56Fe"])


def test_objects_that_all_differ_stay_objects():
    held = [{"elements": {"56Fe": 1.0}, "densities_used": {"56Fe": {"d": float(i)}}}
            for i in range(2000)]
    table = ParticleTable.from_dicts(held)
    assert table.irregular == {"densities_used"}
    assert table.to_dicts() == held
    few = ParticleTable.from_dicts(held[:3])
    assert ParticleTable.joined([table, few]).to_dicts() == held + held[:3]


@install_window_attributes
class Window:
    """What the calculation reads from the main window."""

    class Service:
        """Mass fractions that differ in one sample."""

        def get_mass_fraction(self, element, sample):
            """0.5 in sample B."""
            return 0.5 if element == "Fe" and sample == "B" else 1.0

        def get_molecular_weight(self, element, sample):
            """No compound."""
            return None

        get_element_density = get_molecular_weight

    class Periodic:
        """Only iron."""

        def get_mass_by_element(self, element):
            """Atomic mass."""
            return 55.845 if element == "Fe" else None

        def get_density_by_element(self, element):
            """Density."""
            return 7.874

    def __init__(self):
        self.mass_fraction_service, self.periodic_table_info = self.Service(), self.Periodic()
        self.selected_isotopes = {"Fe": [55.9349], "Ti": [47.9479]}
        self.calibration = Calibration()
        self.average_transport_rate = np.array([0.01])
        self.isotope_method_preferences = {"Fe-55.9349": "Weighted"}
        self.calibration_results = {"Ionic Calibration": {
            "Fe-55.9349": {"zero": {"slope": 10.0}, "weighted": {"slope": np.array([20.0])}},
            "Ti-47.9479": {"zero": {}, "simple": {"slope": 5.0}}}}
        self.sample_particle_data = {s: ParticleTable.from_dicts(particles()) for s in "AB"}
        self.multi_element_particles = self.sample_particle_data["A"]

    def get_formatted_label(self, key):
        """Label of an isotope key."""
        return {"Fe-55.9349": "56Fe", "Ti-47.9479": "48Ti"}[key]


def test_factors_of_a_sample():
    window = Window()
    factors = isotope_factors(window, "A")
    assert factors["56Fe"].counts_per_fg == pytest.approx(20.0 / 10)
    assert factors["48Ti"].counts_per_fg == pytest.approx(5.0 / 10)
    assert factors["56Fe"].mass_fraction == 1.0
    assert isotope_factors(window, "B")["56Fe"].mass_fraction == 0.5
    assert isotope_factors(window, "A")["48Ti"].atomic_mass == 47.9479
    window.average_transport_rate = 0
    assert isotope_factors(window, "A")["56Fe"].counts_per_fg is None


def test_updating_a_sample():
    window = Window()
    other = window.sample_particle_data["B"]
    update_amounts(window, "A")
    held = window.sample_particle_data["A"]
    assert window.multi_element_particles is held
    assert held.to_dicts()[0]["element_mass_fg"] == {"56Fe": 40.0, "48Ti": 20.0}
    assert window.sample_particle_data["B"] is other


def test_the_table_stays_the_same_when_no_value_changes():
    window = Window()
    update_amounts(window, "A")
    held = window.sample_particle_data["A"]
    update_amounts(window, "A")
    assert window.sample_particle_data["A"] is held
    window.average_transport_rate = 0.02
    update_amounts(window, "A")
    assert window.sample_particle_data["A"] is not held
