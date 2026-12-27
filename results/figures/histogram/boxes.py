"""The boxes that only the settings of the Histogram figure have."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from results.figures.base.boxes import ColorButton, note
from results.figures.base.palette import color_at
from results.figures.histogram.limits import (
    detection_limits,
    has_limits,
    highest_limits,
    unit_of,
)
from results.utils_sort import sort_isotopes_by_mass
from utils.notation import kind_of_name
from utils.unit import units


class GroupBox:
    """The groups of isotopes whose values are added up in each particle.

    Args:
        config (dict): The settings of the figure.
        isotopes (list[str]): The isotopes that can be in a group.
    """

    def __init__(self, config, isotopes):
        self._groups = [dict(group) for group in config.get("element_groups") or []]
        self._isotopes = isotopes

    def build(self):
        """Make the box: the groups, and the name, colour and isotopes of the chosen one."""
        box = QGroupBox("Element Groups (Sum per Particle)")
        layout = QVBoxLayout(box)
        layout.addWidget(note(
            "Group elements to add up their values within each particle. With Fe + Si + Ti in a group, the Fe, Si "
            "and Ti mass of a particle are one value. Only for counts, mass and moles, not for the diameter."))
        self._list = QListWidget()
        self._list.setMaximumHeight(120)
        self._list.currentRowChanged.connect(self._show)
        layout.addWidget(self._list)
        row = QHBoxLayout()
        add, self._remove_button = QPushButton("+ Add Group"), QPushButton("− Remove")
        add.clicked.connect(self._add)
        self._remove_button.clicked.connect(self._remove)
        row.addWidget(add)
        row.addWidget(self._remove_button)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self._build_details())
        self._list_groups()
        self._show(-1)
        return box

    def _build_details(self):
        """Make the fields for the chosen group."""
        self._details = QFrame()
        self._details.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self._details)
        row = QHBoxLayout()
        row.addWidget(QLabel("Group Name:"))
        self._name = QLineEdit()
        self._name.setPlaceholderText("e.g. HgSe, Total Metal, ...")
        self._name.textEdited.connect(self._rename)
        row.addWidget(self._name)
        self._color = ColorButton("#FFFFFF", title="Group Color")
        self._color.clicked.connect(self._recolor)
        row.addWidget(self._color)
        layout.addLayout(row)
        layout.addWidget(QLabel("Select elements to include in this group:"))
        self._members = QListWidget()
        self._members.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self._members.setMaximumHeight(150)
        self._members.itemSelectionChanged.connect(self._choose_members)
        layout.addWidget(self._members)
        return self._details

    def _list_groups(self):
        """Write the groups in the list, and keep the chosen one."""
        chosen = self._list.currentRow()
        self._list.blockSignals(True)
        self._list.clear()
        for group in self._groups:
            self._list.addItem(f"{group['name']}  [{', '.join(group.get('elements') or [])}]")
        self._list.setCurrentRow(min(chosen, len(self._groups) - 1))
        self._list.blockSignals(False)

    def _chosen(self):
        """The chosen group, or None."""
        row = self._list.currentRow()
        return self._groups[row] if 0 <= row < len(self._groups) else None

    def _show(self, _row):
        """Show the name, the colour and the isotopes of the chosen group."""
        group = self._chosen()
        self._remove_button.setEnabled(group is not None)
        self._details.setVisible(group is not None)
        if group is None:
            return
        self._name.setText(group["name"])
        self._color.color = group.get("color") or color_at(self._list.currentRow())
        taken = {isotope for other in self._groups if other is not group for isotope in other.get("elements") or []}
        self._members.blockSignals(True)
        self._members.clear()
        for isotope in self._isotopes:
            item = QListWidgetItem(isotope)
            if isotope in taken:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(f"{isotope} is already in another group")
            self._members.addItem(item)
            item.setSelected(isotope in (group.get("elements") or []))
        self._members.blockSignals(False)

    def _add(self):
        """Add an empty group."""
        place = len(self._groups)
        self._groups.append({"name": f"Group {place + 1}", "elements": [], "color": color_at(place)})
        self._list_groups()
        self._list.setCurrentRow(place)
        self._show(place)

    def _remove(self):
        """Remove the chosen group."""
        self._groups.remove(self._chosen())
        self._list_groups()
        self._show(self._list.currentRow())

    def _rename(self, text):
        """Give the chosen group the name that the user types."""
        self._chosen()["name"] = text.strip() or f"Group {self._list.currentRow() + 1}"
        self._list_groups()

    def _recolor(self):
        """Give the chosen group the colour that the user chose."""
        self._chosen()["color"] = self._color.color

    def _choose_members(self):
        """Put the marked isotopes in the chosen group."""
        self._chosen()["elements"] = [item.text() for item in self._members.selectedItems()]
        self._list_groups()

    def collect(self):
        """The groups that have an isotope."""
        return {"element_groups": [group for group in self._groups if group.get("elements")]}


class LimitBox:
    """The detection limit of each isotope, with a column for the user's own value.

    The values from the data are those that the figure shows: the highest of the
    samples in a plot. A value that the user types replaces it, for the kind of
    data that the figure shows; it is kept in the unit in which the data are stored.

    Args:
        config (dict): The settings of the figure.
        input_data (dict | None): The particles that the figure shows.
        isotopes (list[str]): The isotopes.
    """

    def __init__(self, config, input_data, isotopes):
        self._config = config
        self._kind = config.get("data_type_display", "Counts")
        self._found = highest_limits(detection_limits(input_data, self._kind))
        self._typed = (config.get("det_limit_overrides") or {}).get(self._kind) or {}
        self._isotopes = sort_isotopes_by_mass({*isotopes, *self._found, *self._typed})

    def build(self):
        """Make the box with the table."""
        box = QGroupBox("Detection Limits")
        layout = QVBoxLayout(box)
        self._shown = QCheckBox("Show the detection limits")
        self._shown.setChecked(bool(self._config.get("auto_det_limits", True)))
        self._shown.setToolTip(
            "One dashed line per isotope at its detection limit, read from each sample.\n"
            "With several samples in one plot, the highest limit is shown.")
        layout.addWidget(self._shown)
        layout.addWidget(self._build_table())
        layout.addWidget(note("Your value replaces the data value for that isotope; empty uses the data."))
        self._reset = QPushButton("Reset to data values")
        self._reset.clicked.connect(self._forget)
        row = QHBoxLayout()
        row.addWidget(self._reset)
        row.addStretch()
        layout.addLayout(row)
        self._note = note("")
        layout.addWidget(self._note)
        self.show_for(self._kind)
        return box

    def _build_table(self):
        """Make the table with a row for each isotope."""
        unit = unit_of(self._kind)
        table = self._table = QTableWidget(len(self._isotopes), 3)
        table.setHorizontalHeaderLabels(["Isotope", "From the data", "Your value"])
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, isotope in enumerate(self._isotopes):
            limit, mine = self._found.get(isotope), self._typed.get(isotope)
            texts = (isotope, f"{units.text(limit, kind_of_name(self._kind), '.3g')} {unit}".strip() if limit else "—",
                     "" if mine is None else f"{units.setting_for(mine, self._kind):g}")
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                if column < 2:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setToolTip(f"Your detection limit for {isotope}, in {unit or 'the unit of the axis'}")
                table.setItem(row, column, item)
        table.verticalHeader().setDefaultSectionSize(30)
        table.setMinimumHeight(min(34 + 30 * len(self._isotopes), 260))
        return table

    def show_for(self, kind):
        """Let the user type limits while the kind of data is the one of the table.

        Args:
            kind (str): The kind of data that is chosen in the window.
        """
        usable = kind == self._kind and has_limits(kind)
        self._table.setEnabled(usable)
        self._reset.setEnabled(usable)
        if kind != self._kind:
            self._note.setText("Apply the new data type, then open this window again to see and change its "
                               "detection limits.")
        else:
            self._note.setText("" if usable else "Detection limits are not known for this kind of data.")

    def _forget(self):
        """Empty the column with the user's own values."""
        for row in range(self._table.rowCount()):
            self._table.item(row, 2).setText("")

    def collect(self):
        """Whether the limits are shown, and those that the user typed, by kind of data."""
        typed = {}
        for row, isotope in enumerate(self._isotopes):
            try:
                value = float(self._table.item(row, 2).text().strip().replace(",", "."))
            except ValueError:
                continue
            if value > 0:
                typed[isotope] = units.saved_for(value, self._kind)
        others = {kind: dict(mine) for kind, mine in (self._config.get("det_limit_overrides") or {}).items()
                  if kind != self._kind}
        return {"auto_det_limits": self._shown.isChecked(), "show_det_limit": False,
                "det_limit_overrides": {**others, self._kind: typed} if typed else others}
