"""Method Information cards of a TOFWERK sample.

Shows the settings read by :mod:`loading.tofwerk_tuning` with the same cards
as a Nu sample. A row or card is left out when the file does not have it.
"""
from __future__ import annotations

from datetime import datetime

import numpy as np

from loading.tofwerk_tuning import is_tofwerk_tuning, near_notch, notch_masses_text
from tools import info_file

PLASMA_GASES = (
    ("Plasma", (("RF power", "ICAP/Plasma Power"),)),
    ("Gas flows", (("Cool gas", "ICAP/Cool Flow"),
                   ("Auxiliary gas", "ICAP/Auxilliary Flow"),
                   ("Nebulizer gas", "ICAP/Nebulizer Flow"),
                   ("Additional gas 1", "ICAP/Additional Gas Flow 1"),
                   ("Additional gas 2", "ICAP/Additional Gas Flow 2"),
                   ("Additional gas 3", "ICAP/Additional Gas Flow 3"))),
    ("Sample introduction", (("Peristaltic pump speed", "ICAP/Peristaltic Pump Speed"),
                             ("Spray chamber temperature", "ICAP/Spray Chamber Temperature"),
                             ("Sampling depth", "ICAP/Sampling Depth"),
                             ("Torch horizontal position", "ICAP/Torch Horizontal Position"),
                             ("Torch vertical position", "ICAP/Torch Vertical Position"))),
)
"""Rows of the plasma card, by section: label and reading."""

ION_OPTICS = (
    ("", (("Extraction lens 2", "ICAP/Extraction Lens 2"),
          ("Deflection entry lens", "ICAP/Deflection Entry Lens"),
          ("Angular deflection", "ICAP/Angular Deflection"),
          ("Deflection exit lens", "ICAP/Deflection Exit Lens"),
          ("Focus lens", "ICAP/Focus Lens"),
          ("D1 lens", "ICAP/D1 Lens"),
          ("D2 lens", "ICAP/D2 Lens"),
          ("Quadrupole entry lens", "ICAP/Quad Entry Lens"))),
)
"""Rows of the extraction and lens card."""

CELL = (
    ("Cell gas", (("Cell gas 1", "ICAP/CCT1 Flow"), ("Cell gas 2", "ICAP/CCT2 Flow"))),
    ("Cell voltages", (("Focus lens", "ICAP/CCT Focus Lens"),
                       ("Entry lens", "ICAP/CCT Entry Lens"),
                       ("Bias", "ICAP/CCT Bias"),
                       ("Exit lens", "ICAP/CCT Exit Lens"),
                       ("Mass", "ICAP/CCT Mass"),
                       ("Mass offset", "ICAP/CCT Mass Offset"))),
)
"""Rows of the collision cell card."""

FLIGHT = (
    ("Pulser", (("TOF pulse", "TPS2/PULSERA_TOFPULSE"),
                ("Reference", "TPS2/PULSERA_REFERENCE"),
                ("TOF extractor 1", "TPS2/PULSERA_TOFEXTRACTOR1"),
                ("TOF extractor 2", "TPS2/PULSERA_TOFEXTRACTOR2"))),
    ("Flight tube", (("Lens", "TPS2/Lens"), ("Drift", "TPS2/Drift"),
                     ("RG", "TPS2/RG"), ("RB", "TPS2/RB"), ("A", "TPS2/A"),
                     ("HV positive", "TPS2/HV pos"), ("HV negative", "TPS2/HV neg"))),
)
"""Rows of the time-of-flight card."""

VACUUM = (
    ("", (("Interface pressure", "ICAP/Interface Pressure"),
          ("Analyzer pressure", "ICAP/Analyzer Pressure"),
          ("Turbo pump speed", "ICAP/Turbo Pump Speed"))),
)
"""Rows of the vacuum card."""

