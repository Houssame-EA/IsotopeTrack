"""Isotope lists in the canvas results go from the lowest mass to the highest."""

from results.utils_sort import sort_elements_by_mass, sort_isotopes_by_mass

LABELS = ['107Ag', '115In', '208Pb', '23Na', '27Al', '56Fe', 'Total']
ORDER = ['23Na', '27Al', '56Fe', '107Ag', '115In', '208Pb', 'Total']


def test_mass_is_read_wherever_it_is_written():
    assert sort_isotopes_by_mass(LABELS) == ORDER
    assert sort_elements_by_mass(['Pb208', '⁵⁶Fe', 'Ag-107']) == ['⁵⁶Fe', 'Ag-107', 'Pb208']


def test_figures_list_isotopes_by_mass():
    from results.figures.base.particles import isotopes
    assert isotopes({'selected_isotopes': [{'label': label} for label in LABELS]}) == ORDER
