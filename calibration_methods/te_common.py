"""Looks, small widgets and formulas that the calibration windows share."""
import csv
import logging

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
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

from results.shared_plot_utils import release_window
from tools.theme import app_qss, theme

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


def action_button(text, slot, main=False, height=0, width=0, tip=""):
    """A button of a calibration window.

    Args:
        text (str): Text on the button.
        slot (callable): Called when it is clicked.
        main (bool): It is what the user does next, in the accent colour.
        height (int): Lowest height in pixels, 0 for that of the style.
        width (int): Largest width in pixels, 0 for no limit.
        tip (str): Its tooltip.

    Returns:
        QPushButton: The button.
    """
    button = QPushButton(text)
    button.clicked.connect(slot)
    button.setToolTip(tip)
    if main:
        button.setObjectName("fbPrimary")
    if height:
        button.setMinimumHeight(height)
    if width:
        button.setMaximumWidth(width)
    return button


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


def theme_plot(plot):
    """Give a plot the background and the title colour of the theme.

    Args:
        plot (EnhancedPlotWidget): The plot.
    """
    plot.setBackground(theme.palette.plot_bg)
    plot.setTitle(plot.getPlotItem().titleLabel.text or None)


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

def export_table_to_csv(table, parent_widget, dialog_title="Export Detection Results"):
    """
    Export the contents of a QTableWidget or ResultsTableView to a CSV file.

    Opens a save-file dialog, writes column headers followed by every row,
    and reports success or failure via QMessageBox.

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

    file_path, _ = QFileDialog.getSaveFileName(
        parent_widget, dialog_title, "", "CSV Files (*.csv)"
    )
    if not file_path:
        return None
    if not file_path.endswith(".csv"):
        file_path += ".csv"

    try:
        with open(file_path, mode="w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            if hasattr(table, "cell_text"):
                headers = [table.header_text(c) for c in range(table.columnCount())]
                writer.writerow(headers)
                for row in range(table.rowCount()):
                    writer.writerow([table.cell_text(row, col)
                                     for col in range(table.columnCount())])
            else:
                headers = [
                    table.horizontalHeaderItem(c).text()
                    for c in range(table.columnCount())
                ]
                writer.writerow(headers)
                for row in range(table.rowCount()):
                    row_data = []
                    for col in range(table.columnCount()):
                        item = table.item(row, col)
                        row_data.append(item.text() if item else "")
                    writer.writerow(row_data)

        QMessageBox.information(
            parent_widget, "Export Successful", f"Results exported to {file_path}"
        )
        return file_path

    except (OSError, UnicodeError, ValueError) as exc:
        QMessageBox.critical(
            parent_widget, "Export Error", f"Error exporting results: {exc}"
        )
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Removing samples
# ──────────────────────────────────────────────────────────────────────────────


REMOVE_SAMPLES_TEXT = " Remove Selected Samples"


def style_remove_button(button, p=None):
    """Give a Remove button the theme's danger colours and a trash icon.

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
    button.setIcon(qta.icon('fa6s.trash-can', color=p.danger))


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
    """Return the danger-coloured trash icon used in context menus."""
    import qtawesome as qta

    return qta.icon('fa6s.trash-can', color=theme.palette.danger)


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


# ──────────────────────────────────────────────────────────────────────────────
# Ionic-calibration regression  (shared by ionic_CAL & te_standards)
# ──────────────────────────────────────────────────────────────────────────────

