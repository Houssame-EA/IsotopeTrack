"""One isotope and its name: core/model/isotope.py and core/io/isotopes.py."""
import pytest

from core.io.isotopes import (
    from_project,
    new_name,
    old_name,
    saved_name,
    session_from_file,
    session_to_file,
    signals_from_project,
    signals_to_project,
    standard_ranges_from_project,
    standard_ranges_to_project,
    to_project,
)
from core.model import Isotope, element_data, isotope_at, isotopes_by_name, isotopes_of

IRON = Isotope(55.934942, "Fe")
SELECTION = {"Fe": [55.934942], "Au": [196.966569]}


def test_the_name_of_an_isotope():
    """Mass number and symbol; the name gives the isotope back."""
    assert IRON.name == "56Fe"
    assert Isotope.named("56Fe") == Isotope(55.93494, "Fe")
    assert Isotope.named("999Xx") == Isotope(999.0, "Xx")


@pytest.mark.parametrize("text", ["Fe-55.9349", "Fe", "56", "", "56fe", "Not Valid"])
def test_a_text_that_names_no_isotope_is_refused(text):
    """It is not taken for another isotope."""
    with pytest.raises(ValueError):
        Isotope.named(text)


def test_the_isotopes_of_a_selection():
    """They come in the order of the selection, and sort by mass."""
    selection = {"Pb": [205.974466, 207.976652], "Fe": [55.934942]}
    assert [i.name for i in isotopes_of(selection)] == ["206Pb", "208Pb", "56Fe"]
    assert [i.name for i in sorted(isotopes_of(selection))] == ["56Fe", "206Pb", "208Pb"]
    assert isotopes_by_name(selection)["56Fe"] == IRON
    assert isotopes_of({}) == isotopes_of(None) == [] and isotopes_by_name(None) == {}


def test_the_isotope_at_a_mass():
    """A mass without an isotope is not taken for the closest one."""
    assert isotope_at(57.9353, ["58Fe", "58Ni", "60Ni"]) == "58Ni"
    assert isotope_at(60.0, ["58Fe", "58Ni", "60Ni"]) == "60Ni"
    assert isotope_at(74.9216, ["111Cd"]) is None and isotope_at(56.0, []) is None
    assert isotope_at(111.3, ["111Cd"], within=0.3) is None
    assert isotope_at(55.93) == "56Fe" and isotope_at(5.5) is None


def test_every_isotope_of_the_periodic_table_has_its_own_name():
    """The name is the label of the periodic table, and also comes from a project file."""
    isotopes = [(Isotope(isotope["mass"], element["symbol"]), isotope["label"])
                for element in element_data() for isotope in element["isotopes"]]
    assert len(isotopes) > 300
    assert [i.name for i, _ in isotopes] == [label for _, label in isotopes]
    assert all(Isotope.named(i.name) == i for i, _ in isotopes)
    assert all(new_name(old_name(i)) == new_name((i.element, i.mass)) == i.name for i, _ in isotopes)
    assert len({i.name for i, _ in isotopes}) == len({old_name(i) for i, _ in isotopes}) == len(isotopes)


def test_the_periodic_table_is_a_new_list_each_time():
    """A window that changes it does not change it for the others."""
    element_data()[0]["symbol"] = "changed"
    assert element_data()[0]["symbol"] == "H"


def test_the_signals_in_files():
    """By mass, as version 1.15 finds them, and with the mass of the selection."""
    assert signals_to_project({"56Fe": "iron", "197Au": "gold", "48Ti": "titanium"}, SELECTION) == {
        55.934942: "iron", 196.966569: "gold", 47.94795: "titanium"}
    assert signals_to_project(None, None) == {}
    signals = {196.966569: "gold", 55.934942: "iron"}
    named, others = signals_from_project(signals, SELECTION)
    assert list(named.items()) == [("197Au", "gold"), ("56Fe", "iron")] and others == {}


def test_the_signals_of_older_projects():
    """By the measured mass, one for two isotopes, and of isotopes that were taken out."""
    signals = {57.93: "both", 55.95: "iron", 196.97: "gold", 107.0: "silver"}
    selection = {"Fe": [55.934942, 57.93328], "Ni": [57.93535], "Au": [196.966569], "Hg": [201.97]}
    named, others = signals_from_project(signals, selection)
    assert named == {"58Fe": "both", "58Ni": "both", "56Fe": "iron", "197Au": "gold"}
    assert list(others.values()) == ["silver"] and isotope_at(106.9, others)
    assert signals_from_project(None, None) == ({}, {})


def test_names_in_files():
    """What is no isotope keeps its name, so that nothing is lost."""
    assert saved_name("56Fe") == "Fe-55.9349" and new_name("Fe-55.9349") == "56Fe"
    assert saved_name("56Fe", {"56Fe": Isotope(55.9351, "Fe")}) == "Fe-55.9351"
    for other in ("MDL", "Soil 2709a", None):
        assert saved_name(other) == new_name(other) == other


