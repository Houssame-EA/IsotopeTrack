"""File information display dialogs and menus for viewing method and run information."""
from dataclasses import dataclass
from PySide6.QtWidgets import (
    QMenu, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QWidget, QFrame
)
from PySide6.QtCore import Qt
import numpy as np

from loading.vitesse_loading import run_attenuation
from tools.theme import theme
from results.shared_plot_utils import release_window
import logging
_itk_log = logging.getLogger("IsotopeTrack.tools.info_file")

@dataclass(frozen=True)
class InfoPalette:
    """Colour tokens used by the file-info dialog and its sub-widgets.
    All fields are hex strings.
    """
    bg: str
    surface: str
    border: str
    header_bg: str
    header_divider: str
    header_text: str
    header_subtle: str
    summary_text: str
    accent: str
    text: str
    row_alt: str
    divider: str
    enabled: str
    disabled: str
    scroll_track: str
    scroll_handle: str
    scroll_handle_hover: str
    btn_hover: str
    btn_pressed: str


def info_palette() -> InfoPalette:
    """Build the card-UI palette from the current global theme.

    Keeps the distinctive "dark navy header + light body" identity in
    light mode, and switches to an all-dark variant that still separates
    the header from the body via contrasting brightness.
    """
    p = theme.palette
    if p.name == "dark":
        return InfoPalette(
            bg             = p.bg_primary,
            surface        = p.bg_secondary,
            border         = p.border,
            header_bg      = "#0d1521",
            header_divider = "#1a2839",
            header_text    = "#f9fafb",
            header_subtle  = "#7a99b8",
            summary_text   = "#f9fafb",
            accent         = p.accent_hover,
            text           = p.text_primary,
            row_alt        = p.bg_tertiary,
            divider        = p.border_subtle,
            enabled        = "#4ade80",
            disabled       = "#f87171",
            scroll_track   = p.bg_tertiary,
            scroll_handle  = p.border,
            scroll_handle_hover = p.text_muted,
            btn_hover      = p.accent_hover,
            btn_pressed    = p.accent_pressed,
        )
    return InfoPalette(
        bg             = "#f4f5f7",
        surface        = "#f6f8fb",
        border         = "#dde1e7",
        header_bg      = "#1c2b3a",
        header_divider = "#253649",
        header_text    = "#f9fafb",
        header_subtle  = "#7a99b8",
        summary_text   = "#485c71",
        accent         = "#2563eb",
        text           = "#111827",
        row_alt        = "#f9fafb",
        divider        = "#e5e7eb",
        enabled        = "#16a34a",
        disabled       = "#dc2626",
        scroll_track   = "#e5e7eb",
        scroll_handle  = "#9ca3af",
        scroll_handle_hover = "#6b7280",
        btn_hover      = "#1d4ed8",
        btn_pressed    = "#1e40af",
    )


# ── Reusable components ───────────────────────────────────────────────────────

class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.HLine)
        self.setFixedHeight(1)
        ip = info_palette()
        self.setStyleSheet(f"background: {ip.divider}; border: none;")


class SectionHeader(QWidget):
    """Compact section title with accent bar on the left."""
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        ip = info_palette()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(10)

        bar = QFrame()
        bar.setFixedSize(3, 16)
        bar.setStyleSheet(f"background: {ip.accent}; border-radius: 2px;")

        label = QLabel(title.upper())
        label.setStyleSheet(f"""
            color: {ip.accent};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.8px;
        """)

        layout.addWidget(bar)
        layout.addWidget(label)
        layout.addStretch()

        self.setStyleSheet(f"background: {ip.row_alt};")


