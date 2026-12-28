"""Looks, small widgets and formulas that the calibration windows share."""
import csv
import logging

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from widget.windows import release_window
from tools.logging_utils import logging_manager
from tools.theme import app_qss, theme
from ui import icons

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.te_common")


# ──────────────────────────────────────────────────────────────────────────────
# Shared stylesheet, palette-aware
# ──────────────────────────────────────────────────────────────────────────────

def base_stylesheet(p) -> str:
    """Stylesheet for the calibration and transport-rate windows.

    It is the shared application sheet (:func:`tools.theme.app_qss`, the
    Figure Builder look) plus the text and banner roles these windows use
    through object names. Call it from a window's ``apply_theme`` so the
    window restyles on the light/dark switch::

        self.setStyleSheet(base_stylesheet(theme.palette))
    """
    return app_qss(p) + f"""
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget#qt_scrollarea_viewport,
    QScrollArea > QWidget#qt_scrollarea_viewport > QWidget {{ background: transparent; }}
    QLabel#hintLabel {{ color: {p.text_muted}; font-size: 11px; }}
    QLabel#statusMuted {{ color: {p.text_muted}; font-weight: 600; }}
    QLabel#statusOk {{ color: {p.success}; font-weight: 600; }}
    QLabel#titleLabel {{ color: {p.text_primary}; font-size: 15px; font-weight: 700; }}
    QLabel#dialogTitle {{
        color: {p.text_primary};
        font-size: 18px;
        font-weight: 700;
        margin-bottom: 6px;
    }}
    QLabel#dialogInstruction {{
        color: {p.text_primary};
        font-size: 13px;
        font-weight: 600;
        margin: 6px 0;
    }}
    QLabel#helpMuted {{ color: {p.text_muted}; margin-left: 22px; font-size: 11px; }}
    QLabel#helpInfo, QLabel#helpWarning {{
        background: {p.bg_secondary};
        color: {p.text_secondary};
        border: 1px solid {p.border_subtle};
        border-left: 3px solid {p.accent};
        border-radius: 6px;
        padding: 8px 10px;
    }}
    QLabel#helpWarning {{ border-left-color: {p.warning}; }}
    QFrame#instructionBox {{
        background: {p.bg_secondary};
        border: 1px solid {p.border_subtle};
        border-radius: 8px;
        padding: 8px;
    }}
    QLabel#summaryPanel {{
        background: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border_subtle};
        border-left: 3px solid {p.accent};
        border-radius: 6px;
        padding: 10px;
    }}
    QFrame#resultMain, QFrame#resultCard {{
        background: {p.bg_secondary};
        border: 1px solid {p.border_subtle};
        border-radius: 8px;
    }}
    QFrame#resultMain {{ border-left: 3px solid {p.accent}; }}
    QLabel#resultTitle {{ color: {p.text_muted}; font-size: 11px; font-weight: 600; }}
    QLabel#resultValue {{ color: {p.text_primary}; font-size: 17px; font-weight: 700; }}
    QFrame#resultMain QLabel#resultValue {{ color: {p.accent}; font-size: 24px; }}
    QLabel#resultUnit {{ color: {p.text_secondary}; font-size: 12px; padding-top: 4px; }}
    QPushButton#secondaryBtn {{ min-width: 80px; }}
    QPushButton#warningBtn {{
        background: {p.warning_bg};
        color: {p.text_primary};
        border: 1px solid {p.warning};
    }}
    QPushButton#warningBtn:hover {{ border-color: {p.accent}; }}
    QFrame#tableFrame {{ background: transparent; border: none; }}
    """


def section_stylesheet(p) -> str:
    """Rules for the collapsible sections and panel headers of the TE windows.

    Each section header is a white card with an accent arrow, matching the
    toolbar cards of the Figure Builder.
    """
    return f"""
    QWidget#collapsibleHeader {{
        background: {p.bg_secondary};
        border: 1px solid {p.border_subtle};
        border-radius: 8px;
    }}
    QWidget#collapsibleHeader:hover {{ border-color: {p.accent}; }}
    QLabel#collapsibleArrow {{ color: {p.accent}; font-size: 10px; font-weight: 700; }}
    QLabel#collapsibleTitle {{ color: {p.text_primary}; font-weight: 700; font-size: 13px; }}
    QLabel#collapsibleStatus {{ color: {p.text_muted}; font-size: 11px; }}
    QLabel#panelHeader {{
        color: {p.text_secondary};
        font-weight: 700;
        font-size: 12px;
        padding-bottom: 4px;
        border-bottom: 1px solid {p.border_subtle};
    }}
    """


