"""Settings window of IsotopeTrack.

One window holds every app-wide preference: the theme, the units and number
format, automatic saving, update checks and crash reports. Every change is
applied at once and saved, so the window has no OK or Cancel button.

Open it with :func:`open_settings`; only one Settings window exists at a time.
"""
from __future__ import annotations

import logging
import weakref

import qtawesome as qta
from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QComboBox, QDialog, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from tools.claude_desktop import SHOWN, chosen
from tools.theme import Palette, dialog_qss, theme
from widget.modern_controls import ToggleSwitch, chevron_icon, mix_colors
from utils.unit import (
    CONCENTRATION_UNITS, DIAMETER_UNITS, MASS_UNITS, MOLES_UNITS,
    ExportUnits, units,
)

_itk_log = logging.getLogger("IsotopeTrack.ui.settings")

PAGE_APPEARANCE = "appearance"
PAGE_UNITS = "units"
PAGE_AUTOSAVE = "autosave"
PAGE_UPDATES = "updates"
PAGE_CLAUDE = "claude"

_PAGES = (
    (PAGE_APPEARANCE, "Appearance", "fa6s.palette"),
    (PAGE_UNITS, "Units && Format", "fa6s.ruler"),
    (PAGE_AUTOSAVE, "Auto Save", "fa6s.floppy-disk"),
    (PAGE_UPDATES, "Updates && Privacy", "fa6s.shield-halved"),
    (PAGE_CLAUDE, "Claude Desktop", "fa6s.link"),
)

_SETTINGS_ORG = "IsotopeTrack"
_MIN_AUTOSAVE_MS = 30_000


