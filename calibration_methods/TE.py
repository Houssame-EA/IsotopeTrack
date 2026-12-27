import logging
import sys

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from calibration_methods import calibration_registry
from ui.widgets.amounts import UnitFollower
from calibration_methods.te_common import (
    base_stylesheet,
    color_icons,
    return_button_icon_color,
    return_button_style,
)
from calibration_methods.TE_input import InputMethodCalibration
from calibration_methods.TE_mass import MassMethodWidget
from calibration_methods.TE_number import NumberMethodWidget
from calibration_methods.te_warnings import TransportWarnings
from calibration_methods.te_window import ParticleMethod
from tools.theme import theme
from utils.qt_layouts import remove_widgets

_itk_log = logging.getLogger("IsotopeTrack.calibration_methods.TE")

# ── user-action logging ──────────────────────────────────────────────────────
def _ual():
    """Return the UserActionLogger, or None if logging isn't ready."""
    try:
        from tools.logging_utils import logging_manager
        return logging_manager.get_user_action_logger()
    except (ImportError, AttributeError):
        _itk_log.exception("Handled exception in _ual")
        return None

# Display label -> signal name. Sourced from the calibration registry so the
# mapping lives in one place (see calibration_methods/calibration_registry.py).
_METHOD_SIGNAL_MAP = calibration_registry.label_to_signal_map()