def fit_zero(x, y):
    """
    Force-through-zero (FTZ) linear regression.

    Finds the slope that minimises Σ(y - slope·x)² with intercept = 0.

    Equation
    --------
    slope = Σ(x·y) / Σ(x²)               [ordinary least squares, no intercept]
    R²    = 1 − Σ(y − ŷ)² / Σ(y²)        [denominator uses Σy² not Σ(y−ȳ)²
                                            because the model passes through 0]

    Args:
        x (np.ndarray): Concentration values (base unit, e.g. ppb).
        y (np.ndarray): Mean signal values (cps).

    Returns:
        dict with keys: slope, intercept (always 0), r_squared, y_fit.
    """
    slope = np.sum(x * y) / np.sum(x * x)
    y_fit = slope * x
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum(y ** 2)
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

    return {
        "slope": slope,
        "intercept": 0.0,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def fit_simple(x, y):
    """
    Ordinary least squares (OLS) linear regression.

    Finds slope and intercept that minimise Σ(y − slope·x − intercept)².

    Equation
    --------
    [slope, intercept] = (XᵀX)⁻¹ Xᵀy   via np.linalg.lstsq
    R²  = 1 − Σ(y − ŷ)² / Σ(y − ȳ)²

    Args:
        x (np.ndarray): Concentration values.
        y (np.ndarray): Mean signal values (cps).

    Returns:
        dict with keys: slope, intercept, r_squared, y_fit.
    """
    A = np.vstack([x, np.ones(len(x))]).T
    slope, intercept = np.linalg.lstsq(A, y, rcond=None)[0]
    y_fit = slope * x + intercept
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def fit_weighted(x, y, y_std):
    """
    Weighted least squares (WLS) linear regression.

    Points with lower variance receive higher weight, giving more influence
    to the most precise measurements.

    Equation
    --------
    wᵢ      = 1 / σᵢ²
    slope   = (Σw · Σwxy − Σwx · Σwy) / (Σw · Σwx² − (Σwx)²)
    intercept = (Σwx² · Σwy − Σwx · Σwxy) / (Σw · Σwx² − (Σwx)²)
    R²_w    = 1 − Σwᵢ(yᵢ − ŷᵢ)² / Σwᵢ(yᵢ − ȳ)²

    Falls back to OLS when the denominator is numerically zero (i.e. all
    points have equal / zero variance).

    Args:
        x (np.ndarray): Concentration values.
        y (np.ndarray): Mean signal values (cps).
        y_std (np.ndarray): Standard deviations of the signal.

    Returns:
        dict with keys: slope, intercept, r_squared, y_fit.
    """
    weights = 1.0 / (y_std ** 2)
    w_sum   = np.sum(weights)
    wx_sum  = np.sum(weights * x)
    wy_sum  = np.sum(weights * y)
    wxx_sum = np.sum(weights * x * x)
    wxy_sum = np.sum(weights * x * y)

    denominator = w_sum * wxx_sum - wx_sum * wx_sum

    if abs(denominator) > 1e-17:
        slope     = (w_sum * wxy_sum - wx_sum * wy_sum) / denominator
        intercept = (wxx_sum * wy_sum - wx_sum * wxy_sum) / denominator
        y_fit     = slope * x + intercept
        ss_res    = np.sum(weights * (y - y_fit) ** 2)
        ss_tot    = np.sum(weights * (y - np.mean(y)) ** 2)
        r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0
    else:
        ols = fit_simple(x, y)
        slope, intercept, y_fit = ols["slope"], ols["intercept"], ols["y_fit"]
        r_squared = ols["r_squared"]

    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "y_fit": y_fit,
    }


def compute_figures_of_merit(slope, intercept, sigma_blank):
    """
    Compute analytical figures of merit from regression results.

    Equations (IUPAC / Miller & Miller convention)
    -----------------------------------------------
    LOD = 3 · σ_blank / slope      [3-sigma limit of detection]
    LOQ = 10 · σ_blank / slope     [10-sigma limit of quantification]
    BEC = intercept / slope         [blank-equivalent concentration]
            (= LOD for FTZ, where intercept ≡ 0)

    All values are in the *base unit* (ppb by default) and are converted
    to the display unit separately before being shown in the UI.

    Args:
        slope (float): Calibration slope (cps / base_unit).
        intercept (float): Calibration intercept (cps).
        sigma_blank (float): Standard deviation of signal at lowest
            concentration standard (used as proxy for blank noise).

    Returns:
        dict with keys: lod, loq, bec.
            Values are np.nan when slope == 0.
    """
    if slope == 0:
        return {"lod": np.nan, "loq": np.nan, "bec": np.nan}

    lod = (3.0  * sigma_blank) / slope
    loq = (10.0 * sigma_blank) / slope
    bec = intercept / slope

    return {"lod": lod, "loq": loq, "bec": bec}


