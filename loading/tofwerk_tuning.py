"""Instrument settings saved inside a TOFWERK file.

TofPilot stores what the instrument was doing next to the signals: the
plasma, gas flows and lens voltages of the ICP (``ICAP``), the quadrupole,
time-of-flight and detector voltages (``TPS2``), the digitizer, the method,
and the single-ion calibration in use. Each reading has a setpoint, a value
measured several times per second, or both.

The notch filter is part of the quadrupole settings. Each notch excites the
ions around one m/z so that they are lost before the time-of-flight, which
removes the argon and air ions but also the isotopes next to them.

Qt-free. Files from other TOFWERK instruments may miss some groups; only what
is found is returned.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

_itk_log = logging.getLogger("IsotopeTrack.loading.tofwerk_tuning")

SOURCE = "TOFWERK"
NOTCH_HALF_WIDTH = 1.0
"""Mass units on each side of a notch where the signal is also attenuated."""

_UNITS = {"lmin": "L/min", "mlmin": "mL/min", "degC": "°C", "Th": "m/z", "-": ""}
_RANGE = re.compile(r"\s*\[-?[\d.]+;-?[\d.]+\]\s*$")
_UNIT = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]\s*$")
_ROLE = re.compile(r"\s+(monitor|target)\s*$")
_NOTCH_MASS = re.compile(r"^(.*)REXMASSE(\d+)$")


def _text(value) -> str:
    """Text of an HDF5 attribute, which may be bytes or a one-item array."""
    if isinstance(value, np.ndarray):
        value = value.ravel()[0] if value.size else ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return str(value).strip()


def _number(value) -> float | None:
    """Finite float of an HDF5 attribute, or None."""
    try:
        number = float(np.asarray(value).ravel()[0])
    except (TypeError, ValueError, IndexError):
        return None
    return number if np.isfinite(number) else None


def parse_channel(label: str) -> tuple[str, str, bool]:
    """Split the name of a recorded channel.

    Args:
        label (str): Name such as ``'Plasma Power (W) [0;1600]'``,
            ``'Plasma Power (W) monitor'`` or ``'MCP target [V]'``.

    Returns:
        tuple: ``(name, unit, measured)``; measured is True for a monitor
        channel and False for a setpoint.
    """
    text = _RANGE.sub("", label.strip())
    measured, unit = False, ""
    for _ in range(2):
        role = _ROLE.search(text)
        if role:
            measured = role.group(1) == "monitor"
            text = text[:role.start()]
        found = _UNIT.search(text)
        if found:
            unit = found.group(1).strip()
            text = text[:found.start()]
    return text.strip(), _UNITS.get(unit, unit), measured


def _read_channels(h5) -> dict:
    """Setpoint and measured value of every recorded channel.

    Args:
        h5 (h5py.File): Opened file.

    Returns:
        dict: ``{'ICAP/Plasma Power': {'unit', 'set', 'measured', 'low',
        'high'}}``; a key is missing when the file does not have it.
    """
    readings = {}
    for group in h5:
        node = h5[group]
        if not hasattr(node, "keys") or "TwInfo" not in node or "TwData" not in node:
            continue
        data = np.asarray(node["TwData"][()], dtype=float)
        labels = [_text(name) for name in node["TwInfo"][()]]
        if data.ndim < 2 or data.shape[-1] != len(labels):
            continue
        data = data.reshape(-1, len(labels))
        for i, label in enumerate(labels):
            values = data[:, i]
            values = values[np.isfinite(values)]
            name, unit, measured = parse_channel(label)
            if not values.size or not name:
                continue
            entry = readings.setdefault(f"{group}/{name}", {"unit": unit})
            if measured:
                entry.update(measured=float(values.mean()), low=float(values.min()),
                             high=float(values.max()))
            else:
                entry["set"] = float(np.median(values))
    return readings


def _notches(readings: dict) -> list[float]:
    """m/z of every notch that is on.

    A notch counts as off when its amplitude or the quadrupole's RF is zero.

    Args:
        readings (dict): Output of :func:`_read_channels`.

    Returns:
        list[float]: Sorted m/z settings.
    """
    out = []
    for key, entry in readings.items():
        found = _NOTCH_MASS.match(key)
        mass = entry.get("set", entry.get("measured"))
        if not found or not mass or mass <= 0:
            continue
        prefix, number = found.groups()
        guards = (readings.get(f"{prefix}REXAMPL{number}"), readings.get(f"{prefix}RFAMPL"))
        if any(g is not None and not g.get("set", g.get("measured")) for g in guards):
            continue
        out.append(float(mass))
    return sorted(out)


def analysis_time(h5) -> str | None:
    """Start of the acquisition as ISO text.

    Args:
        h5 (h5py.File): Opened file.

    Returns:
        str | None: Text such as ``2022-12-13T15:42:14-05:00``, or None.
    """
    try:
        text = _text(h5["AcquisitionLog"]["Log"][0]["timestring"])
        datetime.fromisoformat(text)
        return text
    except (KeyError, IndexError, ValueError, TypeError):
        pass
    try:
        created = datetime.strptime(_text(h5.attrs["HDF5 File Creation Time"]), "%d.%m.%Y %H:%M:%S")
    except (KeyError, ValueError):
        return None
    offset = _number(h5["TimingData"].attrs.get("LocalTimeOffsetToUTC")) if "TimingData" in h5 else None
    if offset is not None:
        created = created.replace(tzinfo=timezone(timedelta(hours=offset)))
    return created.isoformat()


def _read_method(h5) -> dict:
    """What was typed or chosen in TofPilot for this run, without empty fields."""
    if "QuantData" not in h5:
        return {}
    attrs, out = h5["QuantData"].attrs, {}
    for key, name in (("tune", "TuneSettings"), ("batch", "BatchName"), ("type", "AnalysisType")):
        text = _text(attrs.get(name, ""))
        if text:
            out[key] = text
    for key, name in (("position", "SequenceNumber"), ("liquid_flow", "LiquidFlow"),
                      ("dilution", "DilutionFactor")):
        number = _number(attrs.get(name))
        if number is not None:
            out[key] = number
    return out


def _read_digitizer(h5) -> dict:
    """Digitizer name, range, gain and thresholds."""
    out = {}
    name = _text(h5.attrs.get("DAQ Hardware", ""))
    if name:
        out["name"] = name
    if "FullSpectra" in h5:
        interval = _number(h5["FullSpectra"].attrs.get("SampleInterval"))
        if interval:
            out["interval_ns"] = interval * 1e9
    for node in (h5["RawData"].values() if "RawData" in h5 else ()):
        for key, attr in (("full_scale", "FullScale"), ("gain", "PreampGain"),
                          ("threshold", "Threshold"), ("baseline", "Baseline")):
            number = _number(node.attrs.get(attr))
            if number is not None:
                out[key] = number
        break
    return out


def _read_single_ion(h5, started: str | None) -> dict:
    """The single-ion signal in use, and when and on how many ions it was measured."""
    out = {}
    if "FullSpectra" in h5:
        signal = _number(h5["FullSpectra"].attrs.get("Single Ion Signal"))
        if signal is not None:
            out["signal"] = signal
    if "SingleIon" not in h5:
        return out
    node = h5["SingleIon"]
    if "Data" in node and node["Data"].ndim == 2 and node["Data"].shape[1] >= 2:
        out["ions"] = int(round(float(np.nansum(node["Data"][:, 1]))))
    text = re.sub(r"(\.\d{6})\d+", r"\1", _text(node.attrs.get("DateTime", "")))
    try:
        measured = datetime.fromisoformat(text)
    except ValueError:
        return out
    out["date"] = measured.isoformat()
    try:
        out["days_before"] = (datetime.fromisoformat(started) - measured).total_seconds() / 86400
    except (TypeError, ValueError):
        pass
    return out


def _calibration_peaks(h5) -> list[str]:
    """Names of the peaks used for the mass calibration."""
    if "FullSpectra" not in h5:
        return []
    attrs, out = h5["FullSpectra"].attrs, []
    for n in range(1, int(_number(attrs.get("MassCalibration nbrPoints")) or 0) + 1):
        label = _text(attrs.get(f"MassCalibration l{n}", "")).replace("[", "").replace("]", "")
        mass = _number(attrs.get(f"MassCalibration m{n}"))
        if label or mass:
            out.append(label or f"m/z {mass:.2f}")
    return out


def read_tofwerk_tuning(path) -> dict | None:
    """Read the instrument settings of a TOFWERK file.

    Only small tables and attributes are read, never the signals.

    Args:
        path (str | Path | None): TOFWERK .h5 file.

    Returns:
        dict | None: ``source`` ('TOFWERK'), ``readings`` (see
        :func:`_read_channels`), ``notches`` (m/z), ``started``, ``method``,
        ``digitizer``, ``single_ion``, ``calibration_peaks`` and ``software``,
        or None when the file cannot be read.
    """
    if not path or not str(path).lower().endswith(".h5") or not Path(path).is_file():
        return None
    import h5py
    try:
        with h5py.File(path, "r") as h5:
            readings = _read_channels(h5)
            started = analysis_time(h5)
            return {
                "source": SOURCE,
                "readings": readings,
                "notches": _notches(readings),
                "started": started,
                "method": _read_method(h5),
                "digitizer": _read_digitizer(h5),
                "single_ion": _read_single_ion(h5, started),
                "calibration_peaks": _calibration_peaks(h5),
                "software": _text(h5.attrs.get("TofPilot Version", "")),
            }
    except (OSError, KeyError, ValueError, TypeError):
        _itk_log.exception("Could not read the instrument settings of %s", path)
        return None


def is_tofwerk_tuning(tuning) -> bool:
    """Whether a sample's tuning comes from a TOFWERK file."""
    return isinstance(tuning, dict) and tuning.get("source") == SOURCE


