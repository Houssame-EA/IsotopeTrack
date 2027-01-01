"""Button and menu of the detector linear-range filter.

The filter itself is :class:`app.saturation.SaturationFilter`, reached as
``window.saturation_filter``. These functions take the main window, show or
change the filter's state, and refresh the window afterwards. The window with
the limits is :mod:`ui.dialogs.saturation_window`.
"""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QDialog, QMenu

from app import detection
from app.limit_history import instrument_of
from ui.busy_lock import busy
from ui.dialogs.saturation_history import SaturationHistoryWindow
from ui.dialogs.saturation_window import SaturationWindow
from widget.windows import release_window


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
        text += " (only marked)"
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
        n (int): Particles above the limit, when they are only marked.

    Returns:
        str: Message.
    """
    f = window.saturation_filter
    if not f.remove:
        return f"Linear-range filter ON: {n} particle(s) above the limit, only marked"
    taken = [seconds for seconds in window.saturation_excluded_time_s.values() if seconds]
    where = "1 sample" if len(taken) == 1 else f"{len(taken)} samples"
    return (f"Linear-range filter ON: {_n_removed(window):,} particle event(s) removed in {where}, "
            f"with {sum(taken):.2f} s of their time")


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
    menu.addAction("Saturation history…").triggered.connect(lambda: open_history(window))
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
        text = "Particles above the limit are kept, and only marked"
    menu.addAction(text).setEnabled(False)
    menu.exec(window.saturation_filter_button.mapToGlobal(pos))
    menu.deleteLater()


def configure(window):
    """Open the window with the limits of the open sample, and use what is chosen there.

    Args:
        window: The main window.
    """
    if not window.current_sample:
        window.notify("Open a sample first", "warning")
        return
    with busy(window, "Looking for the limits of the detector", delay=0.4):
        window.saturation_filter.measured.look([window.current_sample], alive=QApplication.processEvents)
    dialog = SaturationWindow(window)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        use(window, dialog)
    release_window(dialog)


def open_history(window):
    """Open the window with the limits of earlier sessions, and use the curve that is chosen there.

    Args:
        window: The main window.
    """
    f, sample = window.saturation_filter, window.current_sample
    dialog = SaturationHistoryWindow(f.shapes, window, instrument_of(window, sample) if sample else None)
    if dialog.exec() == QDialog.DialogCode.Accepted and dialog.shapes != f.shapes:
        f.shapes = dialog.shapes
        window.unsaved_changes = True
        with busy(window, "Using the new curve", delay=0.4):
            apply_again(window)
        window.warnings.refresh()
    release_window(dialog)


def use(window, dialog):
    """Take over what was chosen in the window with the limits, and switch the filter on.

    Args:
        window: The main window.
        dialog (SaturationWindow): The window with the limits.
    """
    f = window.saturation_filter
    if f.enabled:
        f.restore()
    dialog.keep()
    window.user_action_logger.log_action(
        'ANALYSIS', 'Linear-range filter configured',
        {'overrides': dict(f.overrides), 'in_samples': len(f.sample_overrides),
         'remove': f.remove, 'highlight': f.highlight})
    on_toggled(window, True)
    sync_button(window)
    window.warnings.refresh()
