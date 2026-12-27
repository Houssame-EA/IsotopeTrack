"""Button, menu and settings dialog of the detector linear-range filter.

The filter itself is :class:`app.saturation.SaturationFilter`, reached as
``window.saturation_filter``. These functions take the main window, show or
change the filter's state, and refresh the window afterwards.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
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
    SOURCE_CALCULATED,
    SOURCE_MEASURED,
    SOURCE_NONE,
    SOURCE_TYPED,
)
from core.checks.linear_range import STILL_COUNTED
from core.model import Isotope
from tools.theme import theme
from ui.busy_lock import busy
from ui.dialogs.three_isotopes import ThreeIsotopesWindow
from widget.windows import release_window

SOURCE_TEXT = {
    SOURCE_MEASURED: "measured in this sample",
    SOURCE_TYPED: "typed",
    SOURCE_CALCULATED: "calculated from three isotopes",
    SOURCE_NONE: "not found",
}
"""How each source of a limit is shown in the dialog."""

LIMIT_COLUMN = 1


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
    detection.build_all(window, window.sample_detected_peaks)
    window.results_canvas.mark()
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
        with busy(window, "Looking for particles above the linear range", delay=0.4):
            n = f.apply(alive=QApplication.processEvents)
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
    menu.addAction("Limits and settings…").triggered.connect(lambda: configure(window))
    menu.addAction("Three isotopes (Dev new)…").triggered.connect(lambda: open_three_isotopes(window))
    highlight_action = menu.addAction("Highlight particles above the limit in the plot")
    highlight_action.setCheckable(True)
    highlight_action.setChecked(f.highlight)

    def _set_highlight(state):
        f.highlight = bool(state)
        f.save_settings()
        window.show_open_sample()

    highlight_action.toggled.connect(_set_highlight)
    menu.addSeparator()
    if f.remove:
        excl_ms = f.excluded_time() * 1000.0
        text = (f"Removed: {_n_removed(window, window.current_sample):,} event(s), "
                f"{excl_ms:.1f} ms of analysis time (current sample)")
    else:
        text = "Particles above the limit are kept and only highlighted"
    menu.addAction(text).setEnabled(False)
    menu.exec(window.saturation_filter_button.mapToGlobal(pos))
    menu.deleteLater()


def open_three_isotopes(window):
    """Open the window that calculates the limits which a sample does not show by itself.

    Args:
        window: The main window.
    """
    if not window.current_sample:
        window.notify("Open a sample first", "warning")
        return
    with busy(window, "Looking for the limits of the detector", delay=0.4):
        window.saturation_filter.measured.look(
            list(window.sample_detected_peaks), alive=QApplication.processEvents)
    dialog = ThreeIsotopesWindow(window)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        window.saturation_filter.calculated = dialog.calculated
        window.saturation_filter.forget_events()
        window.unsaved_changes = True
        window.user_action_logger.log_action(
            'ANALYSIS', 'Limits calculated from three isotopes', {'samples': len(dialog.calculated)})
        apply_again(window)
        window.warnings.refresh()
    release_window(dialog)


def _limit_text(limit):
    return "" if limit is None else f"{limit:,.0f}"


def parse_limit(text):
    """The limit that a user typed.

    Args:
        text (str | None): Such as ``"1,500"``.

    Returns:
        float | None: None when it is not a number above zero.
    """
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


def _info_text(sample, info):
    text = (
        "The detector (ADC) counts too little when one point of a particle is higher than the "
        "limit of its isotope. Each element shows its limit in each sample by itself: in the "
        "large particles, its most abundant isotope stops following the rarer ones. The limit is "
        f"where {100 * (1 - STILL_COUNTED):.0f} % of the counts are lost.\n\n"
        "It is not found when an element has no other isotope to compare with, or too few large "
        "particles. Nothing is filtered for it then. You can type a limit in the Limit column; "
        "clear it to go back to the one that is measured. “Three isotopes (Dev new)” in the menu of the "
        "filter button calculates the missing ones.")
    if not sample:
        text += "\n\nOpen a sample to see its limits."
    elif not info:
        text += "\n\nDetect particles first to see the limits of this sample."
    return text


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
            SOURCE_TEXT[source] + (f" (± {100 * item['error']:.0f} %)" if source == SOURCE_MEASURED else ""),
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


def _keep_typed(f, sample, before, typed, everywhere):
    """Keep the limits that were typed, cleared or changed in the dialog.

    Args:
        f (app.saturation.SaturationFilter): The filter.
        sample (str | None): The open sample.
        before (dict[str, float]): The typed limits as the dialog was opened.
        typed (dict[str, float]): As it was closed.
        everywhere (bool): For all samples, not only for the open one.
    """
    for name in {*before, *typed}:
        limit = typed.get(name)
        if limit == before.get(name) and not everywhere:
            continue
        if limit is None or everywhere:
            f.overrides.pop(name, None)
        if everywhere and limit is not None:
            f.overrides[name] = limit
            for other in list(f.sample_overrides):
                f.set_limit(other, name, None)
        elif sample:
            f.set_limit(sample, name, limit)
    f.forget_events()


def configure(window):
    """Open the filter's dialog: the limits of the open sample, and what happens above them.

    Args:
        window: The main window.
    """
    f = window.saturation_filter
    sample = window.current_sample
    names = _isotopes_in(window, sample) if sample else []
    if names:
        f.measured.look([sample])
    typed = {**f.overrides, **(f.sample_overrides.get(sample) or {})}
    typed_before = dict(typed)
    measured = {name: f.measured.known(sample, Isotope.named(name).element) for name in names}
    calculated = f.calculated.get(sample) or {}
    info = {name: {'auto': calculated.get(name) if found is None else found.limit_at(Isotope.named(name).mass),
                   'auto_source': (SOURCE_MEASURED if found is not None
                                   else SOURCE_CALCULATED if name in calculated else SOURCE_NONE),
                   'error': None if found is None else found.error}
            for name, found in measured.items()}

    dialog = QDialog(window)
    dialog.setWindowTitle("Detector linear range")
    dialog.resize(760, 760)
    layout = QVBoxLayout(dialog)

    info_label = QLabel(_info_text(sample, info))
    info_label.setWordWrap(True)
    layout.addWidget(info_label)

    if sample:
        layout.addWidget(QLabel(f"Limits in the current sample: <b>{sample}</b>"))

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
        value = parse_limit(cell.text())
        auto_limit = info[name]['auto']
        if value is None or (auto_limit is not None and round(value) == round(auto_limit)):
            typed.pop(name, None)
        else:
            typed[name] = value
        _fill_table(table, window, sample, info, typed)

    table.itemChanged.connect(_edited)

    everywhere_cb = QCheckBox("Use the limits that I type for all samples")
    layout.addWidget(everywhere_cb)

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
    reset_btn = QPushButton("Reset all to measured")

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

    changed = (typed != typed_before or remove_rb.isChecked() != f.remove)
    _keep_typed(f, sample, typed_before, typed, everywhere_cb.isChecked())
    f.highlight = highlight_cb.isChecked()
    f.save_settings()
    if remove_rb.isChecked() != f.remove:
        if f.enabled:
            f.restore()
        f.remove = remove_rb.isChecked()

    window.user_action_logger.log_action(
        'ANALYSIS', 'Linear-range filter configured',
        {'overrides': dict(f.overrides), 'in_samples': len(f.sample_overrides),
         'remove': f.remove, 'highlight': f.highlight})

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