# ──────────────────────────────────────────────────────────────────────────────
# Preview Label Styles  (used in TE_input live preview) — palette-aware
# ──────────────────────────────────────────────────────────────────────────────

def preview_styles(p) -> dict:
    """Stylesheets for the result-preview label, keyed 'default', 'error',
    'warning' and 'success'.

    Each is a white card like the Figure Builder's; the state is carried by
    a coloured left edge and the text colour, which read well in both themes.
    """
    card = (f"background-color: {p.bg_secondary}; border: 1px solid {p.border_subtle}; "
            "border-radius: 8px; padding: 12px; font-size: 14px;")
    return {
        "default": f"{card} color: {p.text_muted};",
        "error":   f"{card} color: {p.danger}; border-left: 3px solid {p.danger};",
        "warning": f"{card} color: {p.text_primary}; border-left: 3px solid {p.warning};",
        "success": f"{card} color: {p.success}; font-weight: 600; border-left: 3px solid {p.success};",
    }


# ──────────────────────────────────────────────────────────────────────────────
# "Back to Main" button style  (used in TE.py and ionic_CAL.py) — palette-aware
# ──────────────────────────────────────────────────────────────────────────────

def return_button_style(p) -> str:
    """Stylesheet for the 'Back to Main' button of the calibration windows.

    A quiet tool-style button in the Figure Builder look: no frame until
    hovered, so the window's single accent button stays the call to action.
    """
    return f"""
        QPushButton {{
            background: transparent;
            color: {p.text_secondary};
            border: 1px solid transparent;
            border-radius: 6px;
            padding: 4px 10px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background: {p.accent_soft};
            color: {p.text_primary};
            border-color: {p.border};
        }}
        QPushButton:pressed {{ background: {p.bg_selected}; border-color: {p.accent}; }}
    """


def return_button_icon_color(p) -> str:
    """Colour of the house icon on the 'Back to Main' button."""
    return p.text_secondary


# ──────────────────────────────────────────────────────────────────────────────
# Tables
# ──────────────────────────────────────────────────────────────────────────────

def hint_label(text):
    """A small grey text that explains a part of a window.

    Args:
        text (str): The text.

    Returns:
        QLabel: The label, which wraps long lines.
    """
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("hintLabel")
    return label


def panel_header(text):
    """The title of a part of a section.

    Args:
        text (str): The title.

    Returns:
        QLabel: The label.
    """
    label = QLabel(text)
    label.setObjectName("panelHeader")
    return label


def show_status(label, text, done=True):
    """Show how far a step is: in green when it is done, or else in grey.

    Args:
        label (QLabel): The label of the step.
        text (str): What it says.
        done (bool): The step is done.
    """
    label.setText(text)
    label.setObjectName("statusOk" if done else "statusMuted")
    label.style().unpolish(label)
    label.style().polish(label)


def row_of(*parts):
    """A row of widgets at the left, as wide as they need.

    Args:
        *parts (QWidget | None): The widgets; what comes after None is at the
            right.

    Returns:
        QHBoxLayout: The row.
    """
    row = QHBoxLayout()
    row.setSpacing(8)
    for part in parts:
        if part is None:
            row.addStretch()
        else:
            row.addWidget(part)
    if None not in parts:
        row.addStretch()
    return row


ICON = "icon_name"
"""Property of a button with the name of its icon."""


def action_button(text, slot, main=False, height=0, width=0, tip="", icon=""):
    """A button of a calibration window.

    Args:
        text (str): Text on the button.
        slot (callable): Called when it is clicked.
        main (bool): It is what the user does next, in the accent colour.
        height (int): Lowest height in pixels, 0 for that of the style.
        width (int): Largest width in pixels, 0 for no limit.
        tip (str): Its tooltip.
        icon (str): Name of its icon, the same as in the main window for the
            same thing; :func:`color_icons` draws it.

    Returns:
        QPushButton: The button.
    """
    button = QPushButton(f" {text}" if icon else text)
    button.setProperty(ICON, icon)
    button.clicked.connect(slot)
    button.setToolTip(tip)
    if main:
        button.setObjectName("fbPrimary")
    if height:
        button.setMinimumHeight(height)
    if width:
        button.setMaximumWidth(width)
    return button


