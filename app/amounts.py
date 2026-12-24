"""Mass, moles and diameter of a project's particles, from its calibration.

:func:`isotope_factors` collects what the calibration, the mass fractions and
the periodic table say about each isotope of a sample; the maths is in
:mod:`core.calibration.amounts`.
"""
from __future__ import annotations

from core.calibration.amounts import IsotopeFactors, with_amounts
from core.model import isotopes_of


def isotope_factors(window, sample_name):
    """What turns the counts of each selected isotope into amounts, in one sample.

    Args:
        window (MainWindow): Window holding the project.
        sample_name (str): Sample; mass fractions can differ between samples.

    Returns:
        dict[str, IsotopeFactors]: By name of the isotope.
    """
    service, table = window.mass_fraction_service, window.periodic_table_info
    factors = {}
    for isotope in isotopes_of(window.selected_isotopes):
        element = isotope.element
        factors[isotope.name] = IsotopeFactors(
            window.calibration.counts_per_fg(isotope.name),
            table.get_mass_by_element(element) or float(isotope.mass),
            service.get_mass_fraction(element, sample_name),
            service.get_molecular_weight(element, sample_name),
            table.get_density_by_element(element),
            service.get_element_density(element, sample_name))
    return factors


def update_amounts(window, sample_name):
    """Work out mass, moles and diameter again for the particles of one sample.

    The table stays the same object when no value changes, so what was made
    from it stays valid.

    Args:
        window (MainWindow): Window holding the project.
        sample_name (str): Sample to update.
    """
    particles = window.sample_particle_data[sample_name]
    updated = with_amounts(particles, isotope_factors(window, sample_name))
    if updated.same_as(particles):
        return
    window.sample_particle_data[sample_name] = updated
    if window.multi_element_particles is particles:
        window.multi_element_particles = updated
