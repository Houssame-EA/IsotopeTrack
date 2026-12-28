"""Tests of the names of samples: short ones for figures, samples measured again, and blanks."""
import pytest

from core.sample_names import group_names, is_blank, short_names, shortened, without_time
from results.figure_builder.charts.categorical import shorter_combinations
from results.insights.replicates import auto_group_map

LONG = [
    "LiqQuant_34kyrBP_TGN161DB_N136_blank_2022-12-13_16h50m16s",
    "LiqQuant_34kyrBP_TGN161DB_N136_3_2022-12-13_17h08m08s",
    "LiqQuant_13kyrBP_TGP85DA_N151_2_2022-12-13_16h25m11s",
    "LiqQuant_10kyrBP_TGP170DA_N122_4_2022-12-13_15h57m26s",
    "LiqQuant_10kyrBP_TGP170DA_N122_1_2022-12-13_15h42m14s",
]


def test_long_names_keep_what_tells_them_apart():
    assert list(short_names(LONG).values()) == [
        "34kyrBP_N136_blank", "34kyrBP_N136_3", "13kyrBP_N151_2", "10kyrBP_N122_4", "10kyrBP_N122_1"]


def test_names_that_are_short_enough_stay():
    names = ["A6_25X_1", "A6_25X_2", "B7_10X_1"]
    assert short_names(names) == {name: name for name in names}
    assert short_names([]) == {}


@pytest.mark.parametrize("names, expected", [
    (["Ag+TiO2+CeO2(50ppt_7000000x_30000000x)", "2710a_100000x"], ["Ag+TiO2+CeO2", "2710a_100000x"]),
    (["one very long sample name with words 1", "one very long sample name with words 2"],
     ["one very long sa…words 1", "one very long sa…words 2"]),
    ([f"Run_2022_long_name_of_{number}" for number in (1, 2)],
     ["long_name_of_1", "long_name_of_2"]),
    (["Same sample_2022-12-13_16h50m16s", "Same sample_2022-12-13_17h50m16s"],
     ["16h50m16s", "17h50m16s"]),
])
def test_what_is_left_out(names, expected):
    assert list(short_names(names).values()) == expected


def test_short_names_stay_different():
    names = [f"A very long name of a sample (number {number}) of the day" for number in range(30)]
    assert len(set(short_names(names).values())) == 30


@pytest.mark.parametrize("name, plain", [
    ("N122_1_2022-12-13_15h42m14s", "N122_1"), ("N122_1_20221213", "N122_1"), ("N122 1 2022-12-13 15:42:14", "N122 1"),
    ("Au_2024", "Au_2024"), ("2022-12-13", "2022-12-13"), ("Pb_20000000x", "Pb_20000000x")])
def test_the_time_of_a_name(name, plain):
    assert without_time(name) == plain


def test_the_time_does_not_hide_samples_measured_again():
    assert auto_group_map(LONG) == {LONG[3]: "LiqQuant_10kyrBP_TGP170DA_N122", LONG[4]: "LiqQuant_10kyrBP_TGP170DA_N122"}


@pytest.mark.parametrize("name, blank", [("Blank", True), ("N136_blank", True), ("MQ1", True), ("Milli-Q 2", True),
                                         ("blk_3", True), ("blanket", False), ("Au", False), ("Mont Blancs", False)])
def test_blanks_by_their_names(name, blank):
    assert is_blank(name) is blank


def test_groups_and_texts():
    short = short_names(LONG)
    group = "LiqQuant_10kyrBP_TGP170DA_N122"
    names = {**short, **group_names(short, [(group, LONG[3:]), (LONG[2], LONG[2:3])])}
    assert names[group] == "10kyrBP_N122"
    assert shortened(f"Higher in {group} than in {LONG[1]} and {LONG[3]}", names) == (
        "Higher in 10kyrBP_N122 than in 34kyrBP_N136_3 and 10kyrBP_N122_4")
    assert group_names({"a_1": "a_1", "a_2": "a_2"}, [("a", ["a_1", "a_2"])]) == {"a": "a"}


def test_long_combinations_stay_different():
    labels = ["Si", "Si + Ti + Al + Na", "Si + Ti + Al + Na + Fe", "Si + Ti + Al + Mg + Fe", "Fe + Cu + Pb + Zn + Ag + Au"]
    assert shorter_combinations(labels) == ["Si", "Si + Ti + Al + Na", "Si + Ti + Al + Na + Fe",
                                            "Si + Ti + Al + Mg + Fe", "Fe + Cu + Pb + 3 more"]
