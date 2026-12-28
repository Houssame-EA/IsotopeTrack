"""Numbers of particles in a mL of the sample.

The canvas gives them with the particles, as ``concentration_meta``: the volume
of each sample that was measured and its dilution.
"""

import math

from results.figures.base.fonts import font_of, formula_command
from results.figures.base.names import Renderer
from utils import notation
from utils.unit import units


def conc_meta_available(input_data):
    """Whether the volume that was measured is known for any sample, from its transport rate."""
    known = (input_data or {}).get("concentration_meta") or {}
    return isinstance(known, dict) and any(entry and entry.get("te_available") for entry in known.values())


def per_ml_active(config, input_data):
    """Whether a figure shows particles per mL: the user chose it, and it is known.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that reach the figure.
    """
    return config.get("y_axis_unit", "count") == "per_ml" and conc_meta_available(input_data)


def per_ml_factor(input_data, sample):
    """How many particles in a mL of the sample one particle stands for.

    Args:
        input_data (dict | None): The particles that reach the figure.
        sample (str): Name of the sample. With a single one its name does not count.

    Returns:
        float: The dilution divided by the volume in mL, or 0 when it is not known.
    """
    known = (input_data or {}).get("concentration_meta") or {}
    if not isinstance(known, dict) or not known:
        return 0.0
    entry = known.get(sample) or (next(iter(known.values())) if len(known) == 1 else None) or {}
    volume = entry.get("volume_ml") or 0.0
    return entry.get("dilution_factor", 1.0) / volume if volume > 0 else 0.0


def format_per_ml(value, renderer=Renderer.HTML, config=None):
    """Write a number of particles per mL with a power of ten, in the font of the figure.

    Args:
        value (float): The number.
        renderer (Renderer): Matplotlib (``MATHTEXT``) or pyqtgraph (``HTML``).
        config (dict | None): The settings of the figure, for the font.
    """
    if not value or not math.isfinite(value):
        return "0"
    decimals = units.current.scientific_decimals("counts") if notation.is_scientific() else 2
    digits, power = notation.parts(value, decimals)
    if renderer == Renderer.MATHTEXT:
        return rf"${formula_command(config)}{{{digits}\times10^{{{power}}}}}$"
    text = f"{digits}×10<sup>{power}</sup>"
    if not config:
        return text
    font = font_of(config)
    style = f"font-family:'{font.family}'" + ";font-weight:bold" * font.bold + ";font-style:italic" * font.italic
    return f'<span style="{style};">{text}</span>'