STABILITY = (("RF power", "ICAP/Plasma Power"), ("Nebulizer gas", "ICAP/Nebulizer Flow"),
             ("Auxiliary gas", "ICAP/Auxilliary Flow"), ("Cool gas", "ICAP/Cool Flow"),
             ("Spray chamber temperature", "ICAP/Spray Chamber Temperature"),
             ("Interface pressure", "ICAP/Interface Pressure"),
             ("Detector (MCP)", "TPS2/MCP"), ("Drift", "TPS2/Drift"))
"""Readings whose lowest and highest value during the run are shown."""

_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def is_tofwerk_run(run_info) -> bool:
    """Whether a sample's run information comes from a TOFWERK file."""
    return str((run_info or {}).get("DataFormat") or "") == "TOFWERK"


def value_text(value: float) -> str:
    """One value, with powers of ten for very small ones such as pressures.

    Args:
        value (float): The value.

    Returns:
        str: Text such as ``'1548.6'`` or ``'5.2 × 10⁻⁷'``.
    """
    if 0 < abs(value) < 1e-3:
        digits, power = f"{value:.1e}".split("e")
        return f"{digits} × 10{str(int(power)).translate(_SUPERSCRIPT)}"
    return info_file._fmt_value(value)


def range_text(low: float, high: float) -> str:
    """Lowest and highest value with the same number of decimals.

    Args:
        low (float): Lowest value.
        high (float): Highest value.

    Returns:
        str: Text such as ``'1.085 – 1.091'``.
    """
    size = max(abs(low), abs(high))
    decimals = 1 if size >= 100 else 2 if size >= 10 else 3
    return f"{low:.{decimals}f} – {high:.{decimals}f}"


def reading_text(entry: dict) -> str:
    """Setpoint and measured value as one text.

    Args:
        entry (dict): One reading of :func:`loading.tofwerk_tuning.read_tofwerk_tuning`.

    Returns:
        str: ``'1550 / 1548.6'``, or the only value there is.
    """
    return " / ".join(value_text(entry[k]) for k in ("set", "measured") if k in entry)


def notched_elements(masses, notches) -> tuple[list[str], list[str]]:
    """Elements that lose all or some of their isotopes to the notch filter.

    Args:
        masses (array-like | None): Masses measured in the sample.
        notches (list[float]): m/z of the notches.

    Returns:
        tuple[list[str], list[str]]: Symbols with every measured isotope near
        a notch, and symbols with only some of them, with their mass numbers.
    """
    from utils.interference_detection import default_elements
    whole, part = [], []
    measured = np.asarray(masses if masses is not None else [], dtype=float)
    if not measured.size:
        return whole, part
    for element in default_elements():
        isotopes = [i["mass"] if isinstance(i, dict) else i for i in element["isotopes"]]
        isotopes = [m for m in isotopes if np.min(np.abs(measured - m)) <= 0.5]
        lost = [m for m in isotopes if near_notch(m, notches)]
        if lost and len(lost) == len(isotopes):
            whole.append(element["symbol"])
        elif lost:
            part.append(f"{element['symbol']} ({', '.join(str(round(m)) for m in lost)})")
    return whole, part


