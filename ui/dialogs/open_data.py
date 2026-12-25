"""Choosing the data to import, and the questions and messages of an import.

:mod:`ui.importing` decides when they are shown.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListView,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTextEdit,
    QTreeView,
    QVBoxLayout,
)

from loading.vitesse_loading import expand_nu_run_folders
from results.shared_plot_utils import release_window
from tools.logging_utils import logging_manager
from tools.theme import dialog_qss, theme

_itk_log = logging.getLogger("IsotopeTrack.ui.dialogs.open_data")

SOURCES = {
    "nu": ("NU Folders (with run.info files)",
           "• Select folders containing NU instrument data with run.info files\n"
           "• Supports multiple folders for batch processing"),
    "data": ("Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb)",
             "• Select Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb) with mass spectrometry data\n"
             "• Configure column mappings and time settings"),
    "tofwerk": ("TOFWERK Files (*.h5)",
                "• Select TOFWERK .h5 files from TofDAQ acquisitions\n"
                "• Supports multiple files for batch processing"),
}
"""What can be imported, with the text and the description of its button."""

FILE_FILTERS = {
    "data": ("Select Data Files",
             "Data Files (*.csv *.txt *.xls *.xlsx *.xlsm *.xlsb);;CSV Files (*.csv);;Text Files (*.txt);;"
             "Excel Files (*.xls *.xlsx *.xlsm *.xlsb);;All Files (*)"),
    "tofwerk": ("Select TOFWERK .h5 Files", "TOFWERK Files (*.h5);;All Files (*)"),
}
"""Title and filter of the file dialog of each kind of file."""

NAMES = {"nu": "NU folders", "tofwerk": "TOFWERK (.h5)", "data": "CSV/Excel"}
"""How each kind of data is called in a question."""

MOST_NAMES = 12
"""Samples that a message names at most."""


def choose_paths(window):
    """Let the user choose what to import, without the panel of macOS.

    Args:
        window (QWidget): The window that asks.

    Returns:
        list[str]: Run folders or files, none when the user changed their mind.
    """
    kind = _choose_source(window)
    if kind is None:
        return []
    log = logging_manager.get_user_action_logger()
    log.log_action("FILE_OP", f"Open {NAMES[kind]} dialog")
    if kind == "nu":
        paths = expand_nu_run_folders(_choose_folders(window))
    else:
        title, filters = FILE_FILTERS[kind]
        paths, _ = QFileDialog.getOpenFileNames(window, title, "", filters)
    if paths:
        log.log_file_operation(
            "OPEN", f"{len(paths)} {NAMES[kind]}", {"files": [str(path) for path in paths[:5]]})
    return paths


def _choose_source(window):
    """Ask what kind of data to import.

    Returns:
        str | None: A key of :data:`SOURCES`, None when the user cancelled.
    """
    p = theme.palette
    dialog = QDialog(window)
    dialog.setWindowTitle("Select Data Source")
    dialog.setMinimumSize(500, 350)
    dialog.setStyleSheet(dialog_qss(p))
    layout = QVBoxLayout(dialog)
    title = QLabel("Choose your data source type:")
    title.setStyleSheet(
        f"font-size: 14px; font-weight: bold; margin: 10px; color: {p.text_primary};")
    layout.addWidget(title)
    buttons = {kind: QRadioButton(text, dialog) for kind, (text, _) in SOURCES.items()}
    buttons["nu"].setChecked(True)
    for button in buttons.values():
        layout.addWidget(button)
    for _, description in SOURCES.values():
        label = QLabel(description)
        label.setStyleSheet(f"color: {p.text_secondary}; margin-left: 20px; font-size: 11px;")
        layout.addWidget(label)
    layout.addStretch()
    layout.addLayout(_answers(dialog, "Continue"))
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    release_window(dialog)
    return next(kind for kind, button in buttons.items() if button.isChecked()) if accepted else None


def _answers(dialog, text):
    """The buttons at the bottom of a dialog: one to go on, and Cancel."""
    p = theme.palette
    button = "border-radius: 4px; padding: 8px 16px; font-weight: bold; min-width: 80px;"
    go_on, cancel = QPushButton(text, dialog), QPushButton("Cancel", dialog)
    go_on.setStyleSheet(
        f"QPushButton {{ background-color: {p.success}; color: {p.text_inverse}; border: none; {button} }}"
        f"QPushButton:hover {{ background-color: {p.accent_hover}; }}")
    cancel.setStyleSheet(
        f"QPushButton {{ background-color: {p.bg_tertiary}; color: {p.text_primary};"
        f" border: 1px solid {p.border}; {button} }}"
        f"QPushButton:hover {{ background-color: {p.bg_hover}; border: 1px solid {p.accent}; }}")
    go_on.clicked.connect(dialog.accept)
    cancel.clicked.connect(dialog.reject)
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(go_on)
    row.addWidget(cancel)
    return row


def _choose_folders(window):
    """Several folders at once, which only the dialog of Qt can do.

    Returns:
        list[str]: The folders, none when the user cancelled.
    """
    dialog = QFileDialog(window)
    dialog.setFileMode(QFileDialog.FileMode.Directory)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    for view in (dialog.findChild(QListView), dialog.findChild(QTreeView)):
        if view:
            view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    chosen = dialog.selectedFiles() if accepted else []
    release_window(dialog)
    return chosen


def ask_for_new_window(window, loaded, new):
    """Ask whether data of another kind may open in a window of its own.

    Args:
        window (MainWindow): The main window.
        loaded (str): Kind of the samples that are open, see :data:`NAMES`.
        new (str): Kind of the new ones.

    Returns:
        bool: True when the user wants that.
    """
    answer = QMessageBox.question(
        window, "Different file type",
        f"The currently loaded data is of type {NAMES[loaded]}, but the files "
        f"you are trying to add are of type {NAMES[new]}.\n\n"
        "Different file types can't be mixed in the same window.\n\n"
        "Open the new files in a separate analysis window?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes)
    return answer == QMessageBox.StandardButton.Yes


def ask_about_masses(window, other, own_window=True):
    """Ask what to do with samples that were measured in another mass range.

    Args:
        window (QWidget): The window that asks.
        other (OtherMasses): The difference, see :func:`app.samples.other_masses`.
        own_window (bool): Whether they can be opened in a window of their own.

    Returns:
        str | None: ``"add"`` to the open ones, ``"window"`` for a new window,
        None when the user cancelled.
    """
    box = QMessageBox(window)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Different mass range")
    ranges = "".join(f"{name:<9}{low:.2f} – {high:.2f} u  ({count} masses)\n" for name, (low, high, count)
                     in (("Loaded:", other.loaded), ("New:", other.new)))
    box.setText(
        "The new data has a different mass range than the currently loaded data.\n\n"
        f"{ranges}Common:  {other.common}/{other.new[2]} masses match within ±0.5 u\n\n"
        "What would you like to do?")
    answers = {box.addButton("Ignore and Add", QMessageBox.ButtonRole.AcceptRole): "add"}
    if own_window:
        answers[box.addButton("Open in New Window", QMessageBox.ButtonRole.ActionRole)] = "window"
    cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    answer = answers.get(box.clickedButton())
    release_window(box)
    return answer


def ask_to_reconnect(window, unreachable):
    """Ask the user to bring back the drive of some samples.

    Args:
        window (MainWindow): The main window.
        unreachable (dict[str, str]): Path of each sample that cannot be read.

    Returns:
        str | None: ``"retry"``, ``"skip"`` to go on without these samples,
        None when the user gave up.
    """
    dialog = QDialog(window)
    dialog.setWindowTitle("Data Sources Not Accessible")
    dialog.setMinimumSize(600, 400)
    layout = QVBoxLayout(dialog)
    paths = QTextEdit()
    paths.setReadOnly(True)
    paths.setMaximumHeight(200)
    paths.setPlainText("".join(f"• {name}\n  Path: {path}\n\n" for name, path in unreachable.items()))
    for part in (
            "<b>Some data sources are no longer accessible.</b><br><br>"
            "This usually happens when an external drive is disconnected. "
            "Adding new elements requires access to the original data files.<br><br>"
            "<b>Inaccessible data sources:</b>",
            paths,
            "<b>To add new elements:</b><br>"
            "1. Reconnect the external drive or make the data accessible<br>"
            "2. Click 'Retry' to check accessibility again<br>"
            "3. Or click 'Continue Without Them' to add the elements to the other samples only<br>"
            "4. Or click 'Cancel' to abort adding new elements"):
        if isinstance(part, str):
            part = QLabel(part)
            part.setWordWrap(True)
        layout.addWidget(part)
    row = QHBoxLayout()
    row.addStretch()
    answers = {1: "retry", 2: "skip"}
    for text, answer in (("Retry", 1), ("Continue Without Them", 2), ("Cancel", 0)):
        button = QPushButton(text)
        button.clicked.connect(lambda _=False, answer=answer: dialog.done(answer))
        row.addWidget(button)
    layout.addLayout(row)
    answer = answers.get(dialog.exec())
    release_window(dialog)
    return answer


def show_not_read(window, problems, title="Some samples were not read",
                  text="These samples could not be read:"):
    """Tell which samples could not be read, in one message.

    Args:
        window (QWidget): The window that read them.
        problems (list[tuple]): Name or path, and error of each sample.
        title (str): Title of the message.
        text (str): What it says above the list.
    """
    shown = "\n".join(f"• {Path(name).name}: {error}" for name, error in problems[:MOST_NAMES])
    if len(problems) > MOST_NAMES:
        shown += f"\n… and {len(problems) - MOST_NAMES} more"
    _itk_log.error("%s\n%s", text, shown)
    QMessageBox.warning(window, title, f"{text}\n\n{shown}")