class ParamRow(QWidget):
    """Single label/value row with optional unit."""
    def __init__(self, label, value, unit="", alternate=False, parent=None):
        super().__init__(parent)
        ip = info_palette()

        bg = ip.row_alt if alternate else ip.surface
        self.setStyleSheet(f"background: {bg};")
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(8)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {ip.text}; font-size: 13px; background: transparent;")

        val = QLabel(str(value))
        val.setStyleSheet(f"color: {ip.text}; font-size: 13px; font-weight: 600; background: transparent;")
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        layout.addWidget(lbl, 1)
        layout.addWidget(val)

        if unit:
            u = QLabel(unit)
            u.setStyleSheet(f"color: {ip.text}; font-size: 12px; background: transparent; min-width: 28px;")
            layout.addWidget(u)

        layout.addStretch(0)


class StatusRow(QWidget):
    """Label/value row where value is coloured by enabled/disabled state."""
    def __init__(self, label, enabled, alternate=False, parent=None):
        super().__init__(parent)
        ip = info_palette()
        bg = ip.row_alt if alternate else ip.surface
        self.setStyleSheet(f"background: {bg};")
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 0, 18, 0)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {ip.text}; font-size: 13px; background: transparent;")

        dot = QLabel("●")
        color = ip.enabled if enabled else ip.disabled
        dot.setStyleSheet(f"color: {color}; font-size: 10px; background: transparent;")

        val = QLabel("Enabled" if enabled else "Disabled")
        val.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: 600; background: transparent;")

        layout.addWidget(lbl, 1)
        layout.addWidget(dot)
        layout.addWidget(val)


class Card(QWidget):
    """White card with border and title, containing stacked rows."""
    def __init__(self, title, parent=None):
        super().__init__(parent)
        ip = info_palette()
        self.setStyleSheet(f"""
            Card {{
                background: {ip.surface};
                border: 1px solid {ip.border};
                border-radius: 8px;
            }}
        """)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        header = SectionHeader(title)
        self._layout.addWidget(header)
        self._row_count = 0

    def add_row(self, label, value, unit=""):
        alternate = (self._row_count % 2 == 1)
        row = ParamRow(label, value, unit, alternate)
        self._layout.addWidget(row)
        self._row_count += 1

    def add_status_row(self, label, enabled):
        alternate = (self._row_count % 2 == 1)
        row = StatusRow(label, enabled, alternate)
        self._layout.addWidget(row)
        self._row_count += 1

    def add_divider(self, sub_title):
        """Add a visual sub-group divider with a label."""
        ip = info_palette()
        spacer = QWidget()
        spacer.setFixedHeight(1)
        spacer.setStyleSheet(f"background: {ip.divider};")
        self._layout.addWidget(spacer)

        sub = QLabel(sub_title)
        sub.setContentsMargins(18, 8, 18, 4)
        sub.setStyleSheet(f"""
            color: {ip.text};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.5px;
            text-transform: uppercase;
            background: {ip.surface};
        """)
        self._layout.addWidget(sub)
        self._row_count = 0


class CollapsibleCard(Card):
    """Card whose rows are hidden until its header is clicked."""
    def __init__(self, title, parent=None):
        super().__init__(f"{title}  ▸", parent)
        self._title = title
        header = self._layout.itemAt(0).widget()
        header.setCursor(Qt.PointingHandCursor)
        header.setToolTip("Click to show or hide")
        header.mousePressEvent = lambda _event: self.toggle()
        self._header_label = next(
            (w for w in header.findChildren(QLabel) if w.text().strip()), None)
        self._body = QWidget()
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self._layout.addWidget(self._body)
        self._layout = body_layout
        self._body.setVisible(False)

    def toggle(self):
        """Show or hide the rows."""
        visible = not self._body.isVisible()
        self._body.setVisible(visible)
        if self._header_label is not None:
            arrow = "▾" if visible else "▸"
            self._header_label.setText(f"{self._title}  {arrow}".upper())


def _fmt_value(value):
    """Format a tuning value for display.

    Args:
        value: Register value.

    Returns:
        str: Text with at most 3 significant decimals; tiny values show as 0.
    """
    if not isinstance(value, (int, float)):
        return str(value)
    if abs(value) < 1e-9:
        return "0"
    if abs(value - round(value)) < 1e-6:
        return f"{value:.0f}"
    if abs(value) >= 100:
        return f"{value:.1f}"
    return f"{value:.3g}" if abs(value) < 1 else f"{value:.2f}"


