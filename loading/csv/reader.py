"""Read data files (CSV, text or Excel) as they were set up in the import window.

The import window gives one configuration for all files. :func:`setups` turns it
into a *setup* for each file: its separator or sheet, the lines above its
header, its time column or dwell time, what the user took out of it, and the
column of each isotope (``mappings``). A sample keeps the setup of its file, so
that more of its isotopes can be read later.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from loading.csv.exclusions import apply_exclusions
from loading.csv.preview_model import DELIMITED_EXTS, EXCEL_EXTS, find_first_stopping_row

_itk_log = logging.getLogger("IsotopeTrack.loading.csv.reader")

CPS = "Counts per second (CPS)"
SECONDS = {"seconds": 1.0, "milliseconds": 1e3, "microseconds": 1e6, "nanoseconds": 1e9}
"""How many of each time unit are a second."""


def setups(config):
    """How each file of an import is read.

    Args:
        config (dict): What the import window gives: the ``settings`` of the
            file that was shown last, and all ``files`` with their own ones.

    Returns:
        dict[str, dict]: The setup of each file, by its path.
    """
    found = {}
    for file in config["files"]:
        own = {"sheet_name" if name == "sheet_index" else name: value
               for name, value in file.items() if name not in ("path", "name", "type")}
        found[str(file["path"])] = {**config["settings"], **own}
    return found


def masses_of(setup):
    """The masses of the isotopes that have a column in a file.

    Args:
        setup (dict): Setup of the file, or its record in a configuration.

    Returns:
        list[float]: From the lightest to the heaviest.
    """
    return sorted({mapping["isotope"]["mass"] for mapping in setup["mappings"].values()})


def only_isotopes(config, masses):
    """An import without the columns of the isotopes that are not wanted.

    Args:
        config (dict): What the import window gives.
        masses (Iterable[float]): Masses of the isotopes that are wanted.

    Returns:
        dict: A new configuration; the given one stays as it is.
    """
    wanted = set(masses)
    return {**config, "files": [
        {**file, "mappings": {name: mapping for name, mapping in file["mappings"].items()
                              if mapping["isotope"]["mass"] in wanted}}
        for file in config["files"]]}


def read_data_file(path, setup, masses=None):
    """Read the signals of a file.

    Args:
        path (str | Path): The file.
        setup (dict): How to read it, see :func:`setups`.
        masses (Iterable[float] | None): Isotopes to read; None for all.

    Returns:
        tuple[dict, dict, np.ndarray]: The signal of each mass, what is known
        about the run, and the time of each point in seconds.

    Raises:
        ValueError: Nothing could be read with this setup.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in DELIMITED_EXTS:
        table = _read_text(path, setup)
    elif suffix in EXCEL_EXTS:
        table = _read_sheet(path, setup)
    else:
        raise ValueError(f"Unsupported file format: {suffix}")
    table = apply_exclusions(table, setup.get("excluded_columns", ()), setup.get("excluded_rows", ()))
    if table.empty:
        raise ValueError("Every row was removed from this file; restore some rows before importing.")
    time, dwell = _time(table, setup)
    return _signals(table, setup, masses, dwell), _run_info(path, setup, len(table), dwell), time


def _read_text(path, setup):
    """Read a delimited file with the settings that the preview showed.

    The padding columns that an export leaves behind are dropped, as in the
    preview, and so is a footer.
    """
    options = _header(setup)
    width, full_width = setup.get("width"), setup.get("full_width")
    if width and full_width and full_width > width:
        options["usecols"] = list(range(width))
    delimiter = "\t" if setup["delimiter"] == "\\t" else setup["delimiter"]
    return _without_footer(pd.read_csv(path, delimiter=delimiter, encoding=setup["encoding"],
                                       low_memory=False, **options))


def _read_sheet(path, setup):
    """Read a worksheet with the settings that the preview showed.

    The reader is imported by name, so that a frozen build sees that it needs
    it without being told in the packaging spec.
    """
    try:
        import openpyxl
    except ImportError as error:
        raise ImportError("openpyxl is required for Excel files. "
                          "Install with: pip install openpyxl") from error
    return _without_footer(pd.read_excel(
        path, sheet_name=max(0, setup.get("sheet_name", 0) or 0), engine=openpyxl.__name__,
        **_header(setup)))


def _header(setup):
    """Options of pandas for the header, which counts from the lines that are left out."""
    options = {"header": setup["header_row"] if setup["header_row"] >= 0 else None}
    if setup["skip_rows"] > 0:
        options["skiprows"] = list(range(setup["skip_rows"]))
    return options


def _without_footer(table):
    stop = find_first_stopping_row(table)
    return table.iloc[:stop].copy() if stop < len(table) else table


def _time(table, setup):
    """The time of each row and the dwell time, both in seconds."""
    dwell = setup["dwell_time_ms"] / 1000.0
    column = setup.get("time_column")
    if not column or column not in table.columns:
        return np.arange(len(table)) * dwell, dwell
    time = table[column].values.astype(float) / SECONDS.get(setup["time_unit"], 1.0)
    if setup.get("use_calculated_dwell", False) and len(time) > 1:
        dwell = float(np.median(np.diff(time)))
    return time, dwell


def _signals(table, setup, masses, dwell):
    """The signal of each isotope, in counts."""
    wanted = None if masses is None else set(masses)
    signals, missing = {}, []
    for mapping in setup["mappings"].values():
        column, mass = mapping["column_name"], mapping["isotope"]["mass"]
        if wanted is not None and mass not in wanted:
            continue
        if column not in table.columns:
            missing.append(str(column))
            continue
        signal = table[column].values.astype(float)
        signals[mass] = signal * dwell if setup["data_type"] == CPS else signal
    if missing and not signals:
        raise ValueError(f"It has no column named {', '.join(missing)}.")
    if missing:
        _itk_log.warning("Columns that were not found: %s", ", ".join(missing))
    return signals


def _run_info(path, setup, points, dwell):
    """What is known about the run, under the names that a Nu run uses."""
    suffix = path.suffix.lower()
    return {
        "SampleName": path.stem,
        "DataType": "Excel" if suffix in EXCEL_EXTS else "Text" if suffix == ".txt" else "CSV",
        "OriginalFile": str(path),
        "NumDataPoints": points,
        "DwellTimeMs": dwell * 1000,
        "UseCalculatedDwell": setup.get("use_calculated_dwell", False),
        "TimeUnit": setup["time_unit"],
        "DataFormat": setup["data_type"],
        "Delimiter": setup.get("delimiter", "N/A"),
        "Encoding": setup.get("encoding", "N/A"),
        "SheetName": setup.get("sheet_label", setup.get("sheet_name", "N/A")),
        "TotalDurationSeconds": (points - 1) * dwell if points > 1 else 0,
        "SegmentInfo": [{"AcquisitionPeriodNs": dwell * 1e9}],
        "NumAccumulations1": 1,
        "NumAccumulations2": 1,
    }