def project():
    """A project as the app keeps it."""
    region = {"bounds": (1.0, 2.0), "scope": "element", "element_key": "56Fe"}
    return {
        "selected_isotopes": SELECTION,
        "sample_parameters": {"S": {"56Fe": {"sigma": 0.55}, "63Cu": {"sigma": 0.6}}},
        "element_thresholds": {"S": {"197Au": {"threshold": 3.0}}, "T": {}},
        "element_limits": {}, "detection_states": {"S": {"56Fe": "changed"}},
        "sample_detected_peaks": {"S": {"56Fe": [{"left_idx": 1}], "197Au": []}},
        "isotope_method_preferences": {"56Fe": "Weighted"},
        "saturation_limit_overrides": {"197Au": 900.0},
        "calibration_results": {"Weight Method": {"transport_rate": 0.01},
                                "Ionic Calibration": {"56Fe": {"zero": {"slope": 1.0}}}},
        "_exclusion_regions_by_sample": {"S": [region, {"bounds": (3.0, 4.0), "scope": "sample",
                                                       "element_key": None}]},
        "ionic_session": session(), "current_sample": "S"}


def session():
    """The state of the sensitivity window."""
    return {"calibration_results": {"56Fe": {"zero": {"slope": 1.0}}},
            "sensitivity_overrides": {"197Au": {"slope": 2.0}},
            "isotope_method_preferences": {"56Fe": "Weighted"},
            "excluded_points": {"56Fe": ["std 1"]},
            "time_exclusions_element": {("std 1", "56Fe"): [(1.0, 2.0)]},
            "table_data": {"headers": ["56Fe [ppb]"], "header_internal_data": {"1": "56Fe"}}}


def test_a_project_is_written_with_the_old_names():
    """The ones that version 1.15 looks for; an isotope no longer selected too."""
    kept = project()
    saved = to_project(kept, SELECTION)
    assert kept == project()
    assert set(saved["sample_parameters"]["S"]) == {"Fe-55.9349", "Cu-62.9296"}
    assert set(saved["sample_detected_peaks"]["S"]) == {("Fe", 55.934942), ("Au", 196.966569)}
    assert saved["element_thresholds"] == {"S": {"Au-196.9666": {"threshold": 3.0}}, "T": {}}
    assert saved["detection_states"] == {"S": {"Fe-55.9349": "changed"}}
    assert saved["isotope_method_preferences"] == {"Fe-55.9349": "Weighted"}
    assert saved["saturation_limit_overrides"] == {"Au-196.9666": 900.0}
    assert set(saved["calibration_results"]["Ionic Calibration"]) == {"Fe-55.9349"}
    assert saved["calibration_results"]["Weight Method"] == {"transport_rate": 0.01}
    regions = saved["_exclusion_regions_by_sample"]["S"]
    assert [region["element_key"] for region in regions] == ["Fe-55.9349", None]
    assert saved["ionic_session"] == session_to_file(session(), SELECTION)
    assert saved["_display_label_to_element"]["56Fe"] == ("Fe", 55.934942, "Fe-55.9349")


def test_a_project_is_read_with_the_names_of_the_app():
    """Reading gives back what was saved."""
    read = from_project(to_project(project(), SELECTION))
    read.pop("_display_label_to_element")
    assert read == project()
    assert from_project({"current_sample": "S"}) == {"current_sample": "S"}


def test_a_sensitivity_session():
    """Also saved with the old names, and read back the same."""
    saved = session_to_file(session(), SELECTION)
    assert set(saved["calibration_results"]) == set(saved["excluded_points"]) == {"Fe-55.9349"}
    assert set(saved["sensitivity_overrides"]) == {"Au-196.9666"}
    assert set(saved["time_exclusions_element"]) == {("std 1", "Fe-55.9349")}
    assert saved["table_data"]["header_internal_data"] == {"1": "Fe-55.9349"}
    assert session_from_file(saved) == session()


def test_the_time_ranges_of_ionic_standards():
    """Version 1.15 finds them by the whole mass; one that it saved is read back as well."""
    gold = {"bounds": (0.5, 1.0), "scope": "element", "element_key": "197Au"}
    iron = {"bounds": (2.0, 3.0), "scope": "element", "element_key": "56Fe"}
    whole = {"bounds": (4.0, 5.0), "scope": "sample", "element_key": None}
    ranges = {"5 ppb": [gold, iron, whole], "blank": []}
    selected = [Isotope(196.9666, "Au")]
    of_isotope, of_all = standard_ranges_to_project(ranges, selected)
    assert of_isotope == {("5 ppb", "Au-196.9666"): [(0.5, 1.0)],
                          ("5 ppb", f"Fe-{Isotope.named('56Fe').mass}"): [(2.0, 3.0)]}
    assert of_all == {"5 ppb": [(4.0, 5.0)]}
    assert standard_ranges_from_project(of_isotope, of_all) == {"5 ppb": [gold, iron, whole]}
    assert standard_ranges_from_project(None, None) == {}