METHOD_SECTIONS = (
    ("Hexapole", "HexapoleConfig", (
        ("Cell Entrance", "CellEntranceVoltage", "V"),
        ("Entrance Aperture", "EntranceApertureVoltage", "V"),
        ("Exit Aperture", "ExitApertureVoltage", "V"),
        ("Cell Exit", "CellExitVoltage", "V"),
        ("RF Reference", "RfReference", ""))),
    ("Quadrupole", "QuadrupoleConfig", (
        ("Bias Voltage", "BiasVoltage", "V"),
        ("RF Reference", "RfReference", ""),
        ("DC Reference", "DcReference", ""))),
    ("Autoblanking", "AutoBlankingConfig", (
        ("Blanker", "BlankerToUse", ""),
        ("Combine Threshold", "CombineThreshold", ""),
        ("Filter Threshold", "FilterThreshold", ""),
        ("Min Blanking Width", "MinBlankingWidth", ""))),
)
"""Settings of a Nu method shown in its card: title, name in the method file,
and ``(label, key, unit)`` of each row."""


def _mass_range_text(limits):
    """Mass range of a method, such as ``'20.0 – 239.0'``.

    Args:
        limits (dict): Holds ``StartMass`` and ``EndMass``.

    Returns:
        str: Text, empty when one of them is missing.
    """
    low, high = limits.get("StartMass"), limits.get("EndMass")
    return "" if low is None or high is None else f"{low:.1f} – {high:.1f}"


def attenuation_text(run_info):
    """The attenuation of a run as shown to the user.

    Args:
        run_info (dict | None): Content of ``run.info``.

    Returns:
        str: Such as ``"×1"``, or ``"×1 / ×35"`` when the segments differ;
        empty when the run does not say.
    """
    values = run_attenuation(run_info)
    if len(set(values)) == 1:
        values = values[:1]
    return " / ".join(f"×{v:g}" for v in values)


