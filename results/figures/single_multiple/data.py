"""What the Single/Multiple figure shows, worked out from the particles."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from results.detected import detected
from results.figures.base.defaults import EXPORT, FONT, PIE
from results.figures.base.particles import by_sample, is_multi
from results.figures.base.per_ml import conc_meta_available, per_ml_factor
from results.utils_sort import sort_elements_by_mass
from utils.dilution import combined_meta
from utils.unit import kind_of, units

PIES, HEATMAPS = "Pie Charts", "Heatmaps"
CHARTS = (PIES, HEATMAPS)

SUBPLOTS, SIDE_BY_SIDE, COMBINED = "Individual Subplots", "Side by Side Subplots", "Combined View"
DISPLAY_MODES = (SUBPLOTS, SIDE_BY_SIDE, COMBINED)

NUMBER, MASS, MOLES = "Particle Count", "Mass (fg)", "Moles (fmol)"
BASES = (NUMBER, MASS, MOLES)
"""What the shares are made of."""

NAMES = {NUMBER: "Particles", MASS: "Mass", MOLES: "Moles"}

UNITS = {NUMBER: ("P", "P/mL"), MASS: ("fg", "fg/mL"), MOLES: ("fmol", "fmol/mL")}
"""The unit of the amounts, plain and per mL."""

CELLS = ("Quantity", "Percentage", "Both")
"""What stands in the cells of the heatmaps."""

MOST_ROWS = 30
"""How many combinations of several isotopes a heatmap shows at most."""

DEFAULT_CONFIG = {
    "custom_title": "Single vs Multiple Element Analysis",
    "visualization_type": PIES,
    "display_mode": SUBPLOTS,
    "use_particles_per_ml": False,
    "single_threshold": 0.5,
    "multiple_threshold": 0.5,
    "quantity_basis": NUMBER,
    "show_all_quantities": False,
    "cell_value_display": "Quantity",
    "show_percentages": True,
    "explode_slices": False,
    "label_color": "#000000",
    "single_pie_colors": {},
    "multiple_pie_colors": {},
    "use_log_scale": True,
    "show_values": True,
    "colormap": "YlGn",
    "sample_colors": {},
    "sample_name_mappings": {},
    "label_mode": "Symbol",
    **FONT,
    "font_size": 12,
    **PIE,
    "label_distance": 1.15,
    **EXPORT,
    "figsize_w": 16.0,
    "figsize_h": 10.0,
}


@dataclass
class Amounts:
    """How many particles there are, and what they hold.

    Attributes:
        particles (float): Their number.
        mass (float): Their mass.
        moles (float): Their moles.
    """

    particles: float = 0
    mass: float = 0.0
    moles: float = 0.0

    def __add__(self, other):
        """Both together."""
        return Amounts(self.particles + other.particles, self.mass + other.mass, self.moles + other.moles)

    def of(self, basis):
        """The amount on one of the :data:`BASES`."""
        return {NUMBER: self.particles, MASS: self.mass, MOLES: self.moles}[basis]


@dataclass
class Analysis:
    """The combinations of isotopes in the particles of a sample.

    Attributes:
        basis (str): What the shares are made of, one of :data:`BASES`.
        total (Amounts): All particles.
        combinations (dict): Combination, such as ``"208Pb, 56Fe"`` → its :class:`Amounts`.
        single (dict): Those of one isotope that reach the threshold, the largest first.
        multiple (dict): Those of several isotopes, in the same way.
    """

    basis: str
    total: Amounts
    combinations: dict
    single: dict = field(default_factory=dict)
    multiple: dict = field(default_factory=dict)

    def share(self, amounts):
        """The share of some amounts in all particles, in percent."""
        whole = self.total.of(self.basis)
        return amounts.of(self.basis) / whole * 100 if whole else 0.0


def analyses(input_data, config):
    """The combinations of isotopes in the particles of each sample.

    The shares of a sample whose particles have no mass or moles are made of
    the number of particles, whatever the user chose.

    Args:
        input_data (dict | None): The particles of one or several samples.
        config (dict): The settings of the figure.

    Returns:
        dict | None: Sample → its :class:`Analysis`, or None without particles.
    """
    return {name: _analysis(*_count(particles), config)
            for name, particles in by_sample(input_data).items() if particles} or None


def together(found, config):
    """The particles of all samples as those of one.

    Args:
        found (dict): What :func:`analyses` gives.
        config (dict): The settings of the figure.

    Returns:
        Analysis: The combinations of all samples.
    """
    total, combinations = Amounts(), {}
    for analysis in found.values():
        total += analysis.total
        for combination, amounts in analysis.combinations.items():
            combinations[combination] = combinations.get(combination, Amounts()) + amounts
    return _analysis(total, combinations, config)


def basis_of(found):
    """What the figure is made of as a whole: mass or moles when any sample has them.

    Args:
        found (dict): What :func:`analyses` gives.
    """
    return next((analysis.basis for analysis in found.values() if analysis.basis != NUMBER), NUMBER)


def _count(particles):
    """The amounts of all particles, and those of each combination."""
    mass, moles = (detected(particles, name).per_particle() for name in ("element_mass_fg", "element_moles_fmol"))
    combinations = {
        ", ".join(sorted(one.labels)): Amounts(one.count, sum(mass[one.particles].tolist()),
                                               sum(moles[one.particles].tolist()))
        for one in detected(particles, "elements").combinations()}
    return Amounts(len(particles), sum(mass.tolist()), sum(moles.tolist())), combinations


def _analysis(total, combinations, config):
    """The analysis of a sample, with the combinations that reach the thresholds of the figure."""
    chosen = config.get("quantity_basis")
    basis = chosen if chosen in BASES and total.of(chosen) > 0 else NUMBER
    analysis = Analysis(basis, total, combinations)
    ordered = sorted(combinations.items(), key=lambda item: -item[1].of(basis))
    for combination, amounts in ordered:
        several = "," in combination
        least = config.get("multiple_threshold" if several else "single_threshold", 0.5)
        if analysis.share(amounts) >= least:
            (analysis.multiple if several else analysis.single)[combination] = amounts
    return analysis


# ── Per mL ─────────────────────────────────────────────────────────────


def per_ml_factors(input_data, config, samples):
    """What one particle counts for in a mL of each sample.

    Args:
        input_data (dict): The particles of one or several samples.
        config (dict): The settings of the figure.
        samples (Iterable[str]): The samples.

    Returns:
        dict: Sample → its factor, and None → that of all samples together.
        Every factor is 1 when the amounts are not given per mL.
    """
    if not in_ml(input_data, config):
        return dict.fromkeys([*samples, None], 1)
    factors = {name: per_ml_factor(input_data, name) for name in samples}
    if not is_multi(input_data):
        return {**factors, None: next(iter(factors.values()))}
    meta = input_data.get("concentration_meta") or {}
    whole = combined_meta([meta.get(name) for name in samples])
    return {**factors, None: whole["dilution_factor"] / whole["volume_ml"] if whole["volume_ml"] else 0.0}


def in_ml(input_data, config):
    """Whether the amounts are given per mL: the user wants it, and the transport rate is known."""
    return bool(config.get("use_particles_per_ml")) and conc_meta_available(input_data)


def unit_of(basis, per_ml):
    """The unit of an amount, such as ``"P"`` or ``"fg/mL"``, in the units that the user chose."""
    return units.relabel(UNITS[basis][1 if per_ml else 0])


def number_text(value, basis):
    """An amount without its unit: a whole number of particles, or three digits that count."""
    return f"{value:.0f}" if basis == NUMBER else units.text(value, kind_of(basis), ".3g")


# ── The heatmaps ───────────────────────────────────────────────────────


def heatmap(found, factors, several):
    """How much of each combination every sample has.

    Args:
        found (dict): What :func:`analyses` gives.
        factors (dict): What :func:`per_ml_factors` gives.
        several (bool): The combinations of several isotopes, else those of one.

    Returns:
        tuple: The combinations, and an array with the amounts and one with the
        shares in percent, with a column for each sample. A sample in which a
        combination does not reach the threshold has NaN there.
    """
    shown, basis = [analysis.multiple if several else analysis.single for analysis in found.values()], basis_of(found)
    rows = list(dict.fromkeys(combination for mine in shown for combination in mine))
    if several:
        rows = sorted(rows, key=lambda row: -sum(mine[row].of(basis) for mine in shown if row in mine))[:MOST_ROWS]
    else:
        rows = sort_elements_by_mass(rows)
    amounts, shares = np.full((2, len(rows), len(found)), np.nan)
    for column, (name, analysis) in enumerate(found.items()):
        for place, row in enumerate(rows):
            if row in shown[column]:
                amounts[place, column] = shown[column][row].of(basis) * factors[name]
                shares[place, column] = analysis.share(shown[column][row])
    return rows, amounts, shares


# ── The table ──────────────────────────────────────────────────────────


def statistics_table(found, factors, per_ml, several):
    """The numbers behind the figure.

    Args:
        found (dict): What :func:`analyses` gives.
        factors (dict): What :func:`per_ml_factors` gives.
        per_ml (bool): Whether the amounts are given per mL.
        several (bool): Whether there is a column with the sample.

    Returns:
        pandas.DataFrame: For each sample a row with all particles, one with
        those of one and of several isotopes, and one for each combination:
        the number of particles, their mass and moles, and the share.
    """
    rows = []
    for name, analysis in found.items():
        unit = unit_of(analysis.basis, per_ml)
        groups = (("Single Total", analysis.single, "sNPs"), ("Multiple Total", analysis.multiple, "mNPs"))
        lines = [("SUMMARY", "Total", analysis.total, 100.0, "All")]
        for label, mine, what in groups:
            whole = sum(mine.values(), Amounts())
            lines.append(("SUMMARY", label, whole, analysis.share(whole), what))
        lines += [("SINGLE", isotope, amounts, analysis.share(amounts), "sNP")
                  for isotope, amounts in analysis.single.items()]
        lines += [("MULTIPLE", combination, amounts, analysis.share(amounts),
                   f"mNP ({len(combination.split(','))} elem)") for combination, amounts in analysis.multiple.items()]
        for kind, label, amounts, share, what in lines:
            numbers = [number_text(amounts.of(basis) * factors[name], basis) for basis in BASES]
            rows.append([name] * several + [kind, label, *numbers, f"{share:.1f}%", f"{what} {unit}"])
    columns = ["Type", "Combination", "Particles", units.relabel(MASS), units.relabel(MOLES), "%", "Description"]
    return pd.DataFrame(rows, columns=["Sample"] * several + columns)
