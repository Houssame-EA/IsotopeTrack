"""Mass, moles and diameter of the exported signals of one element.

The calibration, mass fraction and density are the same for all the signals of
an element in a sample, so they are looked up once and used on all its counts.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.model import ParticleTable
from utils.numeric_format import as_scalar

METHOD_KEYS = {
    'Force through zero': 'zero',
    'Simple linear': 'simple',
    'Weighted': 'weighted',
    'Manual': 'manual',
}
"""Name of a calibration method on screen to its key in the results."""


def is_pure_element(mass_fraction):
    """Whether a mass fraction means a pure element (effectively 1.0).

    Args:
        mass_fraction (float): Mass fraction value.

    Returns:
        bool: True if pure element, False otherwise.
    """
    try:
        return math.isclose(float(as_scalar(mass_fraction)), 1.0, abs_tol=1e-6)
    except (TypeError, ValueError):
        return False


def method_data(calibration, method):
    """Results of the chosen calibration method, or of the first one available.

    Args:
        calibration (dict): Calibration results of one element, by method key.
        method (str): Name of the chosen method, as on screen.

    Returns:
        dict: The results, empty when the element has none.
    """
    for key in (METHOD_KEYS.get(method, 'zero'), 'weighted', 'simple', 'zero', 'manual'):
        if key in calibration:
            return calibration[key]
    return {}


@dataclass(frozen=True)
class ElementValues:
    """Turns the counts of one element in one sample into mass, moles and diameter.

    Attributes:
        counts_per_fg (float): Counts given by 1 fg of the element.
        atomic_mass (float): Atomic mass, g/mol.
        mass_fraction (float | None): Share of the element in its compound, or
            None when the element itself is reported.
        molecular_weight (float | None): Of the compound, g/mol.
        density (float | None): Of what is reported, g/cm³; no diameter when None.
        to_diameter (callable): ``(mass_fg, density)`` to a diameter in nm.
    """

    counts_per_fg: float
    atomic_mass: float
    mass_fraction: float | None
    molecular_weight: float | None
    density: float | None
    to_diameter: callable

    @classmethod
    def of(cls, main_window, sample_name, element_key, element, atomic_mass, data_type,
           ionic_data):
        """Look up everything needed for one element of one sample.

        Args:
            main_window: Main window holding the transport rate and mass fractions.
            sample_name (str): Sample name.
            element_key (str): Key of the isotope in the calibration.
            element (str): Element symbol.
            atomic_mass (float): Atomic mass, g/mol.
            data_type (str): ``'particle'`` to report the compound, else ``'element'``.
            ionic_data (dict): Ionic calibration results, by isotope key.

        Returns:
            ElementValues | None: None when the element is not calibrated.
        """
        found = method_data(
            ionic_data.get(element_key) or {},
            main_window.isotope_method_preferences.get(element_key, 'Force through zero'))
        rate = as_scalar(main_window.average_transport_rate)
        if not found or 'slope' not in found or not rate > 0:
            return None
        counts_per_fg = as_scalar(found['slope']) / (rate * 1000)
        if not (counts_per_fg > 0 and atomic_mass > 0):
            return None
        service = main_window.mass_fraction_service
        fraction = service.get_mass_fraction(element_key, sample_name)
        if data_type == 'particle' and not is_pure_element(fraction):
            weight = as_scalar(service.get_molecular_weight(element_key, sample_name))
            density = as_scalar(service.get_element_density(element_key, sample_name))
            fraction = as_scalar(fraction)
        else:
            fraction = weight = None
            density = as_scalar(main_window.periodic_table_info.get_density_by_element(element))
        return cls(counts_per_fg, atomic_mass, fraction, weight if weight and weight > 0 else None,
                   density if density and density > 0 else None, main_window.mass_to_diameter)

    def mass_and_moles(self, counts):
        """Mass and moles of some signals.

        Args:
            counts (np.ndarray): Counts of each signal.

        Returns:
            tuple[np.ndarray, np.ndarray]: Mass (fg) and moles (fmol).
        """
        element_mass = counts / self.counts_per_fg
        mass = element_mass if self.mass_fraction is None else element_mass / self.mass_fraction
        if self.molecular_weight is None:
            return mass, element_mass / self.atomic_mass
        return mass, mass / self.molecular_weight

    def diameters(self, mass):
        """Diameter of spheres of some masses.

        Args:
            mass (np.ndarray): Masses, in fg.

        Returns:
            list[float]: Diameters in nm, empty when the density is not known.
        """
        if self.density is None:
            return []
        return [self.to_diameter(m, self.density) for m in mass.tolist()]


def counts_by_isotope(particles):
    """Counts of each isotope, only from the particles that have it.

    Args:
        particles (list[dict] | ParticleTable): The particles.

    Returns:
        dict[str, tuple[np.ndarray, np.ndarray]]: Isotope to the positions of
        its particles and their counts.
    """
    if isinstance(particles, ParticleTable) and 'elements' in particles.fields:
        return particles.entries('elements', particles.labels)
    if isinstance(particles, ParticleTable):
        particles = particles.to_dicts(['elements'])
    found = {}
    for row, particle in enumerate(particles):
        for label, value in (particle.get('elements') or {}).items():
            rows, values = found.setdefault(label, ([], []))
            rows.append(row)
            values.append(as_scalar(value))
    return {label: (np.array(rows, dtype=np.int64), np.array(values, dtype=float))
            for label, (rows, values) in found.items()}