class TransportRateCalibrationWindow(QDialog):
    """Top-level dialog housing the three calibration method widgets."""

    calibration_completed = Signal(str, float)

    def __init__(self, selected_methods, parent=None):
        """
        Initialise the Transport Rate Calibration dialog.

        Args:
            selected_methods (list[str]): Method labels to expose
                (e.g. ``['Liquid weight', 'Number based', 'Mass based']``).
            parent (QWidget | None): Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Transport Rate Calibration")
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.selected_methods = selected_methods
        self._build_ui()
        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())
        self.showMaximized()
        ual = _ual()
        if ual:
            ual.log_action('DIALOG_OPEN', 'Opened Transport Rate Calibration',
                           {'methods': self.selected_methods})

    # ── Event overrides ──────────────────────────────────────────────────

    def closeEvent(self, event):
        """Hide the window instead of destroying it on close."""
        event.ignore()
        self.hide()

    # ── Theme ────────────────────────────────────────────────────────────

    def apply_theme(self, *_):
        """Re-apply all stylesheets from the current theme palette.
        Runs on init and whenever theme.themeChanged fires.
        """
        p = theme.palette
        self.setStyleSheet(base_stylesheet(p))
        if hasattr(self, "return_btn"):
            self.return_btn.setStyleSheet(return_button_style(p))
            self.return_btn.setIcon(
                qta.icon("fa6s.house", color=return_button_icon_color(p)))
        for part in (self, *self._method_widgets.values()):
            color_icons(part)

    # ── UI construction ──────────────────────────────────────────────────

    def _build_ui(self):
        """Construct the header, method selector, content area, and scroll wrapper."""
        main_widget = QWidget()
        main_widget.setObjectName("scrollContent")
        main_layout = QVBoxLayout(main_widget)
        main_layout.setSpacing(8)
        main_layout.setContentsMargins(8, 8, 8, 8)

        toolbar = QFrame()
        toolbar.setObjectName("fbToolbar")
        header = QHBoxLayout(toolbar)
        header.setContentsMargins(6, 4, 6, 4)
        header.setSpacing(6)

        self.return_btn = QPushButton(" Back to Main")
        self.return_btn.setObjectName("returnButton")
        self.return_btn.setToolTip("Hide this window and return to the main window")
        def _back_and_log():
            ual = _ual()
            if ual:
                ual.log_action('CLICK', 'Transport Rate Calibration — Back to Main')
            self.hide()
        self.return_btn.clicked.connect(_back_and_log)
        header.addWidget(self.return_btn)

        sep = QFrame()
        sep.setObjectName("fbSep")
        sep.setFrameShape(QFrame.VLine)
        header.addWidget(sep)

        title = QLabel("Transport Rate Calibration")
        title.setObjectName("appTitle")
        header.addWidget(title)
        header.addSpacing(12)

        self.method_combo = QComboBox()
        self.method_combo.addItems(self.selected_methods)
        header.addWidget(QLabel("Method"))
        header.addWidget(self.method_combo)
        header.addSpacing(20)

        header.addWidget(QLabel("Sample flow rate"))
        self.flow_rate_edit = QLineEdit()
        self.flow_rate_edit.setPlaceholderText("optional")
        self.flow_rate_edit.setFixedWidth(80)
        self.flow_rate_edit.setValidator(QDoubleValidator(0.0, 1e6, 4))
        self.flow_rate_edit.setToolTip(
            "Sample flow rate (uptake rate) into the nebulizer.\n"
            "When set, the transport efficiency is shown next to each\n"
            "transport rate: efficiency = transport rate / flow rate.")
        header.addWidget(self.flow_rate_edit)
        self.flow_rate_unit = QComboBox()
        self.flow_rate_unit.addItems(list(calibration_registry.FLOW_RATE_UNITS))
        header.addWidget(self.flow_rate_unit)
        self.efficiency_label = QLabel("")
        self.efficiency_label.setObjectName("efficiencyLabel")
        header.addSpacing(8)
        header.addWidget(self.efficiency_label)
        header.addStretch()
        main_layout.addWidget(toolbar)
        self._toolbar = toolbar

        self._content_widget = QWidget()
        self._content_layout = QVBoxLayout(self._content_widget)

        self._method_widgets = {
            "Liquid weight": InputMethodCalibration(),
            "Number based": NumberMethodWidget(),
            "Mass based": MassMethodWidget(),
        }
        for w in self._method_widgets.values():
            w.calibration_completed.connect(self._on_calibration_completed)
            w.flow_rate_ul_s = self.flow_rate_ul_s
            self.destroyed.connect(w.deleteLater)

        self.method = None
        if self.selected_methods:
            self.method = self._method_widgets[self.selected_methods[0]]
            self._content_layout.addWidget(self.method)

        main_layout.addWidget(self._content_widget)

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(main_widget)
        scroll.setWidgetResizable(True)

        dialog_layout = QVBoxLayout(self)
        dialog_layout.setContentsMargins(0, 0, 0, 0)
        dialog_layout.addWidget(scroll)
        self._watch_methods(scroll)

        self.method_combo.currentIndexChanged.connect(self._show_selected_method)
        self._load_flow_rate()
        self.flow_rate_edit.editingFinished.connect(self._on_flow_rate_changed)
        self.flow_rate_unit.currentTextChanged.connect(self._on_flow_rate_unit_changed)
        self.setMinimumSize(800, 600)

    def _watch_methods(self, scroll):
        """Warn about problems in the signals and the lines of the method that is shown.

        Args:
            scroll (QScrollArea): What fills the window.
        """
        self.warnings = TransportWarnings(self, self._toolbar, self._toolbar.layout().addWidget, scroll)
        UnitFollower(self, self.warnings.refresh)
        bars = [scroll.verticalScrollBar()]
        for method in self._method_widgets.values():
            if isinstance(method, ParticleMethod):
                method.signals_changed.connect(lambda method=method: self._changed(method, self.warnings.look))
                method.fits_changed.connect(lambda method=method: self._changed(method, self.warnings.refresh))
                bars.append(method.centralWidget().verticalScrollBar())
        for bar in bars:
            bar.valueChanged.connect(self.warnings.board.card.look_behind_soon)

    def _changed(self, method, then):
        """Tell the warnings that a method changed, when it is the one that is shown."""
        if method is self.method:
            then()

    # ── Sample flow rate ──────────────────────────────────────────────────

    def flow_rate_ul_s(self):
        """Sample flow rate entered in the top bar, in µL/s, or None when empty.

        Returns:
            float | None: Flow rate in µL/s.
        """
        text = self.flow_rate_edit.text().strip().replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            return None
        if value <= 0:
            return None
        return calibration_registry.flow_rate_to_ul_s(value, self.flow_rate_unit.currentText())

    def _load_flow_rate(self):
        """Fill the top bar from the flow rate stored in the main window (project)."""
        main = self.parent()
        unit = getattr(main, 'sample_flow_rate_unit', None) or calibration_registry.DEFAULT_FLOW_RATE_UNIT
        flow = getattr(main, 'sample_flow_rate_ul_s', None)
        self.flow_rate_unit.blockSignals(True)
        self.flow_rate_unit.setCurrentText(unit)
        self.flow_rate_unit.blockSignals(False)
        self._shown_unit = unit
        self.flow_rate_edit.setText(
            f"{calibration_registry.flow_rate_from_ul_s(flow, unit):g}" if flow else "")
        self._refresh_efficiency()

    def _on_flow_rate_unit_changed(self, unit):
        """Keep the same flow when only the unit changes, by converting the number shown."""
        text = self.flow_rate_edit.text().strip().replace(",", ".")
        try:
            ul_s = calibration_registry.flow_rate_to_ul_s(float(text), self._shown_unit)
            self.flow_rate_edit.setText(f"{calibration_registry.flow_rate_from_ul_s(ul_s, unit):g}")
        except ValueError:
            pass
        self._shown_unit = unit
        self._on_flow_rate_changed()

    def _on_flow_rate_changed(self):
        """Store the flow rate in the main window and show the new efficiency."""
        main = self.parent()
        if main is not None:
            flow = self.flow_rate_ul_s()
            unit = self.flow_rate_unit.currentText()
            if (flow != getattr(main, 'sample_flow_rate_ul_s', None)
                    or unit != getattr(main, 'sample_flow_rate_unit', None)):
                main.sample_flow_rate_ul_s = flow
                main.sample_flow_rate_unit = unit
                main.unsaved_changes = True
                ual = _ual()
                if ual:
                    ual.log_action('ANALYSIS', 'Sample flow rate set',
                                   {'flow_rate_uL_s': flow, 'unit': unit})
        self._refresh_efficiency()
        for w in self._method_widgets.values():
            refresh = getattr(w, 'refresh_efficiency', None)
            if refresh is not None:
                refresh()

    def _refresh_efficiency(self):
        """Show the efficiency of the main window's average transport rate."""
        main = self.parent()
        eff = calibration_registry.transport_efficiency_percent(
            getattr(main, 'average_transport_rate', 0), self.flow_rate_ul_s())
        self.efficiency_label.setText(
            f"Transport efficiency: {eff:.1f} % (average)" if eff is not None else "")

    # ── Slots ─────────────────────────────────────────────────────────────

    def _show_selected_method(self, index):
        """Swap the visible calibration widget to match the combo-box selection.

        Args:
            index (int): Combo-box index of the newly selected method.
        """
        if 0 <= index < len(self.selected_methods):
            _method_key = self.selected_methods[index]
        else:
            _method_key = self.method_combo.currentText()
        ual = _ual()
        if ual:
            ual.log_action('CLICK', f'Transport Rate method switched: {_method_key}',
                           {'method': _method_key, 'index': index})
        remove_widgets(self._content_layout, delete=False)

        if 0 <= index < len(self.selected_methods):
            key = self.selected_methods[index]
        else:
            key = self.method_combo.currentText()

        widget = self.method = self._method_widgets.get(key)
        self.warnings.look()
        if widget:
            self._content_layout.addWidget(widget)
        else:
            _itk_log.warning(f"Warning: no widget for method '{key}'")

    def _on_calibration_completed(self, method, transport_rate):
        """Re-emit the calibration result with a standardised method name.

        Args:
            method (str): Method name as emitted by the child widget.
            transport_rate (float): Calculated transport rate in µL/s.
        """
        standardised = _METHOD_SIGNAL_MAP.get(method, method)
        ual = _ual()
        if ual:
            ual.log_action('ANALYSIS',
                           f'Transport Rate calibration completed: {standardised}',
                           {'method': standardised,
                            'transport_rate_uL_s': round(transport_rate, 6)})
        self.calibration_completed.emit(standardised, transport_rate)
        QTimer.singleShot(0, self._refresh_efficiency)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TransportRateCalibrationWindow(
        calibration_registry.default_transport_labels()
    )
    window.showMaximized()
    sys.exit(app.exec())