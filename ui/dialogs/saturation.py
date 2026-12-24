"""Button, menu and settings dialog of the detector linear-range filter.

The filter itself is :class:`app.saturation.SaturationFilter`, reached as
``window.saturation_filter``. These functions take the main window, show or
change the filter's state, and refresh the window afterwards.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app import detection
from app.saturation import (
    SOURCE_EQUATION,
    SOURCE_NONE,
    SOURCE_TYPED,
)
from core.detection.saturation import LIMIT_COEFF, LIMIT_MASS_EXP, REF_ACCUMULATIONS
from core.model import Isotope
from results.shared_plot_utils import release_window
from tools.theme import theme

SOURCE_TEXT = {
    SOURCE_EQUATION: "equation",
    SOURCE_TYPED: "typed",
    SOURCE_NONE: "no limit",
}
"""How each source of a limit is shown in the dialog."""

LIMIT_COLUMN = 1
PAIR_TABLE_HEIGHT = 200


def _n_removed(window, sample_name=None):
    stores = window.saturation_filtered_peaks
    if sample_name is not None:
        stores = {sample_name: stores.get(sample_name) or {}}
    return sum(len(plist) for store in stores.values() for plist in store.values())


def update_button_text(window):
    """Show the filter's state on its button.

    Args:
        window: The main window.
    """
    if not hasattr(window, 'saturation_filter_button'):
        return
    f = window.saturation_filter
    text = f"Linear-range filter: {'ON' if f.enabled else 'OFF'}"
    if f.enabled and f.remove:
        text += f" ({_n_removed(window):,} removed)"
    elif f.enabled:
        text += " (highlight only)"
    window.saturation_filter_button.setText(text)


def sync_button(window):
    """Match the button to the filter's state without triggering it, e.g. after loading a project.

    Args:
        window: The main window.
    """
    if not hasattr(window, 'saturation_filter_button'):
        return
    window.saturation_filter_button.blockSignals(True)
    window.saturation_filter_button.setChecked(bool(window.saturation_filter.enabled))
    window.saturation_filter_button.blockSignals(False)
    update_button_text(window)


def status_text(window, n):
    """Status-bar message after the filter ran.

    Args:
        window: The main window.
        n (int): Particles removed, or above the limit when only highlighting.

    Returns:
        str: Message.
    """
    f = window.saturation_filter
    if not f.remove:
        return f"Linear-range filter ON: {n} particle(s) above the limit, highlighted only"
    excl_ms = f.excluded_time() * 1000.0
    return (f"Linear-range filter ON: {n} particle event(s) removed, "
            f"{excl_ms:.1f} ms removed from the analysis time")


def refresh_all(window):
    """Bring every sample of the window up to date after the filter changed.

    The particles of each sample are put together again from its detected
    peaks, so Results, exports and batch results that read this window see
    the change without detecting again; the Results button is flagged and
    the current view is redrawn.

    Args:
        window: The main window.
    """
    for sample in window.sample_detected_peaks:
        detection.build_particles(window, sample)
    window._mark_results_changed()
    window.show_open_sample()


def apply_again(window):
    """Follow the filter's settings after they were changed elsewhere, such as by Undo.

    Args:
        window: The main window.
    """
    window.saturation_filter.restore()
    if window.saturation_filter.enabled:
        window.saturation_filter.apply()
    sync_button(window)
    refresh_all(window)


def on_toggled(window, checked):
    """Switch the filter on or off from its button.

    Args:
        window: The main window.
        checked (bool): New button state.
    """
    f = window.saturation_filter
    f.enabled = bool(checked)
    if checked:
        n = f.apply()
        msg = status_text(window, n)
    else:
        n = f.restore()
        msg = f"Linear-range filter OFF: {n} particle event(s) restored"
    window.status_label.setText(msg)
    window.user_action_logger.log_action(
        'ANALYSIS', 'Linear-range filter toggled',
        {'enabled': f.enabled, 'remove': f.remove, 'affected_particles': n})
    update_button_text(window)
    window.unsaved_changes = True
    refresh_all(window)


def show_menu(window, pos):
    """Show the right-click menu of the filter's button.

    Args:
        window: The main window.
        pos (QPoint): Local position of the context menu request.
    """
    f = window.saturation_filter
    menu = QMenu(window)

    configure_action = QAction("Limits and settings…", window)
    configure_action.triggered.connect(window.configure_saturation_filter)
    menu.addAction(configure_action)

    highlight_action = QAction("Highlight particles above the limit in the plot", window)
    highlight_action.setCheckable(True)
    highlight_action.setChecked(f.highlight)

    def _set_highlight(state):
        f.highlight = bool(state)
        f.save_settings()
        window.show_open_sample()

    highlight_action.toggled.connect(_set_highlight)
    menu.addAction(highlight_action)

    menu.addSeparator()
    if f.remove:
        excl_ms = f.excluded_time() * 1000.0
        text = (f"Removed: {_n_removed(window, window.current_sample):,} event(s), "
                f"{excl_ms:.1f} ms of analysis time (current sample)")
    else:
        text = "Particles above the limit are kept and only highlighted"
    info_action = QAction(text, window)
    info_action.setEnabled(False)
    menu.addAction(info_action)

    menu.exec(window.saturation_filter_button.mapToGlobal(pos))


def _limit_text(limit):
    return "" if limit is None else f"{limit:,.0f}"


def _parse_limit(text):
    text = (text or "").replace(",", "").replace(" ", "").strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value > 0 else None


def _isotopes_in(window, sample):
    """The isotopes detected in a sample, by mass.

    Args:
        window (MainWindow): The main window.
        sample (str): The sample.

    Returns:
        list[str]: Their names.
    """
    names = set(window.sample_detected_peaks.get(sample) or {})
    names |= set(window.saturation_filtered_peaks.get(sample) or {})
    return sorted(names, key=Isotope.named)


def _info_text(window, sample, info):
    acc = next((v['accumulations'] for v in info.values() if v['accumulations']), None)
    text = (
        "The detector (ADC) under-counts a particle when one of its points is higher "
        "than the limit of its isotope. The limit grows with the mass and with the "
        "accumulations per point:\n"
        f"    limit per point = {LIMIT_COEFF:g} · m^{LIMIT_MASS_EXP:g} × k × S(N) / S({REF_ACCUMULATIONS})\n"
        "k corrects for the state of the instrument on the day. It is measured in this "
        "project, by comparing isotopes of the same element in the large particles. "
        "Type a value in the Limit column to set one isotope yourself; clear it to go "
        "back to the automatic value.")
    if acc is not None and acc != REF_ACCUMULATIONS:
        text += (
            f"\n\nThis sample uses {acc} accumulations per point; S(N) / S({REF_ACCUMULATIONS}) "
            "scales the limits from 8 accumulations, because the loss happens in each extraction.")
    if not sample:
        text += "\n\nOpen a sample to see its limits."
    elif not info:
        text += "\n\nDetect particles first to see the limits of this sample."
    return text


def _factor_text(factor_info):
    p = theme.palette
    pairs = factor_info['pairs']
    if factor_info['measured']:
        return (f"<b>k = {factor_info['factor']:.2f}</b>, median of {len(pairs)} isotope "
                f"pair{'s' if len(pairs) != 1 else ''} in this project (selected and "
                "unselected isotopes)")
    return (f"<b>k = 1</b> (not measured). <span style='color:{p.danger}'>No element with "
            "two isotopes has large enough particles in this project, or the project has "
            "no unselected isotopes saved. The limits may be off by up to about 35 %.</span>")


def _pair_table(factor_info):
    pairs = factor_info['pairs']
    table = QTableWidget(len(pairs), 5)
    table.setHorizontalHeaderLabels(
        ["Sample", "Isotopes", "Measured limit", "Equation (k = 1)", "Ratio"])
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.NoSelection)
    table.setFixedHeight(PAIR_TABLE_HEIGHT)
    for row, pair in enumerate(pairs):
        element = pair['element']
        values = [
            pair['sample'],
            f"{Isotope(pair['major'], element).name} / {Isotope(pair['reference'], element).name}",
            f"{pair['measured']:,.0f}",
            f"{pair['equation']:,.0f}",
            f"{pair['measured'] / pair['equation']:.2f}",
        ]
        for col, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setTextAlignment(Qt.AlignCenter if col else Qt.AlignLeft | Qt.AlignVCenter)
            table.setItem(row, col, cell)
    return table


def _fill_table(table, window, sample, info, typed):
    f = window.saturation_filter
    p = theme.palette
    table.blockSignals(True)
    table.setRowCount(len(info))
    for row, (name, item) in enumerate(info.items()):
        limit = typed.get(name, item['auto'])
        source = SOURCE_TYPED if name in typed else item['auto_source']
        n_above = len(f.particles_above(sample, name, limit)) if limit is not None else 0
        values = [
            name,
            _limit_text(limit),
            SOURCE_TEXT[source],
            f"{n_above:,}",
        ]
        for col, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setData(Qt.UserRole, name)
            cell.setTextAlignment(Qt.AlignCenter if col else Qt.AlignLeft | Qt.AlignVCenter)
            if col != LIMIT_COLUMN:
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            if col == LIMIT_COLUMN and source == SOURCE_TYPED:
                bold = QFont()
                bold.setBold(True)
                cell.setFont(bold)
            if col == 2 and source != SOURCE_TYPED:
                cell.setForeground(QBrush(QColor(p.text_muted)))
            if col == 3 and n_above:
                cell.setForeground(QBrush(QColor(p.danger)))
            table.setItem(row, col, cell)
    table.blockSignals(False)


def configure(window):
    """Open the filter's dialog: each isotope's limit, and what happens above it.

    The project's day correction ``k`` is shown with the isotope pairs it was
    measured on, then the limits of the current sample with how many
    particles are above them. A typed value replaces the automatic limit of
    that isotope in every sample of the project.

    Args:
        window: The main window.
    """
    f = window.saturation_filter
    sample = window.current_sample
    names = _isotopes_in(window, sample) if sample else []
    saved = dict(f.overrides)
    f.overrides = {}
    auto = f.limit_info(sample, names) if names else {}
    f.overrides = saved
    info = {k: {'auto': v['limit'], 'auto_source': v['source'],
                'accumulations': v['accumulations']} for k, v in auto.items()}
    factor_info = f.factor_info()
    typed = dict(f.overrides)

    dialog = QDialog(window)
    dialog.setWindowTitle("Detector linear range")
    dialog.resize(760, 900)
    layout = QVBoxLayout(dialog)

    info_label = QLabel(_info_text(window, sample, info))
    info_label.setWordWrap(True)
    layout.addWidget(info_label)

    factor_group = QGroupBox("Day correction k, measured in this project")
    factor_layout = QVBoxLayout(factor_group)
    factor_label = QLabel(_factor_text(factor_info))
    factor_label.setWordWrap(True)
    factor_layout.addWidget(factor_label)
    if factor_info['pairs']:
        factor_layout.addWidget(_pair_table(factor_info))
    layout.addWidget(factor_group)

    if sample:
        acc = next((v['accumulations'] for v in info.values() if v['accumulations']), None)
        acc_text = f" ({acc} accumulations)" if acc else ""
        layout.addWidget(QLabel(f"Limits in the current sample: <b>{sample}</b>{acc_text}"))

    table = QTableWidget(0, 4)
    table.setHorizontalHeaderLabels(
        ["Isotope", "Limit (counts / point)", "Source", "Particles above"])
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                          | QAbstractItemView.AnyKeyPressed)
    layout.addWidget(table, 1)
    _fill_table(table, window, sample, info, typed)

    def _edited(cell):
        if cell.column() != LIMIT_COLUMN:
            return
        name = cell.data(Qt.UserRole)
        value = _parse_limit(cell.text())
        auto_limit = info[name]['auto']
        if value is None or (auto_limit is not None and round(value) == round(auto_limit)):
            typed.pop(name, None)
        else:
            typed[name] = value
        _fill_table(table, window, sample, info, typed)

    table.itemChanged.connect(_edited)

    group = QGroupBox("Particles above the limit")
    group_layout = QVBoxLayout(group)
    remove_rb = QRadioButton(
        "Remove them on all isotopes and take their time out of the analysis time")
    keep_rb = QRadioButton("Keep them, only highlight them in the signal plot")
    choice = QButtonGroup(dialog)
    choice.addButton(remove_rb)
    choice.addButton(keep_rb)
    (remove_rb if f.remove else keep_rb).setChecked(True)
    group_layout.addWidget(remove_rb)
    group_layout.addWidget(keep_rb)
    layout.addWidget(group)

    highlight_cb = QCheckBox("Highlight them in the signal plot")
    highlight_cb.setChecked(f.highlight)
    layout.addWidget(highlight_cb)

    buttons = QHBoxLayout()
    reset_btn = QPushButton("Reset all to automatic")

    def _reset():
        typed.clear()
        _fill_table(table, window, sample, info, typed)

    reset_btn.clicked.connect(_reset)
    buttons.addWidget(reset_btn)
    buttons.addStretch()
    ok_btn = QPushButton("OK")
    cancel_btn = QPushButton("Cancel")
    ok_btn.setDefault(True)
    ok_btn.clicked.connect(dialog.accept)
    cancel_btn.clicked.connect(dialog.reject)
    buttons.addWidget(ok_btn)
    buttons.addWidget(cancel_btn)
    layout.addLayout(buttons)

    result = dialog.exec()
    release_window(dialog)
    if result != QDialog.DialogCode.Accepted:
        return

    changed = (typed != f.overrides or remove_rb.isChecked() != f.remove)
    f.overrides = typed
    f.highlight = highlight_cb.isChecked()
    f.save_settings()
    if remove_rb.isChecked() != f.remove:
        if f.enabled:
            f.restore()
        f.remove = remove_rb.isChecked()

    window.user_action_logger.log_action(
        'ANALYSIS', 'Linear-range filter configured',
        {'overrides': dict(f.overrides), 'remove': f.remove, 'highlight': f.highlight})

    if f.enabled:
        n = f.apply()
        window.status_label.setText(status_text(window, n))
    if changed:
        window.unsaved_changes = True
    update_button_text(window)
    if f.enabled or changed:
        refresh_all(window)
    else:
        window.show_open_sample()
