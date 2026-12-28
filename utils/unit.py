"""The app's display units: definitions, conversion, formatting and persistence.

Data is always computed and saved in the base units (fg, fmol, nm, ppb).
The units chosen by the user only change what is shown and exported. The
shared :data:`units` object holds the current choice for the whole app and
emits ``unitsChanged`` when it changes, so every window can redraw.

The user chooses them in one place, the page Units & Format of the Settings.
"""
import re
from dataclasses import dataclass

from PySide6.QtCore import QObject, QSettings, Signal

from core.model import ParticleTable
from utils.numeric_format import as_scalar
import logging
_itk_log = logging.getLogger("IsotopeTrack.utils.unit")


# --------------------------------------------------------------------------- #
# Unit factor tables
# --------------------------------------------------------------------------- #

MASS_UNITS = {
    "ag":  1e3,
    "fg":  1.0,
    "pg":  1e-3,
    "ng":  1e-6,
    "µg":  1e-9,
    "mg":  1e-12,
    "g":   1e-15,
}

MOLES_UNITS = {
    "amol": 1e3,
    "fmol": 1.0,
    "pmol": 1e-3,
    "nmol": 1e-6,
    "µmol": 1e-9,
    "mmol": 1e-12,
    "mol":  1e-15,
}

DIAMETER_UNITS = {
    "nm": 1.0,
    "µm": 1e-3,
}

CONCENTRATION_UNITS = {
    "ppt":  1e3,
    "ppb":  1.0,
    "ppm":  1e-3,
    "ng/L": 1e3,
    "µg/L": 1.0,
    "mg/L": 1e-3,
}
"""Dissolved mass concentration, relative to ppb (1 ppb taken as 1 µg/L)."""

NUMBER_FORMATS = ("decimal", "scientific")

USUAL_DECIMALS = {"mass": 4, "moles": 6, "diameter": 2, "concentration": 5, "counts": 4}
"""Decimals of the exported files while the user leaves them to the app."""

SCIENTIFIC_DECIMALS = 2
"""Decimals before the power of ten while the user leaves them to the app."""

BASE_UNITS = {"mass": "fg", "moles": "fmol", "diameter": "nm", "concentration": "ppb"}
"""The unit every value is computed and saved in, by kind."""

FACTORS = {"mass": MASS_UNITS, "moles": MOLES_UNITS, "diameter": DIAMETER_UNITS,
           "concentration": CONCENTRATION_UNITS}


_KIND_OF_TOKEN = {"fg": "mass", "fmol": "moles", "nm": "diameter", "ppb": "concentration"}
_UNIT_TOKEN = re.compile(r"(?<![A-Za-zµ])(fg|fmol|nm|ppb)(?![A-Za-z])")


def kind_of(text) -> str | None:
    """The kind of quantity a label or data key is in, from its base unit.

    ``"Particle Mass (fg)"`` and ``"element_mass_fg"`` give ``"mass"``;
    a label without a base unit gives ``None``.
    """
    if not isinstance(text, str):
        return None
    m = _UNIT_TOKEN.search(text) or re.search(r"_(fg|fmol|nm|ppb)$", text)
    return _KIND_OF_TOKEN[m.group(1)] if m else None


PARTICLE_FIELDS = {
    "element_mass_fg": "mass", "particle_mass_fg": "mass", "mass_fg": "mass",
    "element_moles_fmol": "moles", "particle_moles_fmol": "moles",
    "element_diameter_nm": "diameter", "particle_diameter_nm": "diameter",
}
"""Per-element particle fields that carry a unit, by kind."""

TOTAL_FIELDS = {
    "total_element_mass_fg": "mass", "total_particle_mass_fg": "mass",
    "total_element_moles_fmol": "moles", "total_particle_moles_fmol": "moles",
}
"""Fields of a particle's ``totals`` that carry a unit, by kind."""


def convert_table(table, u):
    """The particles with their unit fields in the units *u*.

    The isotopes that a Particle Classifier keeps behind a group are converted
    too, because figures can show them instead of the group.
    """
    return table.multiplied({f: u.factor(kind) for f, kind in PARTICLE_FIELDS.items()},
                            {f: u.factor(kind) for f, kind in TOTAL_FIELDS.items()})


def base_label(text, u):
    """*text* with the units of *u* put back to the base units."""
    if not isinstance(text, str) or not text:
        return text
    chosen = {u.unit(k): BASE_UNITS[k] for k in BASE_UNITS if u.unit(k) != BASE_UNITS[k]}
    if not chosen:
        return text
    pattern = re.compile(r"(?<![A-Za-zµ])(" + "|".join(re.escape(c) for c in
                                                       sorted(chosen, key=len, reverse=True))
                         + r")(?![A-Za-z])")
    return pattern.sub(lambda m: chosen[m.group(0)], text)