def run_all_fits_on_subset(x, y, y_std, included_mask, density):
    """
    Run the three calibration fits on the subset of points selected by
    ``included_mask`` and return the full result record for one isotope.

    Fits use only the included points, but ``y_fit`` is evaluated at
    every original x so the residuals subplot can show the distance
    between every point (included or not) and the fit line.

    Args:
        x, y, y_std: parallel 1-D numpy arrays (all points).
        included_mask: bool array same shape as x. True = use in fit.
        density: element density for the results record.

    Returns:
        dict or None. ``None`` when fewer than 2 included points remain.
    """
    if int(np.sum(included_mask)) < 2:
        return None

    xi = x[included_mask]
    yi = y[included_mask]
    si = y_std[included_mask]

    sigma_blank = float(si[int(np.argmin(xi))])

    f_zero     = fit_zero(xi, yi)
    f_simple   = fit_simple(xi, yi)
    f_weighted = fit_weighted(xi, yi, si)

    def eval_line(slope, intercept):
        return (slope * x + intercept).tolist()

    y_fit_zero     = eval_line(f_zero["slope"],     0.0)
    y_fit_simple   = eval_line(f_simple["slope"],   f_simple["intercept"])
    y_fit_weighted = eval_line(f_weighted["slope"], f_weighted["intercept"])

    fom_zero     = compute_figures_of_merit(
        f_zero["slope"],     0.0,                     sigma_blank)
    fom_simple   = compute_figures_of_merit(
        f_simple["slope"],   f_simple["intercept"],   sigma_blank)
    fom_weighted = compute_figures_of_merit(
        f_weighted["slope"], f_weighted["intercept"], sigma_blank)

    from calibration_methods.sensitivity_checks import slope_uncertainty
    unc_zero = slope_uncertainty(xi, yi, method='zero')
    unc_simple = slope_uncertainty(xi, yi, method='simple')
    unc_weighted = slope_uncertainty(xi, yi, si, method='weighted')
    fom_zero.update(slope_se=unc_zero['se'], slope_ci95=unc_zero['ci95'])
    fom_simple.update(slope_se=unc_simple['se'], slope_ci95=unc_simple['ci95'])
    fom_weighted.update(slope_se=unc_weighted['se'], slope_ci95=unc_weighted['ci95'])

    return {
        'zero': {
            'slope':     f_zero["slope"],
            'intercept': 0.0,
            'r_squared': f_zero["r_squared"],
            'y_fit':     y_fit_zero,
            **fom_zero,
        },
        'simple': {
            'slope':     f_simple["slope"],
            'intercept': f_simple["intercept"],
            'r_squared': f_simple["r_squared"],
            'y_fit':     y_fit_simple,
            **fom_simple,
        },
        'weighted': {
            'slope':     f_weighted["slope"],
            'intercept': f_weighted["intercept"],
            'r_squared': f_weighted["r_squared"],
            'y_fit':     y_fit_weighted,
            **fom_weighted,
        },
        'x':       x.tolist(),
        'y':       y.tolist(),
        'y_std':   y_std.tolist(),
        'density': density,
    }


