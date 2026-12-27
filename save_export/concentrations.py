"""The concentrations of the exported files in the unit of the Settings.

With ppb, the usual one, a file has each column in the unit that it always had.
"""
from __future__ import annotations

from ui.widgets.amounts import unit_title
from utils.numeric_format import as_scalar, fmt
from utils.unit import CONCENTRATION_UNITS, units


def titled(text):
    """A title with the chosen unit.

    Args:
        text (str): Such as ``"LOD (ppb)"``, ``"Slope (cps/ppb)"`` or
            ``"Background (ppt)"``.
    """
    unit = units.unit("concentration")
    return text if unit == "ppb" else unit_title(text.replace("(ppt)", "(ppb)"))


def written(value, form, saved="ppb", per=False):
    """A concentration in the chosen unit.

    Args:
        value (float | None): The concentration.
        form (str): How it is written in the unit that is saved, such as ``".2f"``.
        saved (str): The unit of the value.
        per (bool): Whether it is something per concentration, as a slope is.

    Returns:
        str: The number, or what the files have for a value that is missing.
    """
    unit, value = units.unit("concentration"), as_scalar(value)
    usual = form if unit == "ppb" or form.endswith("e") else ".6g"
    form = usual if per else units.form("concentration", usual)
    if unit == "ppb" or not isinstance(value, (int, float)):
        return fmt(value, form)
    factor = CONCENTRATION_UNITS[unit] / CONCENTRATION_UNITS[saved]
    return fmt(value / factor if per else value * factor, form)