class SummaryBar(QWidget):
    """Dark top bar showing key stats at a glance."""
    def __init__(self, stats, parent=None):
        super().__init__(parent)
        self.setFixedHeight(80)
        ip = info_palette()
        self.setStyleSheet(f"""
            SummaryBar {{
                background: {ip.header_bg};
                border-bottom: 1px solid {ip.header_divider};
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(32, 0, 32, 0)
        layout.setSpacing(0)

        for i, (label, value, unit) in enumerate(stats):
            if i > 0:
                div = QFrame()
                div.setFixedSize(1, 36)
                div.setStyleSheet(f"background: {ip.header_divider};")
                layout.addWidget(div)

            item = QWidget()
            item.setStyleSheet("background: transparent;")
            item_l = QVBoxLayout(item)
            item_l.setContentsMargins(24, 0, 24, 0)
            item_l.setSpacing(2)
            item_l.setAlignment(Qt.AlignCenter)

            val_row = QHBoxLayout()
            val_row.setSpacing(4)
            val_row.setAlignment(Qt.AlignCenter)

            v = QLabel(str(value))
            v.setStyleSheet(
                f"color: {ip.summary_text}; font-size: 20px; font-weight: 700; "
                f"background: transparent;"
            )
            val_row.addWidget(v)

            if unit:
                u = QLabel(unit)
                u.setStyleSheet(
                    f"color: {ip.summary_text}; font-size: 13px; "
                    f"background: transparent; padding-top: 5px;"
                )
                val_row.addWidget(u)

            l = QLabel(label)
            l.setStyleSheet(
                f"color: {ip.header_subtle}; font-size: 10px; "
                f"letter-spacing: 0.6px; background: transparent;"
            )
            l.setAlignment(Qt.AlignCenter)

            item_l.addLayout(val_row)
            item_l.addWidget(l)

            layout.addWidget(item, 1)


def _fmt_analysis_date(info):
    """Date and time of the analysis as one string, or '' when unknown.

    Args:
        info (dict | str | None): Entry of ``sample_analysis_dates``
            (``date``, ``time``, ``raw``) or a plain date string.

    Returns:
        str: Text such as ``2026-11-20  14:32:05``.
    """
    if not info:
        return ""
    if isinstance(info, str):
        return "" if info == "Unknown" else info
    date = str(info.get("date") or "").strip()
    time = str(info.get("time") or "").strip()
    if not date or date == "Unknown":
        return ""
    return f"{date}  {time}" if time else date


# ── Dialog ────────────────────────────────────────────────────────────────────

class FileInfoDialog(QDialog):
    """Dialog for displaying detailed file information."""

    def __init__(self, sample_name, run_info, method_info, time_array, masses, parent=None,
                 tuning_info=None, blanking=None, analysis_date=None):
        super().__init__(parent)
        self.sample_name = sample_name
        self.analysis_date = analysis_date
        self.blanking = blanking
        self.run_info = run_info
        self.method_info = method_info
        self.tuning_info = tuning_info
        self.time_array = time_array
        self.masses = masses

        self.setWindowTitle(f"Method Information — {sample_name}")
        self.setMinimumSize(780, 680)
        self.resize(820, 720)
        self.setup_ui()
        theme.themeChanged.connect(self._rebuild)
        self.finished.connect(self._disconnect_theme)

    def _disconnect_theme(self, *_):
        """Stop following theme changes once the dialog is closed, while the
        dialog still exists, so the theme never calls into a deleted window.
        """
        try:
            theme.themeChanged.disconnect(self._rebuild)
        except (RuntimeError, TypeError):
            pass

    def _rebuild(self, *_):
        """Re-create the entire UI so every sub-widget picks up the new
        palette.  Called on theme toggle.
        """
        old_layout = self.layout()
        if old_layout is not None:
            QWidget().setLayout(old_layout)
        self.setup_ui()

    def setup_ui(self):
        ip = info_palette()
        self.setStyleSheet(f"""
            QDialog {{
                background: {ip.bg};
            }}
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                border: none;
                background: {ip.scroll_track};
                width: 7px;
                border-radius: 4px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical {{
                background: {ip.scroll_handle};
                border-radius: 4px;
                min-height: 20px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {ip.scroll_handle_hover};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QPushButton {{
                background: {ip.accent};
                color: white;
                border: none;
                padding: 7px 20px;
                border-radius: 5px;
                font-size: 13px;
                font-weight: 500;
            }}
            QPushButton:hover {{ background: {ip.btn_hover}; }}
            QPushButton:pressed {{ background: {ip.btn_pressed}; }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        title_bar = QWidget()
        title_bar.setObjectName("infoTitleBar")
        title_bar.setFixedHeight(60)
        title_bar.setStyleSheet(f"""
            QWidget#infoTitleBar {{
                background: {ip.header_bg};
                border-bottom: 1px solid {ip.header_divider};
            }}
        """)
        tb_layout = QHBoxLayout(title_bar)
        tb_layout.setContentsMargins(24, 0, 24, 0)

        title_lbl = QLabel("Method & Acquisition Information")
        title_lbl.setStyleSheet(
            f"color: {ip.header_text}; font-size: 15px; font-weight: 600; "
            f"background: transparent;"
        )

        sample_lbl = QLabel(self.sample_name)
        sample_lbl.setStyleSheet(
            f"color: {ip.header_subtle}; font-size: 13px; background: transparent;"
        )
        sample_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        sample_box = QVBoxLayout()
        sample_box.setSpacing(1)
        sample_box.setAlignment(Qt.AlignVCenter)
        sample_box.addWidget(sample_lbl)
        date_text = _fmt_analysis_date(self.analysis_date)
        if date_text:
            date_lbl = QLabel(f"Analysed {date_text}")
            date_lbl.setStyleSheet(
                f"color: {ip.header_text}; font-size: 12px; font-weight: 500; "
                f"background: transparent;"
            )
            date_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            sample_box.addWidget(date_lbl)

        tb_layout.addWidget(title_lbl)
        tb_layout.addStretch()
        tb_layout.addLayout(sample_box)
        root.addWidget(title_bar)

        self._summary_placeholder = None

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")

        self._content = QWidget()
        self._content.setStyleSheet(f"background: {ip.bg};")
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(20, 20, 20, 20)
        self._content_layout.setSpacing(12)
        self._content_layout.addStretch()

        scroll.setWidget(self._content)
        root.addWidget(scroll, 1)

        self._build_content()

    def _insert_card(self, card):
        """Insert card before the trailing stretch."""
        count = self._content_layout.count()
        self._content_layout.insertWidget(count - 1, card)

    def _build_content(self):
        from tools.info_tofwerk import build_tofwerk_cards, is_tofwerk_run
        ip = info_palette()
        if not self.run_info:
            msg = QLabel("No run information was stored with this sample.")
            msg.setAlignment(Qt.AlignCenter)
            msg.setStyleSheet(f"color: {ip.text}; font-size: 14px; padding: 60px;")
            self._insert_card(msg)
            return

        try:
            if is_tofwerk_run(self.run_info):
                build_tofwerk_cards(self)
                return

            seg       = self.run_info["SegmentInfo"][0]
            acqtime   = seg["AcquisitionPeriodNs"] * 1e-9
            accum     = self.run_info["NumAccumulations1"] * self.run_info["NumAccumulations2"]
            dwell     = acqtime * accum
            n_points  = len(self.time_array) if self.time_array is not None else 0
            total_s   = float(self.time_array[-1] - self.time_array[0]) if n_points > 1 else 0

            attenuation = attenuation_text(self.run_info)
            stats = [
                ("Data Points",    f"{n_points:,}",         ""),
                ("Duration",       f"{total_s/60:.1f}",     "min"),
                ("Dwell Time",     f"{dwell*1000:.3f}",     "ms"),
                ("Sampling Rate",  f"{1/dwell:.1f}",        "Hz"),
            ]
            if attenuation:
                stats.append(("Attenuation", attenuation, ""))
            self.layout().insertWidget(2, SummaryBar(stats))

            acq_card = Card("Acquisition Parameters")
            acq_card.add_row("Dwell Time",        f"{dwell*1000:.3f}", "ms")
            acq_card.add_row("Total Duration",    f"{total_s:.2f} s  /  {total_s/60:.1f} min")
            acq_card.add_row("Data Points",       f"{n_points:,}")
            acq_card.add_row("Sampling Rate",     f"{1/dwell:.1f}", "Hz")
            if attenuation:
                acq_card.add_row("Ion Beam Attenuation", attenuation)
            self._insert_card(acq_card)

            if self.masses is not None and len(self.masses) > 0:
                mass_card = Card("Mass Analysis")
                mass_card.add_row("Mass Range",    f"{min(self.masses):.3f} – {max(self.masses):.3f}", "amu")
                mass_card.add_row("Mass Points",   f"{len(self.masses)}")
                mass_card.add_row("Range / Points",f"{(max(self.masses)-min(self.masses))/len(self.masses):.4f}", "amu/point")
                mass_card.add_row("Median Step",   f"{np.median(np.diff(self.masses)):.4f}", "amu")
                self._insert_card(mass_card)

            self._build_blanking_card()
            self._build_run_info_card()

            if (self.method_info or {}).get("Segments"):
                self._build_method_card(self.method_info["Segments"][0])
            if self.tuning_info:
                self._build_tuning_cards()

        except Exception as e:
            _itk_log.exception("Handled exception in _build_content")
            err = QLabel(f"Error loading information:\n{e}")
            err.setAlignment(Qt.AlignCenter)
            err.setStyleSheet(f"color: {ip.disabled}; font-size: 13px; padding: 40px;")
            err.setWordWrap(True)
            self._insert_card(err)

    def _build_method_card(self, segment):
        """What the method asked for, in a card that opens with a click.

        A setting that the method file does not have gets no row.

        Args:
            segment (dict): First segment of the method.
        """
        card = CollapsibleCard("Method Configuration")

        card.add_divider("Data Acquisition")
        mass_range = _mass_range_text(segment)
        if mass_range:
            card.add_row("Mass Range", mass_range, "amu")
        count, period = segment.get("AcquisitionCount"), segment.get("AcquisitionPeriod")
        tick = self.method_info.get("InstrumentTickFrequencyNs")
        if count is not None:
            card.add_row("Acquisition Count", f"{count:,}")
        if period and tick:
            card.add_row("Acquisition Period", f"{period * tick / 1000:.2f}", "µs")
            card.add_row("Clock Tick", f"{tick}", "ns")

        for title, name, rows in METHOD_SECTIONS:
            settings = segment.get(name) or {}
            if any(key in settings for _label, key, _unit in rows):
                card.add_divider(title)
            if "IsEnabled" in settings:
                card.add_status_row("Status", settings["IsEnabled"])
            for label, key, unit in rows:
                if key in settings:
                    value = settings[key]
                    card.add_row(label, f"{value:.1f}" if isinstance(value, float) else f"{value}", unit)

        skipped = [text for text in map(_mass_range_text, segment.get("SkipMassRanges") or []) if text]
        if skipped:
            card.add_divider("Skip Mass Ranges")
            for i, text in enumerate(skipped, 1):
                card.add_row(f"Range {i}", text, "amu")

        self._insert_card(card)

    def _tuning_row(self, card, label, keys, unit=""):
        """Add one tuning row, joining several registers with ' / '.

        Rows whose registers are all missing are skipped.

        Args:
            card (Card): Card to add to.
            label (str): Row label.
            keys (list[str]): Register names.
            unit (str): Unit text.
        """
        values = [self.tuning_info.get(k) for k in keys]
        if all(v is None for v in values):
            return
        card.add_row(label, " / ".join("–" if v is None else _fmt_value(v) for v in values), unit)

    def _tuning_status(self, card, label, key):
        """Add an on/off row for one register, if present.

        Args:
            card (Card): Card to add to.
            label (str): Row label.
            key (str): Register name.
        """
        value = self.tuning_info.get(key)
        if value is not None:
            card.add_status_row(label, bool(value))

    def _build_tuning_cards(self):
        """Add the instrument tuning cards read from the run's Snapshot.tuning.

        The ``peltier`` registers are the cooling of the spray chamber. They
        hold the temperature that was set, a measured one is not in the file.
        """
        row, status = self._tuning_row, self._tuning_status
        flow = "mL/min"

        card = Card("Plasma & Gases")
        card.add_divider("Plasma")
        row(card, "RF power", ["plasma_rfpower"], "W")
        row(card, "RF forward", ["plasma_rfforward"], "W")
        card.add_divider("Gas flows")
        row(card, "Coolant gas", ["plasma_coolantflow"], flow)
        row(card, "Auxiliary gas", ["plasma_auxflow"], flow)
        row(card, "Nebulizer gas", ["plasma_nebflow"], flow)
        row(card, "Nebulizer flush", ["plasma_nebflowflush"], flow)
        row(card, "Additional gas", ["plasma_addflow"], flow)
        status(card, "Additional gas", "plasma_addenable")
        card.add_divider("Sample introduction")
        row(card, "Peristaltic pump speed", ["peripump_speed"])
        status(card, "Peristaltic pump", "peripump_enable")
        row(card, "Spray chamber temperature (set)", ["peltier_targettemp"], "°C")
        status(card, "Spray chamber cooling", "peltier_regulate")
        row(card, "Torch position X / Y / Z",
            ["torchstage_runposx", "torchstage_runposy", "torchstage_runposz"], "mm")
        self._insert_card(card)

        card = Card("Collision / Reaction Cell")
        card.add_divider("Cell gas")
        for n in range(1, 5):
            flow_value = self.tuning_info.get(f"cellgas_flow{n}")
            valve = self.tuning_info.get(f"cellgas_valve{n}")
            if (flow_value or 0) == 0 and not valve:
                continue
            row(card, f"Cell gas {n}", [f"cellgas_flow{n}"], flow)
            status(card, f"Valve {n}", f"cellgas_valve{n}")
        card.add_divider("Cell voltages")
        row(card, "Cell entrance", ["reactioncell_vcellentrance"], "V")
        row(card, "Cell exit", ["reactioncell_vcellexit"], "V")
        row(card, "Entrance aperture / offset", ["reactioncell_ventranceap", "reactioncell_ventranceoffset"], "V")
        row(card, "Exit aperture / offset", ["reactioncell_vexitap", "reactioncell_vexitoffset"], "V")
        row(card, "First / last segment", ["reactioncell_vfirstseg", "reactioncell_vlastseg"], "V")
        row(card, "RF set", ["reactioncell_vrfset"])
        self._insert_card(card)

        card = Card("Extraction")
        row(card, "Source acceleration", ["attenuator_vsrcaccel"], "V")
        row(card, "Extraction 1 / 2", ["frontendhv_vextraction1", "frontendhv_vextraction2"], "V")
        row(card, "Source focus", ["frontendhv_vsrcfocus"], "V")
        row(card, "Source focus (lens)", ["frontendhv_vsourcefocus"], "V")
        row(card, "Source deflection H / V", ["frontendhv_vsourceh", "frontendhv_vsourcev"], "V")
        row(card, "Source deflection + / −", ["frontendhv_vsrcdefpos", "frontendhv_vsrcdefneg"], "V")
        row(card, "Source deceleration", ["frontendhv_vsrcdecel"], "V")
        row(card, "Bias 1 / 2", ["frontendhv_vbias1", "frontendhv_vbias2"], "V")
        self._insert_card(card)

        card = Card("Quadrupole")
        row(card, "AC (RF amplitude)", ["quadrupole_vac"])
        row(card, "DC / Bias", ["quadrupole_vdc", "quadrupole_vbias"], "V")
        row(card, "Bypass focus", ["frontendhv_vquadbypassfocus"], "V")
        row(card, "Bypass deflection H / V", ["frontendhv_vquadbypassdefh", "frontendhv_vquadbypassdefv"], "V")
        self._insert_card(card)

        card = Card("Time-of-Flight")
        row(card, "Flight tube", ["backendhv_vtof"], "V")
        row(card, "Reflectron", ["backendhv_vreflectron"], "V")
        row(card, "Push / Pull", ["pushhub_vpush", "pushhub_vpull"], "V")
        row(card, "Push bias / Pull bias", ["pushhub_vpushbias", "pushhub_vpullbias"], "V")
        row(card, "Blanker 1 (a / b)", ["pushhub_vblanker1a", "pushhub_vblanker1b"], "V")
        row(card, "Blanker 2 (a / b)", ["pushhub_vblanker2a", "pushhub_vblanker2b"], "V")
        self._insert_card(card)

        card = Card("Detector")
        row(card, "Detector voltage", ["backendhv_vdetector"], "V")
        row(card, "Discriminator threshold", ["discriminator_vthreshold"], "V")
        if self.run_info and self.run_info.get("AverageSingleIonArea") is not None:
            card.add_row("Average single-ion area", _fmt_value(self.run_info["AverageSingleIonArea"]))
        self._insert_card(card)

        card = CollapsibleCard("Attenuator Lenses")
        row(card, "Energy", ["attenuator_venergy"], "V")
        row(card, "Entrance", ["attenuator_ventrance"], "V")
        row(card, "Extract", ["attenuator_vextract"], "V")
        row(card, "Focus", ["attenuator_vfocus"], "V")
        row(card, "Bias 3", ["attenuator_vbias3"], "V")
        used = attenuation_text(self.run_info)
        card.add_divider("Lenses at attenuation ×1 / ×35 / ×1000"
                         + (f"  —  this run: {used}" if used else ""))
        for n in range(3, 11):
            row(card, f"Lens {n}",
                [f"attenuator_vlens{n}a1", f"attenuator_vlens{n}a35", f"attenuator_vlens{n}a1000"], "V")
        self._insert_card(card)

    def _build_blanking_card(self):
        """Windows blanked by the method and periods closed by autoblanking."""
        if not self.blanking:
            return
        card = Card("Blanking")
        lo_lim = float(min(self.masses)) - 1 if self.masses is not None and len(self.masses) else 1.0
        hi_lim = float(max(self.masses)) + 1 if self.masses is not None and len(self.masses) else 300.0
        fixed = [w for w in self.blanking.get("fixed", []) if w[1] > lo_lim and w[0] < hi_lim and w[0] > 1]
        card.add_divider("Blanked by the method")
        if fixed:
            for i, (lo, hi) in enumerate(fixed, 1):
                card.add_row(f"Window {i}", f"{lo:.1f} – {hi:.1f}", "m/z")
        else:
            card.add_row("Windows", "None inside the mass range")

        card.add_divider("Autoblanking during the run")
        merged = {}
        for lo, hi, n in self.blanking.get("auto") or []:
            key = (round(lo, 1), round(hi, 1))
            merged[key] = merged.get(key, 0) + n
        total = self.blanking.get("total_acquisitions") or 0
        if merged:
            for (lo, hi), n in sorted(merged.items()):
                pct = f" ({100 * n / total:.1f} % of run)" if total else ""
                card.add_row(f"m/z {lo:.1f} – {hi:.1f}", f"{n:,} acquisitions{pct}")
        elif self.blanking.get("auto") is None:
            card.add_row("Events", "Not saved in this project")
        else:
            card.add_row("Events", "No autoblanking")
        self._insert_card(card)

    def _build_run_info_card(self):
        segs = self.run_info["SegmentInfo"]
        card = Card("Run Information")
        card.add_row("Segments",               f"{len(segs)}")
        card.add_row("Base Acquisition Period",f"{segs[0]['AcquisitionPeriodNs']/1000:.2f}", "µs")
        card.add_row("Accumulations 1",        f"{self.run_info['NumAccumulations1']}")
        card.add_row("Accumulations 2",        f"{self.run_info['NumAccumulations2']}")

        if len(segs) > 1:
            card.add_divider("Segment Detail")
            for s in segs:
                card.add_row(f"  Seg {s['Num']} — Trigger Delay",
                             f"{s['AcquisitionTriggerDelayNs']/1000:.2f}", "µs")
                card.add_row(f"  Seg {s['Num']} — Acq. Period",
                             f"{s['AcquisitionPeriodNs']/1000:.2f}", "µs")
                used = attenuation_text({"SegmentInfo": [s]})
                if used:
                    card.add_row(f"  Seg {s['Num']} — Attenuation", used)

        self._insert_card(card)


# ── Menu helper ───────────────────────────────────────────────────────────────

class FileInfoMenu:
    @staticmethod
    def create_menu(sample_name, run_info, method_info, time_array, masses, parent=None,
                    tuning_info=None, blanking=None, analysis_date=None):
        menu = QMenu(parent)
        action = menu.addAction("Show Method Information")
        action.triggered.connect(lambda: FileInfoMenu.show_file_info(
            sample_name, run_info, method_info, time_array, masses, parent, tuning_info, blanking,
            analysis_date
        ))
        return menu

    @staticmethod
    def show_file_info(sample_name, run_info, method_info, time_array, masses, parent=None,
                       tuning_info=None, blanking=None, analysis_date=None):
        dialog = FileInfoDialog(sample_name, run_info, method_info, time_array, masses, parent,
                                tuning_info=tuning_info, blanking=blanking,
                                analysis_date=analysis_date)
        dialog.exec()
        release_window(dialog)