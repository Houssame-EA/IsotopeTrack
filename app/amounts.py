"""Mass, moles and diameter of a project's particles, from its calibration.

:func:`isotope_factors` collects what the calibration, the mass fractions and
the periodic table say about each isotope of a sample; the maths is in
:mod:`core.calibration.amounts`.
"""
from __future__ import annotations

from core.calibration.amounts import IsotopeFactors, with_amounts
from utils.numeric_format import as_scalar

METHOD_KEYS = {
    'Force through zero': 'zero',
    'Simple linear': 'simple',
    'Weighted': 'weighted',
    'Manual': 'manual',
}
"""Name of a calibration method on screen to its key in the results."""

def counts_per_fg(window, element_key):
    """Counts given by 1 fg of an isotope.

    Args:
        window (MainWindow): Window holding the calibration.
        element_key (str): Isotope key, such as ``'Pb-207.9766'``.

    Returns:
        float | None: None when the isotope is not calibrated.
    """
    results = window.calibration_results.get("Ionic Calibration", {}).get(element_key) or {}
    chosen = METHOD_KEYS.get(
        window.isotope_method_preferences.get(element_key, 'Force through zero'), 'zero')
    found = results.get(chosen) or next(
        (results[key] for key in ('weighted', 'simple', 'zero', 'manual') if key in results), None)
    rate = as_scalar(window.average_transport_rate)
    if not found or 'slope' not in found or not rate > 0:
        return None
    return as_scalar(found['slope']) / (rate * 1000)


def isotope_factors(window, sample_name):
    """What turns the counts of each selected isotope into amounts, in one sample.

    Args:
        window (MainWindow): Window holding the project.
        sample_name (str): Sample; mass fractions can differ between samples.

    Returns:
        dict[str, IsotopeFactors]: By isotope label.
    """
    service, table = window.mass_fraction_service, window.periodic_table_info
    factors = {}
    for element, isotopes in window.selected_isotopes.items():
        for isotope in isotopes:
            key = f"{element}-{isotope:.4f}"
            factors[window.get_formatted_label(key)] = IsotopeFactors(
                counts_per_fg(window, key),
                table.get_mass_by_element(element) or float(isotope),
                service.get_mass_fraction(key, sample_name),
                service.get_molecular_weight(key, sample_name),
                table.get_density_by_element(element),
                service.get_element_density(key, sample_name))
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
