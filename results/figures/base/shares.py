"""The shares of a whole that the slices of a pie stand for."""

from dataclasses import dataclass, field

from results.figures.base.names import Renderer, short_number
from results.figures.base.palette import OTHERS
from results.figures.base.per_ml import format_per_ml
from results.figures.base.pies import Slice
from utils.notation import kind_of_name
from utils.unit import units

REST = "Others"
"""What the shares are called that are too small for a slice of their own."""


@dataclass
class Share:
    """A part of a whole.

    Attributes:
        value (float): How much it is; it decides the size of the slice.
        particles (int): The number of its particles.
        amount (float | None): How much these particles hold, in the kind of
            data of the figure; None when the figure counts particles.
        per_ml (float): The number of its particles in a mL of the sample.
        parts (dict): How much of it each isotope is.
    """

    value: float = 0.0
    particles: int = 0
    amount: float | None = 0.0
    per_ml: float = 0.0
    parts: dict = field(default_factory=dict)

    def __add__(self, other):
        """Both parts together."""
        amount = None if self.amount is None or other.amount is None else self.amount + other.amount
        parts = {isotope: self.parts.get(isotope, 0) + other.parts.get(isotope, 0)
                 for isotope in {**self.parts, **other.parts}}
        return Share(self.value + other.value, self.particles + other.particles, amount,
                     self.per_ml + other.per_ml, parts)


def together(shares):
    """The shares of several samples as those of one.

    Args:
        shares (Iterable[dict]): For each sample what each share stands for → its :class:`Share`.
    """
    found = {}
    for mine in shares:
        for key, share in mine.items():
            found[key] = found[key] + share if key in found else share
    return found


def largest_first(shares, least):
    """The shares by their size, and at the end those that are too small, taken together.

    Args:
        shares (dict): What each stands for → its :class:`Share`.
        least (float): The smallest share with a place of its own, in percent.

    Returns:
        dict: The same with the largest first; :data:`REST` stands for the
        shares below *least*. Empty when there is nothing at all.
    """
    whole = sum(share.value for share in shares.values())
    if not whole > 0:
        return {}
    found, rest = {}, None
    for key, share in sorted(shares.items(), key=lambda item: -item[1].value):
        if share.value / whole * 100 >= least:
            found[key] = share
        else:
            rest = share if rest is None else rest + share
    if rest is not None:
        rest.parts = {}
        found[REST] = rest
    return found


def slices_of(shares, config, name_of, colors, per_ml=False):
    """The slices for the shares of a pie.

    Args:
        shares (dict): What :func:`largest_first` gives.
        config (dict): The settings of the figure: which numbers are written
            and how far a slice stands out.
        name_of (callable): Gives the name to write from what a share stands
            for and the settings.
        colors (dict): What a share stands for → its colour.
        per_ml (bool): Whether the particles are given per mL.

    Returns:
        list[Slice]: The slices, in the direction of the clock.
    """
    whole = sum(share.value for share in shares.values())
    slices = []
    for key, share in shares.items():
        numbers = []
        if config.get("show_percentages", True):
            numbers.append(f"{share.value / whole * 100:.1f}%")
        if config.get("show_counts", True):
            numbers.append(f"{format_per_ml(share.per_ml, Renderer.MATHTEXT, config)} P/mL" if per_ml
                           else f"n = {share.particles:,}")
        if config.get("show_data_values", False) and share.amount is not None:
            numbers.append(amount_text(share.amount, config.get("data_type_display", "Counts")))
        if config.get("show_element_percentages", False) and len(share.parts) > 1:
            numbers.append(_largest_parts(share.parts, config, name_of))
        rest = key == REST
        slices.append(Slice(key, key if rest else name_of(key, config), share.value, numbers,
                            OTHERS if rest else colors[key], (config.get("explode") or {}).get(key, 0.0)))
    return slices


def _largest_parts(parts, config, name_of):
    """The three isotopes that a share holds most of, such as ``"Fe 60%, Ti 40%"``."""
    whole = sum(parts.values()) or 1
    largest = sorted(parts.items(), key=lambda item: -item[1])[:3]
    return ", ".join(f"{name_of(isotope, config)} {amount / whole * 100:.0f}%" for isotope, amount in largest)


def amount_text(amount, kind):
    """An amount with its unit, such as ``"12.3 fg"``.

    Args:
        amount (float): The amount.
        kind (str): The kind of data, one of ``quantities.AMOUNTS``.
    """
    unit = units.unit("mass") if "Mass" in kind else units.unit("moles") if "Moles" in kind else "counts"
    return f"{short_number(amount, kind_of_name(kind))} {unit}"
