"""Concentrations of ionic standards, in their names and in ppb."""
import pytest

from core.calibration.concentrations import PPB, concentration_in, in_ppb


@pytest.mark.parametrize("name, expected", [
    ("Au 5 ppb", (5.0, "ppb")),
    ("Au_0.5ppb", (0.5, "ppb")),
    ("5 µg/L", (5.0, "µg/L")),
    ("5 ug L-1", (5.0, "µg/L")),
    ("Std 500 ppt", (500.0, "ppt")),
    ("500 ng/L Ag", (500.0, "ng/L")),
    ("0.01 PPM", (0.01, "ppm")),
    ("2 mg/L", (2.0, "mg/L")),
    ("Blank 3", (0.0, None)),
    ("standard 10", (10.0, None)),
    ("20 gold", (20.0, None)),
    ("gold", None),
])
def test_the_concentration_in_a_name(name, expected):
    assert concentration_in(name) == expected


def test_every_unit_in_ppb():
    assert {unit: in_ppb(2.0, unit) for unit in PPB} == {
        "ppb": 2.0, "µg/L": 2.0, "ppm": 2000.0, "mg/L": 2000.0, "ppt": 0.002, "ng/L": 0.002}