def near_notch(mass: float, notches) -> bool:
    """Whether an isotope loses signal to a notch.

    Its mass number is compared with the notch settings.

    Args:
        mass (float): Isotope mass.
        notches (list[float]): m/z of the notches.

    Returns:
        bool: True within :data:`NOTCH_HALF_WIDTH` of a notch.
    """
    return any(abs(round(mass) - n) <= NOTCH_HALF_WIDTH + 1e-9 for n in notches)


def notch_blanking(tuning) -> dict | None:
    """The notches in the form the periodic table uses for Nu blanking.

    Args:
        tuning (dict | None): Output of :func:`read_tofwerk_tuning`.

    Returns:
        dict | None: Same keys as :func:`loading.nu_blanking.read_nu_blanking`
        plus ``notches``, or None without any notch.
    """
    if not is_tofwerk_tuning(tuning) or not tuning.get("notches"):
        return None
    return {"fixed": [], "auto": [], "total_acquisitions": 0, "notches": list(tuning["notches"])}


def notch_masses_text(notches) -> str:
    """Mass numbers attenuated by the notches, such as ``'28–32, 34–35, 38–40'``.

    Args:
        notches (list[float]): m/z of the notches.

    Returns:
        str: Text, empty without notches.
    """
    if not notches:
        return ""
    top = int(max(notches) + NOTCH_HALF_WIDTH) + 1
    runs = []
    for m in (m for m in range(1, top + 1) if near_notch(m, notches)):
        if runs and runs[-1][1] == m - 1:
            runs[-1][1] = m
        else:
            runs.append([m, m])
    return ", ".join(f"{a}–{b}" if b > a else f"{a}" for a, b in runs)