class _Builder:
    """Adds the cards of one TOFWERK sample to the Method Information window."""

    def __init__(self, dialog):
        self.dialog = dialog
        self.tuning = dialog.tuning_info if is_tofwerk_tuning(dialog.tuning_info) else {}
        self.readings = self.tuning.get("readings") or {}
        self.shown = set()

    def build(self):
        """Add every card the file has something for."""
        self.acquisition()
        self.masses()
        if not self.tuning:
            card = info_file.Card("Instrument Settings")
            card.add_row("Settings", "Not available: the original .h5 file was not found")
            self.dialog._insert_card(card)
            return
        self.method()
        self.table("Plasma & Gases", PLASMA_GASES)
        self.notch_filter()
        self.table("Extraction & Lenses", ION_OPTICS)
        self.table("Collision / Reaction Cell", CELL)
        self.table("Time-of-Flight", FLIGHT)
        self.detector()
        self.single_ion()
        self.table("Vacuum", VACUUM)
        self.stability()
        self.everything_else()

    def insert(self, card):
        """Show a card, unless it has no rows."""
        if card._layout.count() > 1 or isinstance(card, info_file.CollapsibleCard):
            self.dialog._insert_card(card)

    def table(self, title, sections):
        """Card with one row per reading: setpoint / measured value.

        Args:
            title (str): Card title.
            sections (tuple): ``(section name, ((label, reading), ...))``.
        """
        rows = [(name, [(label, self.readings[key], key) for label, key in items if key in self.readings])
                for name, items in sections]
        if not any(items for _name, items in rows):
            return
        both = any("set" in e and "measured" in e for _n, items in rows for _l, e, _k in items)
        card = info_file.Card(f"{title} — set / measured" if both else title)
        for name, items in rows:
            if items and name:
                card.add_divider(name)
            for label, entry, key in items:
                card.add_row(label, reading_text(entry), entry["unit"])
                self.shown.add(key)
        self.insert(card)

    def acquisition(self):
        """Summary bar and acquisition card."""
        dialog = self.dialog
        dwell = float(dialog.run_info.get("DwellTime") or 0.0)
        n = len(dialog.time_array) if dialog.time_array is not None else 0
        total = float(dialog.time_array[-1] - dialog.time_array[0]) if n > 1 else 0.0
        rate = f"{1 / dwell:.1f}" if dwell > 0 else "–"
        dialog.layout().insertWidget(2, info_file.SummaryBar([
            ("Data Points", f"{n:,}", ""),
            ("Duration", f"{total / 60:.1f}", "min"),
            ("Dwell Time", f"{dwell * 1000:.3f}", "ms"),
            ("Sampling Rate", rate, "Hz"),
        ]))
        card = info_file.Card("Acquisition Parameters")
        if self.tuning.get("started") and not info_file._fmt_analysis_date(dialog.analysis_date):
            started = datetime.fromisoformat(self.tuning["started"])
            card.add_row("Analysed", started.strftime("%Y-%m-%d  %H:%M:%S"))
        card.add_row("Dwell Time", f"{dwell * 1000:.3f}", "ms")
        card.add_row("Total Duration", f"{total:.2f} s  /  {total / 60:.1f} min")
        card.add_row("Data Points", f"{n:,}")
        card.add_row("Sampling Rate", rate, "Hz")
        self.insert(card)

    def masses(self):
        """Mass range and calibration peaks."""
        masses = self.dialog.masses
        if masses is None or not len(masses):
            return
        card = info_file.Card("Mass Analysis")
        card.add_row("Mass Range", f"{min(masses):.3f} – {max(masses):.3f}", "amu")
        card.add_row("Peaks", f"{len(masses)}")
        peaks = self.tuning.get("calibration_peaks")
        if peaks:
            card.add_row("Mass calibration peaks", ", ".join(peaks))
        self.insert(card)

    def method(self):
        """What was chosen or typed in TofPilot."""
        method = self.tuning.get("method") or {}
        card = info_file.Card("Method")
        for label, key in (("Tune settings", "tune"), ("Analysis type", "type"), ("Batch", "batch")):
            if method.get(key):
                card.add_row(label, method[key])
        if method.get("position") is not None:
            card.add_row("Position in the sequence", f"{method['position']:.0f}")
        if method.get("liquid_flow"):
            card.add_row("Liquid flow entered in TofPilot", info_file._fmt_value(method["liquid_flow"]))
        if method.get("dilution"):
            card.add_row("Dilution entered in TofPilot", f"{method['dilution']:g}", "×")
        if self.tuning.get("software"):
            card.add_row("TofPilot version", self.tuning["software"])
        self.insert(card)

    def notch_filter(self):
        """Notches of the quadrupole and the isotopes they attenuate."""
        notches = self.tuning.get("notches") or []
        amplitude, frequency = (self.readings.get(k) for k in ("TPS2/QUAD1_RFAMPL", "TPS2/QUAD1_RFFREQ"))
        if not notches and not amplitude:
            return
        card = info_file.Card("Quadrupole & Notch Filter")
        if amplitude:
            card.add_row("RF amplitude (set / measured)", reading_text(amplitude), amplitude["unit"])
        if frequency:
            card.add_row("RF frequency", f"{frequency.get('set', 0) / 1e6:.2f}", "MHz")
        card.add_divider("Notch filter")
        if notches:
            card.add_row("Notches", ", ".join(f"{n:g}" for n in notches), "m/z")
            card.add_row("Mass numbers attenuated (± 1)", notch_masses_text(notches))
            whole, part = notched_elements(self.dialog.masses, notches)
            if whole:
                card.add_row("Every isotope attenuated", ", ".join(whole))
            if part:
                card.add_row("Some isotopes attenuated", ", ".join(part))
        else:
            card.add_row("Notches", "None")
        self.shown.update(k for k in self.readings if k.startswith("TPS2/QUAD1_R"))
        self.insert(card)

    def detector(self):
        """Detector voltage and digitizer."""
        digitizer = self.tuning.get("digitizer") or {}
        mcp = self.readings.get("TPS2/MCP")
        card = info_file.Card("Detector & Digitizer")
        if mcp:
            card.add_row("Detector (MCP), set / measured", reading_text(mcp), mcp["unit"])
            self.shown.add("TPS2/MCP")
        if digitizer.get("name"):
            card.add_row("Digitizer", digitizer["name"])
        if digitizer.get("interval_ns"):
            card.add_row("Sampling interval", f"{digitizer['interval_ns']:.3f}", "ns")
        for label, key in (("Full scale", "full_scale"), ("Preamplifier gain", "gain"),
                           ("Threshold", "threshold"), ("Baseline", "baseline")):
            if key in digitizer:
                card.add_row(label, info_file._fmt_value(digitizer[key]))
        self.insert(card)

    def single_ion(self):
        """Single-ion signal in use and the age of its measurement."""
        ion = self.tuning.get("single_ion") or {}
        card = info_file.Card("Single-Ion Calibration")
        if "signal" in ion:
            card.add_row("Average single-ion signal", f"{ion['signal']:.4g}")
        if ion.get("date"):
            card.add_row("Measured on", datetime.fromisoformat(ion["date"]).strftime("%Y-%m-%d  %H:%M"))
        days = ion.get("days_before")
        if days is not None and days >= 0:
            card.add_row("Age at this run", "Same day" if days < 1 else f"{days:.0f}", "" if days < 1 else "days")
        if ion.get("ions"):
            card.add_row("Ions counted", f"{ion['ions']:,}")
        self.insert(card)

    def stability(self):
        """Lowest and highest measured value of the main readings."""
        card = info_file.Card("Lowest – Highest During the Run")
        for label, key in STABILITY:
            entry = self.readings.get(key) or {}
            if "low" in entry:
                card.add_row(label, range_text(entry["low"], entry["high"]), entry["unit"])
        self.insert(card)

    def everything_else(self):
        """Readings not shown above, under the names TofPilot gives them."""
        rest = [(key, entry) for key, entry in self.readings.items()
                if key not in self.shown and entry["unit"] and ":" not in entry["unit"]]
        if not rest:
            return
        card = info_file.CollapsibleCard("Other Readings")
        group = None
        for key, entry in rest:
            name, label = key.split("/", 1)
            if name != group:
                card.add_divider(name)
                group = name
            card.add_row(label, reading_text(entry), entry["unit"])
        self.insert(card)


def build_tofwerk_cards(dialog):
    """Fill the Method Information window for a TOFWERK sample.

    Args:
        dialog (tools.info_file.FileInfoDialog): The window being built.
    """
    _Builder(dialog).build()
