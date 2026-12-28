"""Session files of the Sensitivity window.

A session is one row of a CSV file, with JSON in its cells. A second file, whose
name ends with ``_summary_5sec``, has the signal of each isotope in the first
five seconds of each standard.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

SECONDS = 5.0
"""How much of a standard is in the second file."""

IN_JSON = ("selected_isotopes", "calibration_results", "table_data", "isotope_method_preferences",
           "sensitivity_overrides", "drift_correction")
"""What a session file has in JSON. Version 1.15 has no use for the last two, and reads the others."""

LONGEST_CELL = 2 ** 31 - 1


class NumpyEncoder(json.JSONEncoder):
    """Writes the numbers and arrays of numpy as those of Python."""

    def default(self, obj):
        """The Python value of a numpy one.

        Args:
            obj: What JSON does not know.

        Returns:
            Any: The same as a type that it knows.
        """
        if isinstance(obj, (np.ndarray, np.generic)):
            return obj.tolist()
        return super().default(obj)


def save_session_to_csv(path, session, standards=(), isotopes=()):
    """Write a session file, and the one with the first seconds of the standards.

    Args:
        path (str): Path of the session file.
        session (dict): The session, with the isotopes as
            :func:`core.io.isotopes.session_to_file` names them.
        standards (Iterable[core.calibration.standards.Standard]): The
            standards.
        isotopes (Iterable[Isotope]): The chosen isotopes.
    """
    cells = {"session_type": "ionic_calibration", "concentration_unit": session["concentration_unit"],
             **{name: json.dumps(session.get(name), cls=NumpyEncoder) for name in IN_JSON}}
    _write(Path(path), [cells])
    isotopes, rows = list(isotopes), []
    for standard in standards:
        points = int(np.count_nonzero(standard.time <= SECONDS))
        rows += [found for isotope in isotopes if (found := _beginning(standard, isotope, points))]
    if rows:
        _write(Path(path).with_name(f"{Path(path).stem}_summary_5sec.csv"), rows)


def _write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def _beginning(standard, isotope, points):
    """The first points of an isotope in a standard, by the titles of the columns.

    Returns:
        dict | None: None when the run was not measured with this isotope.
    """
    signal = standard.signal_of(isotope)
    if signal is None or not points:
        return None
    counts = signal[:points]
    rates = counts / standard.dwell
    mean, spread = np.mean(rates), np.std(rates)
    numbers = {"mean_counts": np.mean(counts), "std_counts": np.std(counts),
               "min_counts": np.min(counts), "max_counts": np.max(counts),
               "mean_cps": mean, "std_cps": spread, "min_cps": np.min(rates), "max_cps": np.max(rates),
               "median_cps": np.median(rates), "rsd_percent": spread / mean * 100 if mean > 0 else 0.0,
               "total_counts": np.sum(counts)}
    return {"sample_name": standard.name, "folder_name": Path(standard.path).name,
            "isotope_key": isotope.name, "isotope_label": isotope.name, "element": isotope.element,
            "isotope_mass": isotope.mass, "actual_mass": standard.measured_mass(isotope),
            "dwell_time_sec": standard.dwell, "five_sec_points": points,
            **{f"{name}_5sec": float(value) for name, value in numbers.items()}, "data_points_5sec": len(counts)}


def load_session_from_csv(path):
    """Read a session file.

    Args:
        path (str): Its path.

    Returns:
        dict: The session, as :func:`save_session_to_csv` took it. What an older
        version did not write is not in it.

    Raises:
        ValueError: It is no session file.
    """
    csv.field_size_limit(LONGEST_CELL)
    with open(path, "r", encoding="utf-8", newline="") as file:
        cells = next(csv.DictReader(file), None)
    if not cells or not cells.get("selected_isotopes"):
        raise ValueError("This is not a session file of the Sensitivity window.")
    return {"concentration_unit": cells["concentration_unit"],
            **{name: json.loads(cells[name]) for name in IN_JSON if cells.get(name)}}