def color_icons(window):
    """Draw the icons of the buttons of a window in the colours of the theme.

    Args:
        window (QWidget): The window with buttons from :func:`action_button`.
    """
    import qtawesome as qta

    p = theme.palette
    for button in window.findChildren(QPushButton):
        if icon := button.property(ICON):
            button.setIcon(qta.icon(icon, color=p.text_inverse if button.objectName() == "fbPrimary" else
                                    p.text_secondary, color_disabled=p.text_muted))


def fixed_item(text, data=None):
    """A cell of a table that the user cannot edit.

    Args:
        text (str): Its text.
        data: What the cell stands for, kept as ``UserRole``.

    Returns:
        QTableWidgetItem: The cell.
    """
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if data is not None:
        item.setData(Qt.ItemDataRole.UserRole, data)
    return item


def add_row(table, texts):
    """Add a row to a table.

    Args:
        table (QTableWidget): The table.
        texts (Iterable[str]): The texts of the row.
    """
    row = table.rowCount()
    table.insertRow(row)
    for column, text in enumerate(texts):
        table.setItem(row, column, QTableWidgetItem(text))


def texts_of(table):
    """The texts in a table.

    Args:
        table (QTableWidget): The table.

    Returns:
        list[list[str]]: The texts of each row, empty where a cell has none.
    """
    return [[item.text() if (item := table.item(row, column)) else "" for column in range(table.columnCount())]
            for row in range(table.rowCount())]


class NumericDelegate(QStyledItemDelegate):
    """Custom delegate that restricts table-cell editing to numeric values."""

    def createEditor(self, parent, option, index):
        """
        Create a QLineEdit with a QDoubleValidator for the given cell.

        Args:
            parent (QWidget): Parent widget for the editor.
            option (QStyleOptionViewItem): Style option for the item.
            index (QModelIndex): Model index of the item being edited.

        Returns:
            QLineEdit: Editor widget with numeric-only input.
        """
        editor = QLineEdit(parent)
        editor.setValidator(QDoubleValidator())
        return editor


# ──────────────────────────────────────────────────────────────────────────────
# Scrollable Section helper
# ──────────────────────────────────────────────────────────────────────────────

def create_scrollable_container(parent_layout=None, spacing=15):
    """
    Build a QScrollArea wrapping a container QWidget with a QVBoxLayout.

    This pattern is repeated in virtually every tab across all TE modules.

    Args:
        parent_layout (QLayout | None): If provided, the scroll area is added
            to this layout automatically.
        spacing (int): Spacing between items inside the container layout.

    Returns:
        tuple[QScrollArea, QVBoxLayout]: The scroll area and the inner layout
        to which child widgets should be added.
    """
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)

    container = QWidget()
    inner_layout = QVBoxLayout(container)
    inner_layout.setSpacing(spacing)
    scroll.setWidget(container)

    if parent_layout is not None:
        parent_layout.addWidget(scroll)

    return scroll, inner_layout


# ──────────────────────────────────────────────────────────────────────────────
# CSV export
# ──────────────────────────────────────────────────────────────────────────────

