"""The compounds of the elements, for the table of the mass fraction calculator."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from tools.mass_fraction_utils import (
    parse_formula_to_counts,
    reduced_counts_from_formula,
)
from tools.mass_fraction_utils.compound import Compound
from tools.theme import theme


class MassFractionColumn(IntEnum):
    """The columns of the table."""

    ELEMENT = 0
    FORMULA = 1
    MASS_FRACTION = 2
    MOLECULAR_WEIGHT = 3
    COMPOUND_DENSITY = 4
    ELEMENT_DENSITY = 5
    STRUCTURE = 6
    REMARK = 7


HEADERS = ("Element", "Compound", "Mass fraction", "Molar mass (g/mol)", "Density (g/cm³)",
           "Pure element (g/cm³)", "Structure", "")

NUMBERS = (MassFractionColumn.MASS_FRACTION, MassFractionColumn.MOLECULAR_WEIGHT, MassFractionColumn.ELEMENT_DENSITY)


@dataclass
class MassFractionRow:
    """The compound that an element is in.

    Attributes:
        element (str): Symbol of the element.
        formula (str): The compound; empty when a project tells the values but
            not the formula that they are from.
        mass_fraction (float): Part of the mass of the compound that is the element.
        molecular_weight (float): Molar mass of the compound, in g/mol.
        element_density (float): Density of the pure element, in g/cm³.
        compound_density (float): Density of the compound; 0 when it is not known.
        compound (Compound): What the database tells about it.
        differs (bool): Other samples that are chosen have another compound.
        kept (bool): The values are those of the project and were not touched.
    """

    element: str
    formula: str
    mass_fraction: float
    molecular_weight: float
    element_density: float
    compound_density: float
    compound: Compound = field(default_factory=Compound)
    differs: bool = False
    kept: bool = False


class MassFractionTableModel(QAbstractTableModel):
    """The compounds, and what follows from them."""

    def __init__(self, elements, periodic_table_info, parent=None):
        """List the elements as pure ones.

        Args:
            elements (Iterable[str]): Their symbols.
            periodic_table_info (PeriodicTableInfo): Their masses and densities.
            parent (QObject | None): Parent of the model.
        """
        super().__init__(parent)
        self.periodic_table_info = periodic_table_info
        infos = [(info["atomic_number"], element) for element in elements
                 if (info := periodic_table_info.get_element_by_symbol(element))]
        self._known = periodic_table_info.get_all_elements_as_set()
        self.rows = [self._pure(element) for _, element in sorted(infos)]

    def _pure(self, element):
        info = self.periodic_table_info.get_element_by_symbol(element) or {}
        density = float(info.get("density", 0) or 0)
        return MassFractionRow(element, element, 1.0, float(info.get("mass", 0) or 0), density, density,
                               Compound(formula=element, density=density))

    # ── What the table shows ───────────────────────────────────────────

    def rowCount(self, parent=QModelIndex()):
        """Number of elements."""
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        """Number of columns."""
        return 0 if parent.isValid() else len(MassFractionColumn)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        """The titles, on the side of what is below them."""
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return HEADERS[section]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            side = Qt.AlignmentFlag.AlignRight if section in NUMBERS else Qt.AlignmentFlag.AlignLeft
            return side | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """What a cell shows and how it looks; the compound of the row as ``UserRole``."""
        if not index.isValid():
            return None
        row, column = self.rows[index.row()], MassFractionColumn(index.column())
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return {
                MassFractionColumn.ELEMENT: row.element,
                MassFractionColumn.FORMULA: row.formula,
                MassFractionColumn.MASS_FRACTION: f"{row.mass_fraction:.4f}",
                MassFractionColumn.MOLECULAR_WEIGHT: f"{row.molecular_weight:.3f}",
                MassFractionColumn.COMPOUND_DENSITY: f"{row.compound_density:g}" if row.compound_density else "",
                MassFractionColumn.ELEMENT_DENSITY: f"{row.element_density:g}" if row.element_density else "–",
                MassFractionColumn.STRUCTURE: "Open" if row.compound.mp_url else "",
                MassFractionColumn.REMARK: " · ".join(filter(None, self.remark(row)[:1])),
            }[column]
        if role == Qt.ItemDataRole.UserRole:
            return row.compound
        if role == Qt.ItemDataRole.TextAlignmentRole and column in NUMBERS:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.ForegroundRole:
            p = theme.palette
            if column == MassFractionColumn.REMARK:
                return QColor({"error": p.danger, "missing": p.warning}.get(self.remark(row)[1], p.text_muted))
            if column == MassFractionColumn.ELEMENT_DENSITY:
                return QColor(p.text_muted)
        if role == Qt.ItemDataRole.ToolTipRole:
            return {MassFractionColumn.STRUCTURE: row.compound.mp_url or "Not in the database",
                    MassFractionColumn.REMARK: self.remark(row)[0],
                    MassFractionColumn.FORMULA: "Type a formula such as TiO2, or choose one of the database",
                    }.get(column)
        return None

    def flags(self, index):
        """The compound and its density can be changed."""
        flags = Qt.ItemFlag.ItemIsEnabled
        if index.column() in (MassFractionColumn.FORMULA, MassFractionColumn.COMPOUND_DENSITY):
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def remark(self, row):
        """What the user should know about a compound.

        Args:
            row (MassFractionRow): The compound.

        Returns:
            tuple[str, str]: The text, and ``"error"`` when the compound cannot
            be used, ``"missing"`` when something is not known, else empty.
        """
        if not row.formula and row.kept:
            return "values of the project, its formula is not known", ""
        counts = reduced_counts_from_formula(row.formula)
        unknown = sorted(set(counts) - self._known)
        if unknown:
            return f"{', '.join(unknown)} is no element", "error"
        if row.element not in counts:
            return f"there is no {row.element} in this formula", "error"
        if not row.compound_density:
            return "density not found, type it", "missing"
        return "different in the chosen samples, each keeps its own" if row.differs else "", ""

    def problems(self):
        """list[str]: The elements whose compound cannot be used."""
        return [row.element for row in self.rows if self.remark(row)[1] == "error"]

    # ── What the user changes ──────────────────────────────────────────

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        """Change the density of a compound."""
        if not index.isValid() or role != Qt.ItemDataRole.EditRole \
                or index.column() != MassFractionColumn.COMPOUND_DENSITY:
            return False
        try:
            density = float(str(value).strip() or 0)
        except ValueError:
            return False
        if density < 0:
            return False
        row = self.rows[index.row()]
        row.compound_density, row.differs, row.kept = density, False, False
        self._changed(index.row())
        return True

    def set_compound(self, number, compound):
        """Give an element another compound.

        Args:
            number (int): Row of the element.
            compound (Compound): The compound, with its density when it is in
                the database.
        """
        row = self.rows[number]
        if parse_formula_to_counts(row.formula) != parse_formula_to_counts(compound.formula):
            row.formula = compound.formula
        self._calculate(row, compound)
        counts = reduced_counts_from_formula(row.formula)
        row.compound_density = row.element_density if len(counts) <= 1 else float(compound.density or 0)
        self._changed(number)

    def use(self, values):
        """Show the compounds that a project has.

        Args:
            values (dict[str, tuple]): Formula, mass fraction, molar mass,
                density, and whether other samples differ, by element. The
                formula is None when it is not known.
        """
        for row in self.rows:
            if row.element not in values:
                continue
            formula, fraction, weight, density, differs = values[row.element]
            if formula:
                row.formula = formula
                self._calculate(row, Compound(formula=formula, density=density or 0))
            else:
                row.formula, row.compound = "", Compound()
                row.mass_fraction, row.molecular_weight = fraction, float(weight or 0)
            row.compound_density, row.differs, row.kept = float(density or 0), differs, True
        self._all_changed()

    def reset_to_pure_elements(self):
        """Make every element a pure one."""
        self.rows = [self._pure(row.element) for row in self.rows]
        self._all_changed()

    def export_values(self):
        """What the rest of the app uses.

        An element that the user did not touch is left out when the chosen
        samples have different compounds of it, so that they keep them.

        Returns:
            dict: ``mass_fractions``, ``densities``, ``molecular_weights`` and
            ``formulas``, each by element. A density that is not known is left out.
        """
        rows = [row for row in self.rows if not (row.kept and row.differs)]
        return {
            "mass_fractions": {row.element: row.mass_fraction for row in rows},
            "densities": {row.element: row.compound_density for row in rows if row.compound_density > 0},
            "molecular_weights": {row.element: row.molecular_weight for row in rows},
            "formulas": {row.element: row.formula for row in rows if row.formula},
        }

    # ── What follows from a formula ────────────────────────────────────

    def _calculate(self, row, compound):
        row.compound, row.kept, row.differs = compound, False, False
        row.mass_fraction = self._mass_fraction(row.element, row.formula)
        row.molecular_weight = self._molecular_weight(row.element, row.formula)

    def _mass_fraction(self, target, formula):
        """Part of the mass of a compound that is an element; 1 when that cannot be calculated."""
        masses = {element: (self.periodic_table_info.get_mass_by_element(element) or 0) * count
                  for element, count in reduced_counts_from_formula(formula).items()}
        total = sum(masses.values())
        return masses.get(target, 0) / total if total and masses.get(target) else 1.0

    def _molecular_weight(self, element, formula):
        """Molar mass of a compound, that of the element when the formula has an unknown one."""
        masses = [(self.periodic_table_info.get_mass_by_element(other), count)
                  for other, count in reduced_counts_from_formula(formula).items()]
        if masses and all(mass for mass, _ in masses):
            return float(sum(mass * count for mass, count in masses))
        return float(self.periodic_table_info.get_mass_by_element(element) or 0)

    def _changed(self, number):
        self.dataChanged.emit(self.index(number, 0), self.index(number, self.columnCount() - 1))

    def _all_changed(self):
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, self.columnCount() - 1))