# --------------------------------------------------------------------------- #
# ExportUnits value object
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class ExportUnits:
    """Bundles the user's unit + formatting preferences.

    With the defaults, every place writes its numbers with as many digits as it
    needs. Decimals of None mean that.
    """
    mass_unit: str = "fg"
    moles_unit: str = "fmol"
    diameter_unit: str = "nm"
    number_format: str = "decimal"
    mass_decimals: int | None = None
    moles_decimals: int | None = None
    diameter_decimals: int | None = None
    concentration_unit: str = "ppb"
    concentration_decimals: int | None = None
    counts_decimals: int | None = None

    # ---- Unit labels for CSV headers --------------------------------- #
    @property
    def mass_label(self) -> str:
        return self.mass_unit

    @property
    def moles_label(self) -> str:
        return self.moles_unit

    @property
    def diameter_label(self) -> str:
        return self.diameter_unit

    @property
    def concentration_label(self) -> str:
        return self.concentration_unit

    def unit(self, kind: str) -> str:
        """The chosen unit of *kind* (``mass``, ``moles``, ``diameter`` or ``concentration``)."""
        return {"mass": self.mass_unit, "moles": self.moles_unit,
                "diameter": self.diameter_unit,
                "concentration": self.concentration_unit}.get(kind, BASE_UNITS.get(kind, ""))

    def factor(self, kind: str) -> float:
        """Multiplier from the base unit of *kind* to the chosen unit."""
        table = FACTORS.get(kind)
        return table.get(self.unit(kind), 1.0) if table else 1.0

    def convert(self, value, kind: str):
        """*value* in the base unit of *kind*, returned in the chosen unit.

        Works on numbers, numpy arrays and lists; ``None`` stays ``None``.
        """
        if value is None:
            return None
        f = self.factor(kind)
        if isinstance(value, (list, tuple)):
            return type(value)(v * f if v is not None else None for v in value)
        return value * f

    def to_base(self, value, kind: str):
        """*value* in the chosen unit of *kind*, returned in the base unit."""
        if value is None:
            return None
        f = self.factor(kind)
        if isinstance(value, (list, tuple)):
            return type(value)(v / f if v is not None else None for v in value)
        return value / f

    def relabel(self, text):
        """*text* with every base unit replaced by the chosen one.

        ``"Element Mass (fg)"`` becomes ``"Element Mass (pg)"`` when the mass
        unit is pg; rates such as ``fg/mL`` follow too. Text without a base
        unit is returned unchanged.
        """
        if not isinstance(text, str) or not text:
            return text
        return _UNIT_TOKEN.sub(lambda m: self.unit(_KIND_OF_TOKEN[m.group(0)]), text)

    # ---- Formatters -------------------------------------------------- #
    def decimals(self, kind: str) -> int | None:
        """The decimals that the user chose for *kind*, also ``"counts"``; None for as many as needed."""
        return getattr(self, f"{kind}_decimals", None)

    def scientific_decimals(self, kind: str) -> int:
        """The decimals before the power of ten for *kind*."""
        decimals = self.decimals(kind)
        return SCIENTIFIC_DECIMALS if decimals is None else decimals

    def form(self, kind: str | None, usual: str) -> str:
        """The format of a number that is shown.

        Args:
            kind (str | None): ``mass``, ``moles``, ``diameter``,
                ``concentration`` or ``counts``. Another word, such as
                ``slope``, for what follows the notation only. None for a number
                that is always written the same, such as a time.
            usual (str): The format in this place while the user leaves the
                decimals and the notation to the app, such as ``".3g"``.

        Returns:
            str: Such as ``".2f"`` or ``".3e"``, for :func:`format`.
        """
        if kind is None:
            return usual
        decimals = self.decimals(kind)
        if self.number_format == "scientific":
            return f".{self.scientific_decimals(kind)}e"
        return usual if decimals is None else f"{',' if usual.startswith(',') else ''}.{decimals}f"

    def _format(self, value: float, kind: str) -> str:
        """Render a number in the user's chosen format.

        The value is unwrapped with :func:`utils.numeric_format.as_scalar`
        first. Passing a numpy array straight to ``float()`` only works by way
        of a NumPy deprecation that is scheduled to become an error, and a
        multi-element array raises today.

        Args:
            value (float): Value to set or process.
            kind (str): What it is, for the decimals.
        """
        if value is None:
            return "0"
        try:
            v = float(as_scalar(value))
        except (TypeError, ValueError):
            _itk_log.exception("Handled exception in _format")
            return "0"
        decimals = self.decimals(kind)
        decimals = USUAL_DECIMALS[kind] if decimals is None else decimals
        return f"{v:.{decimals}{'e' if self.number_format == 'scientific' else 'f'}}"

    def fmt_mass(self, mass_fg: float) -> str:
        """Format an internal fg mass in the user's chosen unit + format."""
        factor = MASS_UNITS.get(self.mass_unit, 1.0)
        return self._format(mass_fg * factor, "mass")

    def fmt_moles(self, moles_fmol: float) -> str:
        factor = MOLES_UNITS.get(self.moles_unit, 1.0)
        return self._format(moles_fmol * factor, "moles")

    def fmt_diameter(self, diameter_nm: float) -> str:
        factor = DIAMETER_UNITS.get(self.diameter_unit, 1.0)
        return self._format(diameter_nm * factor, "diameter")

    def fmt_concentration(self, ppb: float) -> str:
        """Format a ppb concentration in the user's chosen unit + format."""
        return self._format(ppb * self.factor("concentration"), "concentration")

    def fmt_counts(self, counts: float) -> str:
        """Format counts in the user's chosen format."""
        return self._format(counts, "counts")

    def fmt_mass_or_zero(self, mass_fg: float) -> str:
        """Format a mass, rendering anything non-positive as a plain "0"."""
        mass_fg = as_scalar(mass_fg)
        return self.fmt_mass(mass_fg) if mass_fg and mass_fg > 0 else "0"

    def fmt_moles_or_zero(self, moles_fmol: float) -> str:
        """Format an amount, rendering anything non-positive as a plain "0"."""
        moles_fmol = as_scalar(moles_fmol)
        return self.fmt_moles(moles_fmol) if moles_fmol and moles_fmol > 0 else "0"

    def fmt_diameter_or_zero(self, diameter_nm: float) -> str:
        """Format a diameter, rendering non-positive values and NaN as "0"."""
        diameter_nm = as_scalar(diameter_nm)
        if not diameter_nm or diameter_nm <= 0:
            return "0"
        try:
            if diameter_nm != diameter_nm:
                return "0"
        except Exception:
            _itk_log.exception("Handled exception in fmt_diameter_or_zero")
            return "0"
        return self.fmt_diameter(diameter_nm)


