"""How isotopes, combinations, samples and numbers are written in a figure."""

import enum
import math
import re

from results.figures.base.fonts import formula_command
from results.utils_sort import sort_elements_by_mass
from utils import notation
from utils.unit import units

LABEL_MODES = ["Symbol", "Mass + Symbol", "Atomic Notation"]
"""The ways to write an isotope: ``Fe``, ``56Fe`` and with the mass number raised."""


class Renderer(enum.Enum):
    """What draws a text, and so how raised digits are written in it.

    ``MATHTEXT`` is Matplotlib, which writes them as a formula, and ``HTML`` is
    pyqtgraph and Qt.
    """

    MATHTEXT = "mathtext"
    HTML = "html"


def parse_element_label(label):
    """The symbol and the mass number of an isotope.

    Args:
        label (str): The isotope, such as ``"107Ag"``, ``"Ag107"`` or ``"Ag"``.

    Returns:
        tuple[str, str | None]: The symbol and the mass number, or None for the
        mass number when the label has none. A label that is no isotope comes
        back as the symbol.
    """
    text = str(label or "").strip()
    first = re.fullmatch(r"(\d+)\s*([A-Za-z][A-Za-z]?)\s*([+\-]\d*)?", text)
    if first:
        return first[2], first[1]
    last = re.fullmatch(r"([A-Za-z][A-Za-z]?)\s*(?:[-\s]?\s*(\d+))?\s*([+\-]\d*)?", text)
    return (f"{last[1]}{last[3] or ''}", last[2]) if last else (text, None)


def format_element_label(key, mode, renderer=Renderer.HTML, config=None):
    """Write an isotope, or several with a comma between them, as the user wants.

    Args:
        key (str): The isotopes, such as ``"107Ag"`` or ``"107Ag, 197Au"``.
        mode (str): One of ``LABEL_MODES``.
        renderer (Renderer): What draws the text.
        config (dict | None): The settings of the figure, for the font of the
            formulas in Matplotlib.
    """
    if mode == "Mass + Symbol":
        return key
    formula = renderer == Renderer.MATHTEXT and mode == "Atomic Notation" and formula_command(config)

    def write(name):
        symbol, mass = parse_element_label(name)
        if mode != "Atomic Notation" or not mass:
            return symbol
        return f"$^{{{mass}}}{formula}{{{symbol}}}$" if formula else f"<sup>{mass}</sup>{symbol}"

    return ", ".join(write(name) for name in str(key).split(","))


def format_combination_label(label, mode, renderer=Renderer.HTML, config=None):
    """Write the isotopes of a combination and keep what stands between them, such as ``", "`` or ``" + "``.

    Args:
        label (str): The combination.
        mode (str): One of ``LABEL_MODES``.
        renderer (Renderer): What draws the text.
        config (dict | None): See :func:`format_element_label`.
    """
    parts = re.split(r"(\s*[,+]\s*)", str(label))
    return "".join(part if place % 2 or not part else format_element_label(part, mode, renderer, config)
                   for place, part in enumerate(parts))


def get_display_name(name, config):
    """What a sample is called in a figure.

    Args:
        name (str): The sample.
        config (dict): The settings of the figure, with the names that the user gave.
    """
    return (config.get("sample_name_mappings") or {}).get(name, name)


def isotope_name(isotope, config, renderer=Renderer.MATHTEXT):
    """An isotope as the user wants it written, or the name that the user gave it.

    Args:
        isotope (str): The isotope, such as ``"56Fe"``.
        config (dict): The settings of the figure, with its ``label_mode``.
        renderer (Renderer): Matplotlib (``MATHTEXT``) or pyqtgraph (``HTML``).
    """
    given = (config.get("element_name_mappings") or {}).get(isotope)
    if given and given != isotope:
        return given
    return format_element_label(isotope, config.get("label_mode", "Symbol"), renderer, config)


def combination_name(combination, config, renderer=Renderer.MATHTEXT):
    """The isotopes of a combination as the user wants them written, by mass.

    Args:
        combination (str): The isotopes, such as ``"208Pb, 56Fe"``.
        config (dict): The settings of the figure, with its ``label_mode``.
        renderer (Renderer): Matplotlib (``MATHTEXT``) or pyqtgraph (``HTML``).
    """
    by_mass = ", ".join(sort_elements_by_mass([isotope.strip() for isotope in combination.split(",")]))
    return format_combination_label(by_mass, config.get("label_mode", "Symbol"), renderer, config)


def count_of(number, what):
    """A number of things, such as ``"1 edge"`` or ``"1,420 particles"``.

    Args:
        number (int): How many there are.
        what (str): One of them.
    """
    return f"{number:,} {what}{'' if number == 1 else 's'}"


def chosen_number(value, kind, usual, renderer=Renderer.MATHTEXT):
    """An amount with the decimals and the notation of the Settings.

    Args:
        value (float): The amount, in the unit that the user chose.
        kind (str | None): What it is, see :func:`utils.notation.kind_of_name`.
            None for a number that is always written the same.
        usual (str): How this place writes it while the user leaves the decimals
            and the notation to the app.
        renderer (Renderer): What draws the text.
    """
    form = units.form(kind, "")
    if not form or not math.isfinite(value):
        return usual
    if not form.endswith("e"):
        return format(value, form)
    if not value:
        return "0"
    digits, power = notation.parts(value, units.current.scientific_decimals(kind))
    if not power:
        return digits
    if renderer == Renderer.HTML:
        return f"{digits}×10<sup>{power}</sup>".replace("-", "\u2212")
    return rf"{digits} $\times$ 10$^{{{power}}}$"


def short_number(value, kind=None):
    """A number with three digits that count, such as ``"1,420"`` or ``"0.0123"``.

    Very large and very small numbers are written with a power of ten, for Matplotlib.

    Args:
        value (float): The number.
        kind (str | None): What it is, when it follows the decimals and the
            notation of the Settings, see :func:`chosen_number`.
    """
    return chosen_number(value, kind, _three_digits(value))


def _three_digits(value):
    """A number with three digits that count, see :func:`short_number`."""
    if not value or not math.isfinite(value):
        return f"{value:g}"
    digits, power = f"{value:.2e}".split("e")
    if -4 <= int(power) <= 5:
        return f"{float(f'{digits}e{power}'):,.12g}"
    return rf"{digits} $\times$ 10$^{{{int(power)}}}$"
