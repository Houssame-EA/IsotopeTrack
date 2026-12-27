"""The window that shows which measured mass each isotope takes, and lets the user choose another one."""
from __future__ import annotations

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPointF,
    QRectF,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QStyle,
    QStyledItemDelegate,
    QTableView,
)

from app import isotope_masses
from core.model import SAME_MASS, Isotope, MassRules, is_natural
from tools.theme import theme
from widget.page_window import PageWindow, button, label, set_up_table
from widget.windows import release_window

COLUMNS = ("Isotope", "Periodic table (u)", "Suggested (u)", "Difference (mu)", "Used (u)", "")
NAME, TABLE, SUGGESTED, DIFFERENCE, USED, ABOUT = range(6)

SORTED_BY = Qt.ItemDataRole.UserRole
CHOSEN, TO_CHECK, CHANGED, EVERY = "Chosen isotopes", "To check", "Changed by you", "All measured"
"""What the list can show."""


def signed(difference):
    """A difference of two masses in thousandths of u, with a real minus sign."""
    return f"{difference * 1e3:+.1f}".replace("-", "−")


def open_isotope_masses(window, parent=None):
    """Open the window for the isotopes of a project.

    Args:
        window (MainWindow): Window holding the project.
        parent (QWidget | None): The window that it is shown over, the main
            window when None.
    """
    from ui import importing
    window.user_action_logger.log_dialog_open("Isotope Masses", "Masses of the isotopes")
    if not window.all_masses:
        QMessageBox.information(parent or window, "Isotope Masses", "Load data first. The measured masses are shown here.")
        return
    dialog = IsotopeMassesDialog(window, parent)
    rules = dialog.rules if dialog.exec() == QDialog.DialogCode.Accepted else window.mass_rules
    release_window(dialog)
    if rules != window.mass_rules:
        importing.change_masses(window, rules)


class _Masses(QAbstractTableModel):
    """The isotopes with their masses, for some rules."""

    def __init__(self, rows, rules, chosen, parent=None):
        super().__init__(parent)
        self.rows, self.chosen = rows, chosen
        self.use(rules)

    def use(self, rules):
        """Show other rules."""
        self.beginResetModel()
        self.rules = rules
        self.used = [row.used(rules) for row in self.rows]
        sharing = {}
        for row, mass in zip(self.rows, self.used):
            if mass is not None and row.isotope.name in self.chosen:
                sharing.setdefault(mass, []).append(row.isotope)
        self.about = [isotope_masses.about(row, rules, [
            other.superscript for other in sharing.get(mass, ()) if other != row.isotope])
            for row, mass in zip(self.rows, self.used)]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        """Number of isotopes."""
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        """Number of columns."""
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        """The titles, above the numbers on their side."""
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            side = Qt.AlignmentFlag.AlignRight if TABLE <= section <= DIFFERENCE else Qt.AlignmentFlag.AlignLeft
            return side | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """What a cell shows, how it looks, and by what it is sorted."""
        row, column = self.rows[index.row()], index.column()
        difference = row.suggested - row.isotope.mass
        if role == Qt.ItemDataRole.DisplayRole:
            return (row.isotope.superscript, f"{row.isotope.mass:.4f}", f"{row.suggested:.4f}", signed(difference),
                    self._used(index.row()), self.about[index.row()][0])[column]
        if role == SORTED_BY:
            return (row.isotope.mass, row.isotope.mass, row.suggested, abs(difference),
                    self.used[index.row()] or 0.0, self.about[index.row()][0])[column]
        kind = self.about[index.row()][1]
        if role == Qt.ItemDataRole.ForegroundRole and column in (DIFFERENCE, ABOUT):
            p = theme.palette
            color = {"check": p.warning, "changed": p.accent if column == ABOUT else None}.get(
                kind, p.text_muted if column == ABOUT else None)
            return QColor(color) if color else None
        if role == Qt.ItemDataRole.TextAlignmentRole and TABLE <= column <= DIFFERENCE:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None

    def _used(self, place):
        """The mass that an isotope takes, as a text."""
        mass, row = self.used[place], self.rows[place]
        if mass is None:
            return "No signal"
        return f"{mass:.4f}" + ("" if mass == row.suggested else f"   {signed(mass - row.isotope.mass)} mu")

    def is_shown(self, place, which, text):
        """Whether an isotope belongs to what the user wants to see.

        Args:
            place (int): Its row.
            which (str): :data:`CHOSEN`, :data:`TO_CHECK`, :data:`CHANGED` or
                :data:`EVERY`.
            text (str): What was typed in the search, in small letters.
        """
        row, kind = self.rows[place], self.about[place][1]
        return text in row.isotope.name.lower() and {
            CHOSEN: row.isotope.name in self.chosen, TO_CHECK: kind == "check",
            CHANGED: kind == "changed", EVERY: True}[which]