# --------------------------------------------------------------------------- #
# Persistence (QSettings)
# --------------------------------------------------------------------------- #

_SETTINGS_ORG = "IsotopeTrack"
_SETTINGS_APP = "IsotopeTrack"
_KEY_PREFIX   = "export/units/"


def load_units() -> ExportUnits:
    """Load the user's saved preferences, falling back to defaults for any
    missing / invalid values.
    """
    s = QSettings(_SETTINGS_ORG, _SETTINGS_APP)

    def _get_str(key, default, valid):
        v = s.value(_KEY_PREFIX + key, default)
        return v if v in valid else default

    automatic = str(s.value(_KEY_PREFIX + "automatic_decimals", " ".join(USUAL_DECIMALS)) or "").split()

    def _decimals(kind):
        usual = USUAL_DECIMALS[kind]
        try:
            chosen = max(0, min(12, int(s.value(f"{_KEY_PREFIX}{kind}_decimals", usual))))
        except (TypeError, ValueError):
            _itk_log.exception("Could not read the decimals of the %s", kind)
            return None
        return None if chosen == usual and kind in automatic else chosen

    return ExportUnits(
        mass_unit=_get_str("mass", "fg", MASS_UNITS.keys()),
        moles_unit=_get_str("moles", "fmol", MOLES_UNITS.keys()),
        diameter_unit=_get_str("diameter", "nm", DIAMETER_UNITS.keys()),
        number_format=_get_str("number_format", "decimal", NUMBER_FORMATS),
        mass_decimals=_decimals("mass"),
        moles_decimals=_decimals("moles"),
        diameter_decimals=_decimals("diameter"),
        concentration_unit=_get_str("concentration", "ppb", CONCENTRATION_UNITS.keys()),
        concentration_decimals=_decimals("concentration"),
        counts_decimals=_decimals("counts"),
    )