def save_csv(parent, title, rows):
    """Let the user choose a CSV file, write rows to it, and tell how it went.

    Args:
        parent (QWidget): The window that asks.
        title (str): Title of the file dialog.
        rows (Iterable[list[str]]): The rows, with the titles of the columns
            first.

    Returns:
        str | None: Path of the file, None when nothing was written.
    """
    path, _ = QFileDialog.getSaveFileName(parent, title, "", "CSV Files (*.csv)")
    if not path:
        return None
    if not path.endswith(".csv"):
        path += ".csv"
    try:
        with open(path, mode="w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerows(rows)
    except (OSError, UnicodeError) as error:
        _itk_log.exception("Could not write %s", path)
        QMessageBox.critical(parent, "Export Error", f"Failed to export results: {error}")
        return None
    logging_manager.get_user_action_logger().log_file_operation("EXPORT", path)
    QMessageBox.information(parent, "Export Successful", f"Results exported to {path}")
    return path


def export_table_to_csv(table, parent_widget, dialog_title="Export Detection Results"):
    """
    Export the contents of a QTableWidget or ResultsTableView to a CSV file.

    Args:
        table (QTableWidget | ResultsTableView): The table whose data should be exported.
        parent_widget (QWidget): Parent widget for the file dialog and messages.
        dialog_title (str): Title shown in the save-file dialog.

    Returns:
        str | None: The path to the saved file, or None if the user cancelled
        or an error occurred.
    """
    if table.rowCount() == 0:
        QMessageBox.warning(parent_widget, "Export Error", "No results to export.")
        return None
    columns = range(table.columnCount())
    if hasattr(table, "cell_text"):
        titles = [table.header_text(column) for column in columns]
        rows = [[table.cell_text(row, column) for column in columns] for row in range(table.rowCount())]
    else:
        titles, rows = [table.horizontalHeaderItem(column).text() for column in columns], texts_of(table)
    return save_csv(parent_widget, dialog_title, [titles, *rows])


# ──────────────────────────────────────────────────────────────────────────────
# Removing samples
# ──────────────────────────────────────────────────────────────────────────────


REMOVE_SAMPLES_TEXT = " Remove Selected Samples"

REMOVE_ICON = icons.REMOVE
"""The icon of "Remove Sample" in the main window."""


def style_remove_button(button, p=None):
    """Give a Remove button the theme's danger colours and the icon of the main window.

    Args:
        button (QPushButton): Button to style.
        p: Theme palette; the current one when None.
    """
    import qtawesome as qta

    p = p or theme.palette
    button.setStyleSheet(
        f"QPushButton {{ color: {p.danger}; background: {p.danger_bg}; "
        f"border: 1px solid {p.danger_border}; border-radius: 6px; "
        f"padding: 4px 10px; font-weight: 600; }}"
    )
    button.setIcon(qta.icon(REMOVE_ICON, color=p.danger))


def make_remove_button(slot, tooltip):
    """Create a themed "Remove Selected Samples" button.

    Args:
        slot (callable): Called when the button is clicked.
        tooltip (str): Tooltip text.

    Returns:
        QPushButton: The button.
    """
    button = action_button(REMOVE_SAMPLES_TEXT, slot, tip=tooltip)
    style_remove_button(button)
    return button


def remove_menu_label(count):
    """Return the context-menu label for removing selected samples.

    Args:
        count (int): Number of selected samples.

    Returns:
        str: Menu label.
    """
    return "Remove Selected Sample…" if count == 1 else f"Remove {count} Selected Samples…"


def remove_menu_icon():
    """Return the danger-coloured icon used in context menus, as in the main window."""
    import qtawesome as qta

    return qta.icon(REMOVE_ICON, color=theme.palette.danger)


def confirm_remove_samples(parent, names, consequence):
    """Ask before removing samples; Cancel is the default.

    Args:
        parent (QWidget): Dialog parent.
        names (list[str]): Names of the samples to remove.
        consequence (str): Sentence explaining what has to be redone.

    Returns:
        bool: True when the user confirmed.
    """
    if len(names) == 1:
        title = "Remove 1 sample?"
        listed = f"“{names[0]}”"
    else:
        title = f"Remove {len(names)} samples?"
        listed = "\n".join(f"• {n}" for n in names)
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Remove Samples")
    box.setText(title)
    box.setInformativeText(f"{listed}\n\nwill be removed. {consequence}")
    remove_btn = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    release_window(box)
    return box.clickedButton() is remove_btn


def mark_project_unsaved(widget):
    """Flag the main window's project as having unsaved changes.

    Args:
        widget (QWidget): Any widget inside the TE window.
    """
    main = widget.window().parent() if widget.window() is not None else None
    if main is not None and hasattr(main, 'unsaved_changes'):
        main.unsaved_changes = True


def scroll_to(widget):
    """Scroll every scroll area around a widget to it, once the page has its new layout.

    Args:
        widget (QWidget): The widget.
    """
    def scroll():
        part = widget.parentWidget()
        while part is not None:
            if isinstance(part, QScrollArea) and part.widget() is not None and part.widget().isAncestorOf(widget):
                part.ensureWidgetVisible(widget, 0, 40)
            part = part.parentWidget()

    QTimer.singleShot(0, widget, scroll)


# ──────────────────────────────────────────────────────────────────────────────
# Transport-rate physics helpers
# ──────────────────────────────────────────────────────────────────────────────

def particle_mass_from_diameter(diameter_nm, density_g_cm3):
    """
    Compute the mass of a spherical particle.

    Args:
        diameter_nm (float): Particle diameter in nanometres.
        density_g_cm3 (float): Bulk density in g/cm³.

    Returns:
        dict: Keys 'volume_m3', 'volume_nm3', 'mass_kg', 'mass_fg'.
    """
    diameter_m = diameter_nm * 1e-9
    density_kg_m3 = density_g_cm3 * 1000.0
    volume_m3 = (4.0 / 3.0) * np.pi * (diameter_m / 2.0) ** 3
    mass_kg = volume_m3 * density_kg_m3
    return {
        "volume_m3": volume_m3,
        "volume_nm3": volume_m3 * 1e27,
        "mass_kg": mass_kg,
        "mass_fg": mass_kg * 1e18,
    }


def number_method_transport_rate(particles_detected, diameter_nm,
                                 concentration_ng_l, acquisition_time_s,
                                 density_g_cm3):
    """
    Calculate transport rate using the particle-number method.

    η = N_detected / (C_number × t)   →   expressed in µL/s.

    Args:
        particles_detected (int): Number of detected particle events.
        diameter_nm (float): Certified particle diameter (nm).
        concentration_ng_l (float): Particle mass concentration (ng/L).
        acquisition_time_s (float): Total acquisition time (s).
        density_g_cm3 (float): Element density (g/cm³).

    Returns:
        dict: 'transport_rate_ul_s', 'particles_per_ml', 'particle_mass_fg',
              'particle_volume_nm3', 'status'.
    """
    pm = particle_mass_from_diameter(diameter_nm, density_g_cm3)

    particles_per_l = concentration_ng_l / (pm["mass_kg"] * 1e12)
    particles_per_ml = particles_per_l / 1000.0

    if particles_per_ml > 0 and acquisition_time_s > 0:
        rate_ml_s = particles_detected / (particles_per_ml * acquisition_time_s)
        return {
            "transport_rate_ul_s": rate_ml_s * 1000.0,
            "particles_per_ml": particles_per_ml,
            "particle_mass_fg": pm["mass_fg"],
            "particle_volume_nm3": pm["volume_nm3"],
            "status": "Success",
        }
    return {
        "transport_rate_ul_s": 0.0,
        "particles_per_ml": 0.0,
        "particle_mass_fg": pm["mass_fg"],
        "particle_volume_nm3": pm["volume_nm3"],
        "status": "Error: Invalid parameters",
    }


def weight_method_transport_rate(w_initial_g, w_final_g, w_waste_g, time_s):
    """
    Calculate transport rate using the liquid-weight method.

    Args:
        w_initial_g (float): Initial sample mass (g).
        w_final_g (float): Final sample mass (g).
        w_waste_g (float): Waste container mass increase (g).
        time_s (float): Analysis time (seconds).

    Returns:
        dict: 'transport_rate_ul_s', 'sample_consumed_g',
              'volume_to_plasma_g', 'status'.

    Raises:
        ValueError: If any physical constraint is violated.
    """
    if time_s <= 0:
        raise ValueError("Analysis time must be greater than zero.")
    sample_consumed = w_initial_g - w_final_g
    if sample_consumed <= 0:
        raise ValueError("Initial mass must be greater than final mass.")
    volume_to_plasma = sample_consumed - w_waste_g
    if volume_to_plasma <= 0:
        raise ValueError(
            "Sample consumed must be greater than waste collected."
        )
    rate = (volume_to_plasma * 1000.0) / time_s  # µL/s
    return {
        "transport_rate_ul_s": rate,
        "sample_consumed_g": sample_consumed,
        "volume_to_plasma_g": volume_to_plasma,
        "status": "Success",
    }