class _Shown(QSortFilterProxyModel):
    """The isotopes that the user wants to see."""

    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.which, self.text = CHOSEN, ""
        self.setSortRole(SORTED_BY)
        self.setSourceModel(model)

    def look_for(self, which, text):
        """Show other isotopes."""
        self.beginFilterChange()
        self.which, self.text = which, text.strip().lower()
        self.endFilterChange()

    def filterAcceptsRow(self, row, parent):
        """Whether an isotope is shown."""
        return self.sourceModel().is_shown(row, self.which, self.text)


class _UsedMass(QStyledItemDelegate):
    """Draws the used mass like a box that can be opened."""

    def paint(self, painter, option, index):
        """Draw the box, brighter under the mouse."""
        p = theme.palette
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(option.rect).adjusted(8.5, 4.5, -8.5, -4.5)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.setPen(QPen(QColor(p.accent if hovered else p.border), 1))
        painter.setBrush(QColor(p.bg_primary))
        painter.drawRoundedRect(box, 5, 5)
        painter.setPen(QColor(p.text_primary))
        painter.setFont(option.font)
        painter.drawText(box.adjusted(9, 0, -22, 0), Qt.AlignmentFlag.AlignVCenter, index.data())
        painter.setPen(QPen(QColor(p.text_secondary), 1.5, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
        middle = QPointF(box.right() - 12, box.center().y())
        painter.drawPolyline([middle + QPointF(-3.5, -1.8), middle + QPointF(0, 1.8), middle + QPointF(3.5, -1.8)])
        painter.restore()


class IsotopeMassesDialog(PageWindow):
    """Which measured mass each isotope takes.

    Attributes:
        rules (MassRules): What the user has chosen.
    """

    def __init__(self, window, parent=None):
        """Build the window.

        Args:
            window (MainWindow): Window holding the project.
            parent (QWidget | None): The window that it is shown over.
        """
        super().__init__(
            "Isotope Masses", "Each isotope takes the measured mass that is closest to its mass in the periodic "
            "table. Click a mass under Used to choose another one.", parent or window)
        self.resize(880, 680)
        self.setMinimumSize(700, 420)
        self._window, self.rules = window, window.mass_rules
        chosen = {isotope.name for isotope in window.isotopes} | _marked(window)
        rows = [row for row in isotope_masses.rows(window.all_masses)
                if is_natural(row.isotope.element) or row.isotope.name in chosen]
        self._model = _Masses(rows, self.rules, chosen, self)
        self._shown = _Shown(self._model, self)

        self.note = label("", "pageNote", wrap=True)
        self.page.addLayout(self._build_choices(bool(chosen)))
        self._build_table(self.add_card(stretch=1))
        self.page.addWidget(self.note)
        self._build_buttons()
        self._refresh()

    def _build_choices(self, some_chosen):
        """The largest difference, what the list shows, and the search."""
        self.largest = QDoubleSpinBox()
        self.largest.setDecimals(3)
        self.largest.setRange(0.001, SAME_MASS)
        self.largest.setSingleStep(0.01)
        self.largest.setSuffix(" u")
        self.largest.setValue(self.rules.largest)
        self.largest.setToolTip(f"An isotope has no signal when the closest measured mass is farther away.\n"
                                f"{SAME_MASS} u, the default, takes the closest one in nearly every case.")
        self.largest.valueChanged.connect(self._largest_changed)
        self.which = QComboBox()
        self.which.addItems([CHOSEN, TO_CHECK, CHANGED, EVERY])
        self.which.setCurrentText(CHOSEN if some_chosen else EVERY)
        self.which.setMinimumWidth(170)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search isotopes…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(180)
        self.which.currentIndexChanged.connect(self._show)
        self.search.textChanged.connect(self._show)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Largest difference"))
        row.addWidget(self.largest)
        row.addStretch(1)
        row.addWidget(QLabel("Show"))
        row.addWidget(self.which)
        row.addWidget(self.search)
        return row

    def _build_table(self, card):
        """The list of the isotopes."""
        self.table = QTableView()
        self.table.setModel(self._shown)
        set_up_table(self.table, (84, 128, 112, 120, 184), stretched=ABOUT, row_height=33)
        self.table.setItemDelegateForColumn(USED, _UsedMass(self.table))
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(TABLE, Qt.SortOrder.AscendingOrder)
        self.table.horizontalHeader().setSortIndicatorShown(False)
        self.table.clicked.connect(self._ask_mass)
        self._empty = label("", "pageAbout")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.setContentsMargins(6, 4, 6, 6)
        card.addWidget(self.table)
        card.addWidget(self._empty)

    def _build_buttons(self):
        """Back to what is suggested, Cancel and Apply."""
        self.reset_button = button("Back to suggested", lambda: self._use(MassRules()),
                                   tip="Take back every mass that you chose, and the largest difference")
        self.apply_button = button("Apply", self.accept, "primaryBtn")
        self.add_buttons([self.reset_button], [button("Cancel", self.reject), self.apply_button])

    def _largest_changed(self, value):
        self._use(MassRules(round(value, 3), self.rules.chosen))

    def _ask_mass(self, index):
        """Offer the measured masses near an isotope, after a click on the one that it takes."""
        if index.column() != USED:
            return
        place = self._shown.mapToSource(index).row()
        row, used = self._model.rows[place], self._model.used[place]
        menu = QMenu(self)
        for mass in row.near:
            ion = isotope_masses.ion_at(mass) if mass != row.suggested else None
            text = f"{mass:.4f}    {signed(mass - row.isotope.mass)} mu" + (
                "    suggested" if mass == row.suggested else f"    can be {ion}" if ion else "")
            action = menu.addAction(text, lambda mass=mass: self._choose(row, mass))
            action.setCheckable(True)
            action.setChecked(mass == used)
        menu.addSeparator()
        action = menu.addAction("No signal", lambda: self._choose(row, None))
        action.setCheckable(True)
        action.setChecked(used is None)
        menu.exec(self.table.viewport().mapToGlobal(self.table.visualRect(index).bottomLeft()))
        menu.deleteLater()

    def _choose(self, row, mass):
        """Let an isotope take a mass, None for no signal."""
        self._use(isotope_masses.with_choice(self.rules, row, mass))

    def _use(self, rules):
        """Show other rules, which are not applied yet."""
        self.rules = rules
        self.largest.blockSignals(True)
        self.largest.setValue(rules.largest)
        self.largest.blockSignals(False)
        place = self.table.verticalScrollBar().value()
        self._model.use(rules)
        self.table.verticalScrollBar().setValue(place)
        self._refresh()

    def _show(self, *_):
        """Show the isotopes that the user wants to see."""
        self._shown.look_for((CHOSEN, TO_CHECK, CHANGED, EVERY)[self.which.currentIndex()], self.search.text())
        nothing = not self._shown.rowCount()
        self.table.setVisible(not nothing)
        self._empty.setVisible(nothing)
        self._empty.setText("No isotope is far from its mass." if self.which.currentIndex() == 1 and not
                            self.search.text() else "No isotope to show.")

    def _refresh(self):
        """Count what the list can show, and say what Apply will do."""
        for number, which in enumerate((CHOSEN, TO_CHECK, CHANGED, EVERY)):
            count = sum(self._model.is_shown(place, which, "") for place in range(len(self._model.rows)))
            self.which.setItemText(number, f"{which} ({count})")
        self._show()
        different = self.rules != self._window.mass_rules
        self.apply_button.setEnabled(different)
        self.reset_button.setEnabled(self.rules != MassRules())
        self.note.setVisible(different)
        if different:
            self.note.setText(self._what_happens())

    def _what_happens(self):
        """What Apply changes in the project."""
        window, moved = self._window, isotope_masses.changed(self._window, self.rules)
        if not moved:
            return "No chosen isotope takes another signal. The masses are kept in the project."
        names = ", ".join(isotope.superscript for isotope in moved)
        text = (f"<b>{names}</b> {'takes' if len(moved) == 1 else 'take'} another signal. Apply reads "
                f"{'it' if len(moved) == 1 else 'them'} again")
        text += (" and removes all detected particles in all samples, as after a new import."
                 if any(window.sample_detected_peaks.values()) else ".")
        if window.isobaric_applied:
            text += " Isobaric corrections are taken back."
        again = [isotope.superscript for isotope in moved if window.calibration.sensitivity.get(isotope.name)]
        return text + " Your parameters and calibrations stay." + (
            f" Calculate the sensitivity of {', '.join(again)} again." if again else "")


def _marked(window):
    """Names of the isotopes that are marked in the periodic table, but not confirmed yet."""
    table = window.isotope_chooser.table
    if table is None:
        return set()
    return {Isotope(mass, symbol).name for button in table.buttons.values() if button.isotope_display
            for symbol, mass in button.isotope_display.selected_isotopes}