def _settings_qss(p: Palette) -> str:
    """Style sheet of the Settings window for palette *p*."""
    up = chevron_icon(p.text_secondary, True)
    down = chevron_icon(p.text_secondary, False)
    dark = p.name == "dark"
    sidebar_bg = p.bg_sidebar_alt if dark else p.bg_tertiary
    content_bg = p.bg_primary if dark else p.bg_secondary
    card_bg = p.bg_secondary if dark else "#ffffff"
    nav_hover = mix_colors(sidebar_bg, p.text_primary, 0.07).name()
    nav_checked = mix_colors(sidebar_bg, p.text_primary, 0.12).name()
    return dialog_qss(p) + f"""
        QDialog#settingsWindow {{
            background-color: {content_bg};
        }}
        QFrame#settingsSidebar {{
            background-color: {sidebar_bg};
            border: none;
            border-right: 1px solid {p.border};
        }}
        QLabel#settingsSidebarTitle {{
            color: {p.text_primary};
            font-size: 17px;
            font-weight: 700;
            padding: 0 0 0 6px;
        }}
        QLabel#settingsVersion {{
            color: {p.text_muted};
            font-size: 11px;
            padding-left: 8px;
        }}
        QPushButton#settingsNav {{
            text-align: left;
            padding: 0 12px;
            border: none;
            border-radius: 8px;
            background: transparent;
            color: {p.text_secondary};
            font-size: 13px;
            font-weight: 500;
            min-width: 0;
        }}
        QPushButton#settingsNav:hover {{
            background: {nav_hover};
            color: {p.text_primary};
            border: none;
        }}
        QPushButton#settingsNav:checked {{
            background: {nav_checked};
            color: {p.text_primary};
            font-weight: 600;
        }}
        QScrollArea#settingsScroll, QWidget#settingsPage {{
            background: {content_bg};
            border: none;
        }}
        QLabel#settingsPageTitle {{
            color: {p.text_primary};
            font-size: 22px;
            font-weight: 700;
        }}
        QLabel#settingsPageSubtitle {{
            color: {p.text_secondary};
            font-size: 13px;
        }}
        QLabel#settingsSectionLabel {{
            color: {p.text_muted};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.6px;
            padding-left: 2px;
        }}
        QFrame#settingsCard {{
            background: {card_bg};
            border: 1px solid {p.border};
            border-radius: 12px;
        }}
        QFrame#settingsDivider {{
            background: {p.border_subtle if not dark else p.border};
            border: none;
            max-height: 1px;
            min-height: 1px;
        }}
        QLabel#settingsRowTitle {{
            color: {p.text_primary};
            font-size: 13px;
            font-weight: 600;
        }}
        QLabel#settingsRowHint {{
            color: {p.text_secondary};
            font-size: 12px;
        }}
        QLabel#settingsPreviewName {{
            color: {p.text_secondary};
            font-size: 12px;
        }}
        QLabel#settingsPreviewValue {{
            color: {p.text_primary};
            font-family: "Menlo", "SF Mono", "Consolas", monospace;
            font-size: 12px;
        }}
        QLabel#settingsThemeLabel {{
            color: {p.text_primary};
            font-size: 12px;
        }}
        QPushButton#settingsSecondary {{
            background: {card_bg};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 6px 14px;
            font-weight: 600;
            min-width: 0;
        }}
        QPushButton#settingsSecondary:hover {{
            background: {p.bg_hover};
            border-color: {p.text_muted};
        }}
        QDialog#settingsWindow QComboBox, QDialog#settingsWindow QSpinBox {{
            min-height: 24px;
            border-radius: 7px;
            padding: 2px 8px;
            background: {card_bg if not dark else p.bg_tertiary};
        }}
        QDialog#settingsWindow QComboBox:hover, QDialog#settingsWindow QSpinBox:hover {{
            border-color: {p.text_muted};
        }}
        QDialog#settingsWindow QComboBox::drop-down {{
            border: none;
            width: 22px;
        }}
        QDialog#settingsWindow QComboBox::down-arrow {{
            image: url({down});
            width: 10px;
            height: 10px;
        }}
        QDialog#settingsWindow QSpinBox {{
            padding-right: 20px;
        }}
        QDialog#settingsWindow QSpinBox::up-button,
        QDialog#settingsWindow QSpinBox::down-button {{
            subcontrol-origin: border;
            width: 18px;
            border: none;
            background: transparent;
        }}
        QDialog#settingsWindow QSpinBox::up-button {{
            subcontrol-position: top right;
            margin-top: 3px;
        }}
        QDialog#settingsWindow QSpinBox::down-button {{
            subcontrol-position: bottom right;
            margin-bottom: 3px;
        }}
        QDialog#settingsWindow QSpinBox::up-arrow {{
            image: url({up});
            width: 9px;
            height: 9px;
        }}
        QDialog#settingsWindow QSpinBox::down-arrow {{
            image: url({down});
            width: 9px;
            height: 9px;
        }}
        QDialog#settingsWindow QSpinBox::up-arrow:disabled,
        QDialog#settingsWindow QSpinBox::down-arrow:disabled {{
            image: none;
        }}
        QDialog#settingsWindow QComboBox {{
            min-width: 92px;
        }}
    """