def compute_outlier_indices(y, y_fit, included_mask, z_threshold=1.5):
    """Flag included points whose standardized residual exceeds ``z_threshold``.

    Standardization uses the sample standard deviation of the *included*
    residuals (ddof=1). With too few points the flag is disabled.

    Args:
        y (array-like): Measured signal values.
        y_fit (array-like): Fitted signal values, evaluated at every point.
        included_mask (array-like): Bool mask, True where the point is in the fit.
        z_threshold (float): Standardized-residual cut-off.

    Returns:
        set[int]: indices into the full ``y`` array.
    """
    y = np.asarray(y, dtype=float)
    y_fit = np.asarray(y_fit, dtype=float)
    if y.shape != y_fit.shape or len(y) == 0:
        return set()

    included_idx = [i for i, m in enumerate(included_mask) if m]
    if len(included_idx) < 4:
        return set()

    residuals = y - y_fit
    s = float(np.std(residuals[included_idx], ddof=1))
    if not np.isfinite(s) or s <= 0:
        return set()

    return {
        i for i in included_idx
        if abs(residuals[i] / s) > z_threshold
    }

def standards_in_sample_name(sample_name, presets):
    """
    Named multi-element standards (preset lists) found in a sample name.

    A preset such as ``71A``, ``68A-B`` or ``CMS-1 Rare Earth`` matches in
    any case, with ``-``, ``_``, ``.`` or a space (or nothing) between its
    characters, and not inside a longer word or number: ``71A_2ppb`` and
    ``68a_b 1 ppb`` match, ``171A`` does not. For a preset with spaces its
    first word alone (``CMS-1``) also matches.

    Args:
        sample_name: The sample (file or folder) name.
        presets: {preset name: [element symbols]}.

    Returns:
        (set of element symbols of the matched presets,
         sample name with the matched text blanked out).
    """
    import re
    found = set()
    remaining = sample_name
    names = []
    for preset in presets:
        names.append((preset, preset))
        head = preset.split(' ')[0]
        if head != preset:
            names.append((head, preset))
    names.sort(key=lambda item: -len(item[0]))
    for text, preset in names:
        chars = [re.escape(c) for c in text if c.isalnum()]
        if not chars:
            continue
        pattern = r'(?<![A-Za-z0-9])' + r'[-_. ]?'.join(chars) + r'(?![A-Za-z0-9])'
        if re.search(pattern, remaining, flags=re.IGNORECASE):
            found.update(presets[preset])
            remaining = re.sub(pattern, ' ', remaining, flags=re.IGNORECASE)
    return found, remaining


def elements_in_sample_name(sample_name, elements, presets=None):
    """
    Elements named in a calibration sample name.

    A name is cut into letter runs (digits, spaces and punctuation separate
    them). A run counts when it spells one or more element symbols with
    their exact capitalisation (``Fe``, ``FeCe``, the ``Ce`` of ``140Ce``),
    so lower-case unit text such as ``ppb`` is never read as ``Pb``, and
    all-capital words of three letters or more (``PPB``, ``ICP``, ``STD``)
    are ignored. Full
    element names (``Iron``, ``cerium``) are recognised in any case. When
    *presets* is given, named standards such as ``71A`` contribute all
    their elements (see :func:`standards_in_sample_name`), and their text
    is not read again as symbols (``68B-C`` is not boron and carbon).

    Args:
        sample_name: The sample (file or folder) name.
        elements: Periodic-table entries, each with ``symbol`` and ``name``.
        presets: Optional {standard name: [element symbols]}.

    Returns:
        set of element symbols found in the name.
    """
    import re
    symbols = {e['symbol'] for e in elements}
    names = {str(e.get('name', '')).lower(): e['symbol'] for e in elements if e.get('name')}
    found = set()
    if presets:
        found, sample_name = standards_in_sample_name(sample_name, presets)

    def split_symbols(run):
        if not run:
            return []
        for size in (2, 1):
            head = run[:size]
            if len(head) == size and head in symbols:
                rest = split_symbols(run[size:])
                if rest is not None:
                    return [head] + rest
        return None

    for run in re.findall(r'[A-Za-z]+', sample_name):
        if run.lower() in names:
            found.add(names[run.lower()])
            continue
        if len(run) >= 3 and run.isupper():
            continue
        parts = split_symbols(run) if run[0].isupper() else None
        if parts:
            found.update(parts)
    return found
