"""The list of samples in the sidebar."""
from __future__ import annotations

import weakref
from pathlib import Path

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QMenu, QMessageBox, QTableWidget, QTableWidgetItem

from app import sample_info
from loading.sample_reader import source_kind
from tools.info_file import FileInfoMenu
from tools.theme import context_menu_qss, sample_table_qss, theme
from ui import icons


class SampleList(QTableWidget):
    """The samples of the project. The one that is clicked or reached with the keys opens."""

    def __init__(self, window):
        """Build the list, still empty.

        Args:
            window (MainWindow): Window that the list is part of; held weakly.
        """
        super().__init__(0, 2)
        self._window = weakref.ref(window)
        self.setHorizontalHeaderLabels(["Sample Name", "Status"])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)
        self.itemClicked.connect(window.on_sample_selected)

    def apply_theme(self, glass=False):
        """Use the colours of the current theme.

        Args:
            glass (bool): The sidebar is see-through.
        """
        self.setStyleSheet(sample_table_qss(theme.palette, glass))

    def refresh(self):
        """List the samples again, after some were added or removed. The open one stays selected."""
        self.setRowCount(0)
        for row, (name, source) in enumerate(self._window().sample_to_folder_map.items()):
            self.insertRow(row)
            for column, text in enumerate((name, f"Loaded ({_type_of(source)})")):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.setItem(row, column, item)
            if name == self._window().current_sample:
                self.selectRow(row)

    def names(self):
        """The samples in the list.

        Returns:
            list[str]: From top to bottom.
        """
        return [self.item(row, 0).text() for row in range(self.rowCount())]

    def open(self, name=None):
        """Open a sample, and select its row.

        Args:
            name (str | None): Its name. When it is not in the list, the
                sample that was open stays open, or else the first one opens.

        Returns:
            bool: False when there are no samples.
        """
        names = self.names()
        if not names:
            return False
        row = next((names.index(wanted) for wanted in (name, self._window().current_sample)
                    if wanted in names), 0)
        self.selectRow(row)
        self._window().open_sample(names[row])
        return True

    def keyPressEvent(self, event):
        """Open the sample above or below, or go to the settings of the isotopes."""
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
        settings = self._window().parameters_table
        if step is not None:
            row = self.currentRow() + step
            if 0 <= row < self.rowCount():
                self.setCurrentCell(row, 0)
                self._window().open_sample(self.item(row, 0).text())
        elif event.key() == Qt.Key.Key_Tab:
            settings.setFocus()
            if settings.currentRow() < 0 and settings.rowCount() > 0:
                settings.setCurrentCell(0, 0)
                self._window().parameters_table_clicked(0, 0)
        else:
            super().keyPressEvent(event)

    def _show_menu(self, position):
        """Show what can be done with the sample under the mouse."""
        row = self.rowAt(position.y())
        if row < 0:
            return
        name, p = self.item(row, 0).text(), theme.palette
        menu = QMenu(self)
        menu.setStyleSheet(context_menu_qss(p))

        def offer(icon, color, text, action):
            menu.addAction(qta.icon(icon, color=color), text).triggered.connect(lambda *_: action())

        offer("fa6s.barcode", p.accent, "Show Method Information", lambda: self.show_info(name))
        menu.addSeparator()
        offer(icons.REMOVE, p.danger, "Remove Sample", lambda: self.remove(name))
        if self.rowCount() > 1:
            offer("fa6s.file-circle-xmark", p.danger, "Remove All Samples", self.remove_all)
        menu.exec(self.viewport().mapToGlobal(position))
        menu.deleteLater()

    def show_info(self, name):
        """Show the method, the instrument settings and the run of a sample.

        Args:
            name (str): Its name.
        """
        window = self._window()
        sample = window.samples[name]
        sample_info.complete(sample, again=True)
        info = sample.info
        FileInfoMenu.show_file_info(
            name, info.run_info or None, info.method_info or None,
            window.time_array_by_sample.get(name), sample_info.masses(sample) or window.all_masses,
            window, info.tuning or None, sample_info.blanking(sample), info.analysis_date or None)

    def remove(self, name):
        """Remove a sample from the project, after asking.

        Args:
            name (str): Its name.
        """
        window = self._window()
        if not self._confirmed(
                "Remove Sample",
                f'Are you sure you want to remove sample "{name}"?\n\n'
                "This will permanently delete all associated data including:\n"
                "• Raw data\n• Detection results\n• Parameters\n• Calibration data\n\n"
                "This action cannot be undone."):
            return
        window.user_action_logger.log_action(
            "DATA_OP", f"Removed sample: {name}",
            {"sample": name, "was_current": name == window.current_sample,
             "remaining": len(window.sample_to_folder_map) - 1})
        removed = window.samples.remove(name)
        self.refresh()
        if name == window.current_sample:
            window.current_sample = None
            if not self.open():
                window.clear_all_displays()
        count = removed.filled_count() if removed is not None else 0
        window.status_label.setText(f"Removed sample '{name}' and cleaned {count} data structures")
        window.unsaved_changes = True
        window.warnings.look()
        QMessageBox.information(
            window, "Sample Removed",
            f"Sample '{name}' has been successfully removed.\n\n"
            f"Cleaned {count} data structures from memory.")

    def remove_all(self):
        """Remove every sample from the project, after asking."""
        window = self._window()
        if not self._confirmed(
                "Remove All Samples",
                "Are you sure you want to remove ALL samples?\n\n"
                "This will permanently delete all data and reset the application.\n"
                "This action cannot be undone."):
            return
        names = list(window.sample_to_folder_map)
        window.user_action_logger.log_action(
            "DATA_OP", f"Removed all samples ({len(names)})", {"count": len(names), "samples": names})
        window.reset_data_structures()
        window.status_label.setText("All samples removed. Application reset.")
        window.unsaved_changes = True
        QMessageBox.information(window, "All Samples Removed",
                                "All samples have been removed and the application has been reset.")

    def _confirmed(self, title, text):
        """Ask before something is removed.

        Returns:
            bool: True when the user wants it.
        """
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        return QMessageBox.question(self._window(), title, text, yes | no, no) == yes


def _type_of(source):
    """What a sample was read from, such as ``"Folder"`` or ``"CSV"``."""
    if not source or source_kind(source) == "nu":
        return "Folder"
    return Path(source).suffix[1:].upper()
