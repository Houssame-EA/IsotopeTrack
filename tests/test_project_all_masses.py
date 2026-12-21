"""Loading a project keeps one mass per channel, so the sensitivity folders still match."""

from save_export.project_manager import merged_instrument_masses

INSTRUMENT = [22.98665, 23.98126, 27.97365, 55.93174, 206.97588]
SELECTED = {'Na': [22.98977], 'Si': [27.97693], 'Fe': [55.93494]}


def test_tabulated_masses_are_not_added_next_to_measured_ones():
    assert merged_instrument_masses(INSTRUMENT, SELECTED) == INSTRUMENT


def test_list_polluted_by_an_earlier_save_is_cleaned():
    polluted = INSTRUMENT + [22.98977, 27.97693, 55.93494]
    assert merged_instrument_masses(polluted, SELECTED) == INSTRUMENT


def test_selected_mass_without_a_measured_one_is_kept():
    out = merged_instrument_masses(INSTRUMENT, dict(SELECTED, Au=[196.96657]))
    assert 196.96657 in out and len(out) == len(INSTRUMENT) + 1


def test_reserve_masses_are_measured_masses():
    out = merged_instrument_masses(INSTRUMENT[:2], SELECTED, reserve={'S': [27.97365]})
    assert out == [22.98665, 23.98126, 27.97365, 55.93494]


def test_no_saved_list_falls_back_to_selected_masses():
    assert merged_instrument_masses(None, SELECTED) == [22.98977, 27.97693, 55.93494]