def save_units(u: ExportUnits) -> None:
    """Keep the choice for the next start.

    Decimals that are left to the app are kept as the usual ones with a note,
    because version 1.15 reads the numbers.
    """
    s = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    s.setValue(_KEY_PREFIX + "mass", u.mass_unit)
    s.setValue(_KEY_PREFIX + "moles", u.moles_unit)
    s.setValue(_KEY_PREFIX + "diameter", u.diameter_unit)
    s.setValue(_KEY_PREFIX + "number_format", u.number_format)
    s.setValue(_KEY_PREFIX + "concentration", u.concentration_unit)
    for kind, usual in USUAL_DECIMALS.items():
        chosen = u.decimals(kind)
        s.setValue(f"{_KEY_PREFIX}{kind}_decimals", usual if chosen is None else int(chosen))
    s.setValue(_KEY_PREFIX + "automatic_decimals", " ".join(kind for kind in USUAL_DECIMALS if u.decimals(kind) is None))


class AppUnits(QObject):
    """The units chosen for the whole app.

    Read :attr:`current` (or use the shortcuts) to show a value; connect to
    ``unitsChanged`` to redraw when the user picks other units.
    """

    unitsChanged = Signal(object)

    def __init__(self):
        super().__init__()
        self._current = None

    @property
    def current(self) -> ExportUnits:
        """The chosen units, loaded from the settings on first use."""
        if self._current is None:
            self._current = load_units()
        return self._current

    def set(self, u: ExportUnits) -> None:
        """Choose *u* for the whole app, save it and tell every window."""
        changed = u != self.current
        self._current = u
        save_units(u)
        if changed:
            self.unitsChanged.emit(u)

    def reload(self) -> None:
        """Read the choice from the settings again."""
        self._current = load_units()

    def unit(self, kind: str) -> str:
        """The chosen unit of *kind*."""
        return self.current.unit(kind)

    def convert(self, value, kind: str):
        """*value* in the base unit of *kind*, returned in the chosen unit."""
        return self.current.convert(value, kind)

    def to_base(self, value, kind: str):
        """*value* in the chosen unit of *kind*, returned in the base unit."""
        return self.current.to_base(value, kind)

    def relabel(self, text):
        """*text* with every base unit replaced by the chosen one."""
        return self.current.relabel(text)

    def form(self, kind, usual):
        """The format of a number that is shown, see :meth:`ExportUnits.form`."""
        return self.current.form(kind, usual)

    def text(self, value, kind, usual):
        """A number as text, with the decimals and the notation of the Settings.

        Args:
            value (float): The number, already in the chosen unit.
            kind (str | None): See :meth:`ExportUnits.form`.
            usual (str): Its format while the user leaves it to the app.
        """
        return format(value, self.current.form(kind, usual))

    def convert_for(self, value, label):
        """*value* converted by the kind named in *label* or data key, if any."""
        kind = kind_of(label)
        return self.current.convert(value, kind) if kind else value

    def setting_for(self, value, data_type):
        """A number typed for a figure of *data_type*, saved in the base unit, in the chosen unit.

        Bin widths, axis ranges and limit lines are saved in fg, fmol or nm
        like the data, so projects stay the same whatever units are chosen.
        Counts and other unit-free numbers come back unchanged.
        """
        kind = kind_of(data_type)
        if not kind or value is None:
            return value
        try:
            return self.current.convert(float(value), kind)
        except (TypeError, ValueError):
            return value

    def saved_for(self, value, data_type):
        """The reverse of :meth:`setting_for`: a number shown in the chosen unit, to save."""
        kind = kind_of(data_type)
        if not kind or value is None:
            return value
        try:
            return self.current.to_base(float(value), kind)
        except (TypeError, ValueError):
            return value

    def base_label(self, text):
        """*text* with the chosen units put back to the base units.

        The reverse of :meth:`relabel`: ``"Element Mass (pg)"`` gives back the
        saved key ``"Element Mass (fg)"`` when the mass unit is pg.
        """
        return base_label(text, self.current)

    def is_default(self) -> bool:
        """True when every chosen unit is the base unit, so nothing changes."""
        return all(self.current.factor(k) == 1.0 for k in FACTORS)

    def convert_input(self, input_data):
        """Canvas data with every particle's masses, moles and diameters in the chosen units.

        The particles are copied, so the main window's data stays in the base
        units. Data without particles, or with the base units chosen, is
        returned as it is.
        """
        if self.is_default() or not isinstance(input_data, dict):
            return input_data
        particles = input_data.get('particle_data')
        if not particles:
            return input_data
        out = dict(input_data)
        out['particle_data'] = convert_table(ParticleTable.of(particles), self.current)
        return out


units = AppUnits()
"""The units of the whole app."""