class ThemeCard(QAbstractButton):
    """A clickable miniature of the app window for one theme choice."""

    def __init__(self, mode: str, parent=None):
        super().__init__(parent)
        self._mode = mode
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(148, 96)

    def _draw_window(self, painter: QPainter, rect: QRectF, dark: bool) -> None:
        bg = "#1e1e1e" if dark else "#f6f8fb"
        side = "#2a2a2d" if dark else "#2c3e50"
        bar = "#3a3a3d" if dark else "#d4dde6"
        line = "#4a4a4d" if dark else "#e3e9ef"
        acc = "#007acc" if dark else "#2196F3"
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRect(rect)
        painter.setBrush(QColor(side))
        painter.drawRect(QRectF(rect.left(), rect.top(), rect.width() * 0.26, rect.height()))
        cx = rect.left() + rect.width() * 0.33
        cw = rect.width() * 0.60
        painter.setBrush(QColor(bar))
        painter.drawRoundedRect(QRectF(cx, rect.top() + 10, cw * 0.55, 6), 3, 3)
        painter.setBrush(QColor(line))
        painter.drawRoundedRect(QRectF(cx, rect.top() + 24, cw, 26), 4, 4)
        painter.setPen(QPen(QColor(acc), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        y0 = rect.top() + 44
        pts = [(0.0, 0), (0.2, -4), (0.35, -2), (0.5, -14), (0.62, -3), (0.8, -6), (1.0, -1)]
        path = QPainterPath()
        for i, (fx, dy) in enumerate(pts):
            px, py = cx + 4 + (cw - 8) * fx, y0 + dy
            if i == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)
        painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(acc))
        painter.drawRoundedRect(QRectF(cx, rect.top() + 58, cw * 0.32, 7), 3.5, 3.5)
        painter.setBrush(QColor(bar))
        painter.drawRoundedRect(QRectF(cx + cw * 0.38, rect.top() + 58, cw * 0.25, 7), 3.5, 3.5)
        for i in range(3):
            painter.setBrush(QColor(255, 255, 255, 60 if dark else 90))
            painter.drawRoundedRect(
                QRectF(rect.left() + 5, rect.top() + 12 + i * 10,
                       rect.width() * 0.26 - 10, 4), 2, 2)

    def paintEvent(self, _event) -> None:
        p = theme.palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        clip = QPainterPath()
        clip.addRoundedRect(outer, 10, 10)
        painter.save()
        painter.setClipPath(clip)
        if self._mode == "system":
            left = QPainterPath()
            left.moveTo(outer.topLeft())
            left.lineTo(outer.right() - outer.width() * 0.35, outer.top())
            left.lineTo(outer.left() + outer.width() * 0.35, outer.bottom())
            left.lineTo(outer.bottomLeft())
            left.closeSubpath()
            self._draw_window(painter, outer, dark=True)
            painter.setClipPath(clip.intersected(left))
            self._draw_window(painter, outer, dark=False)
        else:
            self._draw_window(painter, outer, dark=self._mode == "dark")
        painter.restore()
        if self.isChecked():
            pen = QPen(QColor(p.accent), 2.4)
        elif self.underMouse():
            pen = QPen(QColor(p.text_muted), 1.2)
        else:
            pen = QPen(QColor(p.border), 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(outer, 10, 10)
        if self.isChecked():
            badge = QRectF(outer.right() - 24, outer.bottom() - 24, 18, 18)
            painter.setPen(QPen(QColor("#ffffff"), 1.5))
            painter.setBrush(QColor(p.accent))
            painter.drawEllipse(badge)
            tick = QPainterPath()
            tick.moveTo(badge.left() + 5, badge.center().y())
            tick.lineTo(badge.left() + 8, badge.center().y() + 3)
            tick.lineTo(badge.left() + 13, badge.center().y() - 3)
            painter.setPen(QPen(QColor("#ffffff"), 1.8, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(tick)

    def enterEvent(self, event) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.update()
        super().leaveEvent(event)


def _label(text: str, name: str, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


class _Card(QFrame):
    """A rounded group of setting rows separated by thin lines."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsCard")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._rows = 0

    def add_widget(self, widget: QWidget) -> QWidget:
        if self._rows:
            div = QFrame()
            div.setObjectName("settingsDivider")
            wrap = QHBoxLayout()
            wrap.setContentsMargins(16, 0, 16, 0)
            wrap.addWidget(div)
            self._lay.addLayout(wrap)
        self._lay.addWidget(widget)
        self._rows += 1
        return widget

    def add_row(self, title: str, hint: str | None, *controls: QWidget) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(_label(title, "settingsRowTitle"))
        if hint:
            text.addWidget(_label(hint, "settingsRowHint", wrap=True))
        lay.addLayout(text, 1)
        for c in controls:
            lay.addWidget(c, 0, Qt.AlignmentFlag.AlignVCenter)
        return self.add_widget(row)


class _Page(QWidget):
    """A scrollable settings page with a title, a subtitle and sections."""

    def __init__(self, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsPage")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(36, 30, 36, 30)
        self.body.setSpacing(6)
        self.body.addWidget(_label(title, "settingsPageTitle"))
        sub = _label(subtitle, "settingsPageSubtitle", wrap=True)
        self.body.addWidget(sub)
        self.body.addSpacing(16)

    def section(self, title: str | None = None) -> _Card:
        if title:
            self.body.addSpacing(6)
            self.body.addWidget(_label(title.upper(), "settingsSectionLabel"))
            self.body.addSpacing(4)
        card = _Card()
        self.body.addWidget(card)
        self.body.addSpacing(14)
        return card

    def finish(self) -> None:
        self.body.addStretch(1)


def _main_windows():
    return list(getattr(QApplication.instance(), "main_windows", []) or [])


class SettingsWindow(QDialog):
    """The Settings window: sidebar of pages on the left, page on the right."""

    pageChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsWindow")
        self.setWindowTitle("Settings")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(860, 640)
        self.setMinimumSize(720, 480)

        self._units_timer = QTimer(self, singleShot=True, interval=250)
        self._units_timer.timeout.connect(self._commit_units)
        self._autosave_timer = QTimer(self, singleShot=True, interval=400)
        self._autosave_timer.timeout.connect(self._commit_autosave)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        self._stack = QStackedWidget()
        self._page_index = {}
        for key, builder in (
            (PAGE_APPEARANCE, self._build_appearance),
            (PAGE_UNITS, self._build_units),
            (PAGE_AUTOSAVE, self._build_autosave),
            (PAGE_UPDATES, self._build_updates),
        ):
            self._add_page(key, builder)
        self._claude_page = None
        self.show_claude(chosen(SHOWN))
        root.addWidget(self._stack, 1)

        ref = weakref.ref(self)

        def _on_theme(*_):
            w = ref()
            if w is not None:
                w._apply_theme()

        def _on_units(*_):
            w = ref()
            if w is not None:
                w._load_units(units.current)

        theme.themeChanged.connect(_on_theme)
        units.unitsChanged.connect(_on_units)

        def _disconnect(*_):
            for sig, slot in ((theme.themeChanged, _on_theme),
                              (units.unitsChanged, _on_units)):
                try:
                    sig.disconnect(slot)
                except (RuntimeError, TypeError):
                    _itk_log.debug("Settings slot already disconnected")

        self.destroyed.connect(_disconnect)
        self._apply_theme()
        self.show_page(PAGE_APPEARANCE)

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("settingsSidebar")
        side.setFixedWidth(214)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(12, 22, 12, 14)
        lay.setSpacing(2)
        lay.addWidget(_label("Settings", "settingsSidebarTitle"))
        lay.addSpacing(14)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons = {}
        for key, text, icon in _PAGES:
            btn = QPushButton(text)
            btn.setObjectName("settingsNav")
            btn.setCheckable(True)
            btn.setFixedHeight(34)
            btn.setIconSize(QSize(15, 15))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("iconName", icon)
            btn.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self._nav_group.addButton(btn)
            self._nav_buttons[key] = btn
            lay.addWidget(btn)
        lay.addStretch(1)
        try:
            from utils.app_version import __version__
            lay.addWidget(_label(f"IsotopeTrack {__version__}", "settingsVersion"))
        except ImportError:
            _itk_log.debug("App version unavailable")
        return side

    def _add_page(self, key, builder) -> None:
        """Build a page and put it into a frame that scrolls."""
        page = builder()
        page.finish()
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        self._page_index[key] = self._stack.addWidget(scroll)

    def show_claude(self, shown: bool) -> None:
        """Show or hide the page of the link with Claude Desktop, see :mod:`ui.claude_entry`."""
        if shown and self._claude_page is None:
            self._add_page(PAGE_CLAUDE, self._build_claude)
        elif shown:
            self._claude_page.tell()
        self._nav_buttons[PAGE_CLAUDE].setVisible(shown)
        if not shown and self._stack.currentIndex() == self._page_index.get(PAGE_CLAUDE):
            self.show_page(PAGE_APPEARANCE)

    def show_page(self, key: str) -> None:
        """Show the page named *key* (one of the ``PAGE_*`` constants)."""
        if key not in self._page_index:
            return
        self._stack.setCurrentIndex(self._page_index[key])
        self._nav_buttons[key].setChecked(True)
        self.pageChanged.emit(key)

    def _build_appearance(self) -> _Page:
        page = _Page("Appearance", "Choose how IsotopeTrack looks. "
                     "The choice applies to every open window.")
        card = page.section("Theme")
        holder = QWidget()
        holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        grid = QGridLayout(holder)
        grid.setContentsMargins(16, 16, 16, 14)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        self._theme_group = QButtonGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_cards = {}
        for col, (mode, text) in enumerate(
                (("light", "Light"), ("dark", "Dark"), ("system", "Match system"))):
            tile = ThemeCard(mode)
            tile.clicked.connect(lambda _=False, m=mode: self._choose_theme(m))
            self._theme_group.addButton(tile)
            self._theme_cards[mode] = tile
            grid.addWidget(tile, 0, col, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(_label(text, "settingsThemeLabel"), 1, col,
                           Qt.AlignmentFlag.AlignHCenter)
        grid.setColumnStretch(3, 1)
        card.add_widget(holder)
        return page

    def _choose_theme(self, mode: str) -> None:
        if mode == "system":
            theme.set_follow_system(True)
        else:
            theme.set_theme(mode)
        self._sync_theme_cards()

    def _sync_theme_cards(self) -> None:
        mode = "system" if theme.follow_system else ("dark" if theme.is_dark else "light")
        self._theme_cards[mode].setChecked(True)
        for c in self._theme_cards.values():
            c.update()

    def _build_units(self) -> _Page:
        page = _Page("Units & Format",
                     "Used in the whole app: tables, figures, Insights, clusters, "
                     "AI, calibrations and exported files. Data is still computed and "
                     "saved in fg, fmol, nm and ppb, so only what you see changes.")
        card = page.section("Units")
        self._unit_combos = {}
        self._unit_decimals = {}
        for key, title, hint, choices in (
            ("mass", "Mass", "Particle mass", MASS_UNITS),
            ("moles", "Moles", "Amount of substance per particle", MOLES_UNITS),
            ("diameter", "Diameter", "Equivalent spherical diameter", DIAMETER_UNITS),
            ("concentration", "Mass concentration", "Dissolved and particle concentrations",
             CONCENTRATION_UNITS),
        ):
            combo = QComboBox()
            combo.addItems(list(choices.keys()))
            combo.setFixedWidth(104)
            combo.currentIndexChanged.connect(self._schedule_units)
            self._unit_combos[key] = combo
            card.add_row(title, hint, combo, self._decimals_field(key))

        card = page.section("Number format")
        self._format_combo = QComboBox()
        self._format_combo.addItem("Decimal  (0.00012)", "decimal")
        self._format_combo.addItem("Scientific  (1.2e-4)", "scientific")
        self._format_combo.setFixedWidth(232)
        self._format_combo.currentIndexChanged.connect(self._schedule_units)
        card.add_row("Notation", "How amounts are written. Numbers of particles, times, ratios and "
                     "percentages stay as they are", self._format_combo)
        card.add_row("Counts", "Counts, and particles per mL", self._decimals_field("counts"))

        card = page.section("Preview")
        prev = QWidget()
        prev.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        pgrid = QGridLayout(prev)
        pgrid.setContentsMargins(16, 12, 16, 12)
        pgrid.setHorizontalSpacing(24)
        pgrid.setVerticalSpacing(6)
        self._preview_values = {}
        for r, (key, title) in enumerate((("mass", "Mass"), ("moles", "Moles"),
                                          ("diameter", "Diameter"),
                                          ("concentration", "Concentration"),
                                          ("counts", "Counts"))):
            pgrid.addWidget(_label(title, "settingsPreviewName"), r, 0)
            val = _label("", "settingsPreviewValue")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            pgrid.addWidget(val, r, 1)
            self._preview_values[key] = val
        pgrid.setColumnStretch(1, 1)
        card.add_widget(prev)

        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        reset = QPushButton("Reset to defaults")
        reset.setObjectName("settingsSecondary")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda: self._load_units(ExportUnits(), commit=True))
        reset_row.addWidget(reset)
        page.body.addLayout(reset_row)

        self._load_units(units.current)
        return page

    def _chosen_units(self) -> ExportUnits:
        return ExportUnits(
            mass_unit=self._unit_combos["mass"].currentText(),
            moles_unit=self._unit_combos["moles"].currentText(),
            diameter_unit=self._unit_combos["diameter"].currentText(),
            concentration_unit=self._unit_combos["concentration"].currentText(),
            number_format=self._format_combo.currentData(),
            **{f"{kind}_decimals": None if spin.value() < 0 else spin.value()
               for kind, spin in self._unit_decimals.items()},
        )

    def _decimals_field(self, kind):
        """The field for the decimals of a kind of number. Its lowest value leaves them to the app."""
        spin = QSpinBox()
        spin.setRange(-1, 12)
        spin.setSpecialValueText("Automatic")
        spin.setSuffix(" decimals")
        spin.setFixedWidth(116)
        spin.setToolTip("Automatic: as many digits as each table and figure needs")
        spin.valueChanged.connect(self._schedule_units)
        self._unit_decimals[kind] = spin
        return spin

    def _load_units(self, u: ExportUnits, commit: bool = False) -> None:
        widgets = (list(self._unit_combos.values()) + list(self._unit_decimals.values())
                   + [self._format_combo])
        for w in widgets:
            w.blockSignals(True)
        self._unit_combos["mass"].setCurrentText(u.mass_unit)
        self._unit_combos["moles"].setCurrentText(u.moles_unit)
        self._unit_combos["diameter"].setCurrentText(u.diameter_unit)
        self._unit_combos["concentration"].setCurrentText(u.concentration_unit)
        for kind, spin in self._unit_decimals.items():
            spin.setValue(-1 if u.decimals(kind) is None else u.decimals(kind))
        self._format_combo.setCurrentIndex(0 if u.number_format == "decimal" else 1)
        for w in widgets:
            w.blockSignals(False)
        self._update_preview()
        if commit:
            self._commit_units()

    def _schedule_units(self, *_):
        self._update_preview()
        self._units_timer.start()

    def _update_preview(self) -> None:
        u = self._chosen_units()
        for kind, value in (("mass", 1234.5), ("moles", 0.678), ("diameter", 45.67),
                            ("concentration", 1.234), ("counts", 1234.5)):
            self._preview_values[kind].setText(
                f"{format(u.convert(value, kind), u.form(kind, '.6g'))} {u.unit(kind)}".strip())

    def _commit_units(self) -> None:
        self._units_timer.stop()
        units.set(self._chosen_units())

    def _build_autosave(self) -> _Page:
        page = _Page("Auto Save", "Save a recovery copy of your project in the "
                     "background, so a crash never costs you your work.")
        settings = QSettings(_SETTINGS_ORG, _SETTINGS_ORG)
        enabled = settings.value("autosave/enabled", False, type=bool)
        try:
            interval_ms = int(settings.value("autosave/interval_ms", 120_000))
        except (TypeError, ValueError):
            interval_ms = 120_000

        card = page.section()
        self._autosave_toggle = ToggleSwitch()
        self._autosave_toggle.setChecked(enabled)
        self._autosave_toggle.toggled.connect(self._on_autosave_toggled)
        card.add_row("Save automatically", "Keep a recovery copy of every open project",
                     self._autosave_toggle)

        self._hours_spin = QSpinBox()
        self._hours_spin.setRange(0, 23)
        self._hours_spin.setSuffix(" h")
        self._hours_spin.setFixedWidth(76)
        self._minutes_spin = QSpinBox()
        self._minutes_spin.setRange(0, 59)
        self._minutes_spin.setSuffix(" min")
        self._minutes_spin.setFixedWidth(86)
        total = max(interval_ms, _MIN_AUTOSAVE_MS) // 1000
        self._hours_spin.setValue(total // 3600)
        self._minutes_spin.setValue((total % 3600) // 60)
        self._hours_spin.valueChanged.connect(lambda *_: self._autosave_timer.start())
        self._minutes_spin.valueChanged.connect(lambda *_: self._autosave_timer.start())
        self._interval_row = card.add_row(
            "Save every", "At least 30 seconds. 0 h 0 min saves every 30 s.",
            self._hours_spin, self._minutes_spin)
        self._interval_row.setEnabled(enabled)
        return page

    def _on_autosave_toggled(self, enabled: bool) -> None:
        self._interval_row.setEnabled(enabled)
        self._commit_autosave()

    def _commit_autosave(self) -> None:
        self._autosave_timer.stop()
        enabled = self._autosave_toggle.isChecked()
        interval_ms = max(_MIN_AUTOSAVE_MS, (self._hours_spin.value() * 3600
                                             + self._minutes_spin.value() * 60) * 1000)
        applied = False
        for w in _main_windows():
            autosave = getattr(w, "_autosave", None)
            if autosave is None:
                continue
            try:
                autosave.reconfigure(enabled, interval_ms)
                applied = True
            except RuntimeError:
                _itk_log.debug("Window closed before auto save could update")
        if not applied:
            settings = QSettings(_SETTINGS_ORG, _SETTINGS_ORG)
            settings.setValue("autosave/enabled", enabled)
            settings.setValue("autosave/interval_ms", interval_ms)

    def _build_updates(self) -> _Page:
        from tools.crash_reporting import reports_enabled, set_reports_enabled
        from tools.update_checker import auto_check_enabled, set_auto_check_enabled

        page = _Page("Updates & Privacy", "Control what IsotopeTrack checks and sends.")
        card = page.section("Updates")
        self._update_toggle = ToggleSwitch()
        self._update_toggle.setChecked(auto_check_enabled())
        self._update_toggle.toggled.connect(set_auto_check_enabled)
        card.add_row("Check for updates on startup",
                     "Turn off to stay on a version you have validated a method with",
                     self._update_toggle)
        check = QPushButton("Check now")
        check.setObjectName("settingsSecondary")
        check.setCursor(Qt.CursorShape.PointingHandCursor)
        check.setAutoDefault(False)
        check.clicked.connect(self._check_updates_now)
        card.add_row("Check for updates", "Look for a newer version right away", check)

        card = page.section("Privacy")
        self._crash_toggle = ToggleSwitch()
        self._crash_toggle.setChecked(reports_enabled())
        self._crash_toggle.toggled.connect(set_reports_enabled)
        card.add_row("Send anonymous crash reports",
                     "Only the error and the app and system versions are sent. "
                     "No names, file paths, samples or data.",
                     self._crash_toggle)
        return page

    def _build_claude(self) -> _Page:
        from ui.dialogs.claude_page import ClaudePage
        page = _Page("Claude Desktop", "Ask in Claude Desktop about the particles that are open in IsotopeTrack. "
                     "The analysis runs on this computer. Dev new.")
        self._claude_page = ClaudePage(page, self)
        return page

    def _check_updates_now(self) -> None:
        owner = self.parent()
        windows = [owner] if owner is not None else _main_windows()
        for w in windows:
            checker = getattr(w, "_update_checker", None)
            if checker is not None:
                checker.check(silent=False)
                return

    def refresh(self) -> None:
        """Reload every control from the saved settings."""
        from tools.crash_reporting import reports_enabled
        from tools.update_checker import auto_check_enabled
        for toggle, value in ((self._update_toggle, auto_check_enabled()),
                              (self._crash_toggle, reports_enabled())):
            toggle.blockSignals(True)
            toggle.setChecked(value)
            toggle.blockSignals(False)
        self._load_units(units.current)
        if self._claude_page is not None:
            self._claude_page.tell()
        self._sync_theme_cards()

    def _apply_theme(self) -> None:
        p = theme.palette
        self.setStyleSheet(_settings_qss(p))
        for btn in self._nav_buttons.values():
            btn.setIcon(qta.icon(btn.property("iconName"),
                                 color=p.text_secondary, color_active=p.text_primary))
        if self._claude_page is not None:
            self._claude_page.tell()
        self._sync_theme_cards()
        for w in self.findChildren(ToggleSwitch):
            w.update()


def open_settings(parent=None, page: str | None = None) -> SettingsWindow:
    """Show the Settings window, creating it if needed, and bring it to front.

    Args:
        parent: Window that owns Settings; it closes with this window.
        page: Optional ``PAGE_*`` key of the page to show.

    Returns:
        SettingsWindow: The one open Settings window.
    """
    app = QApplication.instance()
    win = getattr(app, "_settings_window", None)
    alive = False
    if win is not None:
        try:
            from shiboken6 import isValid
            alive = isValid(win)
        except ImportError:
            alive = True
    if not alive:
        win = SettingsWindow(parent)
        app._settings_window = win
    else:
        win.refresh()
    if page:
        win.show_page(page)
    win.show()
    win.raise_()
    win.activateWindow()
    return win
