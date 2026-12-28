"""Laser ablation runs of the Nu Vitesse: the lines that the laser drew, and the time of every shot."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from core.laser.image import LineSignal
from core.laser.lines import SPOT, LaserLine
from loading.nu_tuning import read_nu_tuning
from loading.vitesse_loading import read_nu_directory, read_run_info

INFO = "laser.info"
"""The file with the lines of an image, beside the folders of its runs."""

TRANSIT = "TriggerCorrections.dat"
"""The file with the time from a shot to its signal, in the same folder."""

PULSE = np.dtype([("cycle", "<u4"), ("segment", "<u4"), ("acquisition", "<u4"), ("flag", "u1")])
"""A shot in a pulse file."""

PAUSE = 1.6
"""The line begins after the last pause in the shots of this many periods; the shots before it warm up the laser."""

TWICE = 0.5
"""A trigger that comes sooner than this part of a period after another one is the same shot, told twice."""

DEEP = 3
"""How many folders below a chosen one the lines are looked for: the day, the measurement and its image."""

NEAR = 0.1
"""How much the shots of a line may differ from the plan, when several lines are in one run."""


def laser_folders(path):
    """The folders with the lines of an image in a run folder.

    Args:
        path (str | Path): The folder of a measurement, one inside it, or one with many measurements.

    Returns:
        list[Path]: The folders with a ``laser.info``, in the order of their names.
    """
    path = Path(path)
    if (path / INFO).is_file():
        return [path]
    if (path.parent / INFO).is_file():
        return [path.parent]
    return sorted(info.parent for level in range(1, DEEP + 1) for info in path.glob("*/" * level + INFO))


def why_no_lines(path):
    """Why a folder has no laser line.

    Args:
        path (str | Path): A folder without a line from :func:`read_lines`.

    Returns:
        str: The reason, to be read after "the folder" or "it".
    """
    path = Path(path)
    if not any(path.iterdir()):
        return "empty"
    if laser_folders(path):
        return "the laser did not shoot"
    if (path / "run.info").is_file():
        return "a normal run without laser lines, open it in the main window"
    return "no laser line in it"


def read_lines(folder):
    """The lines and spots of an image that were measured. A run that was stopped before the first shot has none.

    Args:
        folder (str | Path): A folder from :func:`laser_folders`.

    Returns:
        list[LaserLine]: In the order in which the laser drew them.
    """
    folder = Path(folder)
    with open(folder / INFO, encoding="utf-8", errors="replace") as file:
        plan = json.load(file)
    told = [int(line["ln"]) for line in plan["LaserLineInfo"]]
    (transit, changes), gas, lines = read_transit(folder), read_cell_gas(folder.parent), []
    for run in sorted(info.parent for info in folder.glob("*/run.info")):
        about = read_run_info(run) or {}
        if about.get("FirstLaserLineNumber") not in told or not _has_shots(run):
            continue
        first = told.index(about["FirstLaserLineNumber"])
        group = plan["LaserLineInfo"][first:first + max(1, int(plan.get("AcquisitionLineGroupSize") or 1))]
        together = tuple(int(line.get("ns") or 0) for line in group) if len(group) > 1 else ()
        for part, line in enumerate(group):
            made = _line(line, run, about, folder.parent.name)
            if made is not None:
                lines.append(replace(made, transit=transit, changes=changes, cell_gas=gas, part=part, together=together))
    return sorted(lines, key=lambda line: line.number)


def _has_shots(run):
    """Whether the laser shot during a run."""
    return any(file.stat().st_size for file in run.glob("*.pulse"))


def _line(line, run, about, folder_name):
    """A line from the plan of the laser; None when nothing was planned or shot."""
    settings, spot = line.get("Metadata") or {}, line.get("lt") == SPOT
    shots = len(shot_times(run, about)) if spot else line.get("ns")
    if not shots or not (spot or line.get("sp")):
        return None
    return LaserLine(
        path=str(run), number=int(line["ln"]), name=line.get("na") or run.name, image=line.get("imna") or "",
        run=about.get("SampleName") or folder_name, x=float(line["sx"]), y=float(line["sy"]), z=float(line["sz"]),
        step=1.0 if spot else float(line["sp"]), spot=float(line["ss"]), shots=int(shots),
        rate=float(settings.get("RepRate") or 0), fluence=float(settings.get("Fluence") or 0),
        time=str(about.get("AnalysisDateTime") or "")[11:16], direction=int(line.get("lt") or 0))


def read_transit(folder):
    """The time from a shot to its signal that Codaq keeps with the lines, there called Transit 1.

    Every new measurement begins with a copy of the last one, so an old value can still be there.

    Args:
        folder (str | Path): A folder from :func:`laser_folders`.

    Returns:
        tuple[float | None, bool]: In s, None without the file; and whether the
        file has a second time, because the first one changes during the run.
    """
    try:
        with open(Path(folder) / TRANSIT, encoding="utf-8", errors="replace") as file:
            told = json.load(file)
        return float(told["Transit1Time"]) / 1000, bool(told.get("CorrectionMode"))
    except (OSError, ValueError, KeyError, TypeError):
        return None, False


def read_cell_gas(folder):
    """The flows of the gases in the reaction cell of a measurement.

    Args:
        folder (str | Path): The folder of the measurement.

    Returns:
        tuple[float]: The flows that are not 0, in mL/min; empty when they are not known.
    """
    tuning = read_nu_tuning(folder) or {}
    flows = (tuning.get(f"cellgas_flow{number}") for number in range(1, 5))
    return tuple(flow for flow in flows if isinstance(flow, float) and flow > 0)


def shot_times(path, run_info, part=0, together=()):
    """When the laser shot, without the shots before the line.

    Args:
        path (str | Path): The run folder of a line.
        run_info (dict): Its ``run.info``.
        part (int): The place of the line among those of the run.
        together (tuple[int]): Planned shots of all lines of the run; empty when there is only one.

    Returns:
        np.ndarray: In s from the start of the run; empty without a pulse file.

    Raises:
        ValueError: There are several lines in the run, and their shots cannot be told apart.
    """
    segment = run_info["SegmentInfo"][0]
    files = sorted(Path(path).glob("*.pulse"), key=lambda file: int(file.stem))
    shots = [np.frombuffer(file.read_bytes(), PULSE) for file in files]
    if not shots or not sum(map(len, shots)):
        return np.empty(0)
    shots = np.concatenate(shots)
    number = (shots["cycle"].astype(float) - 1) * segment.get("AcquisitionCount", 0) + shots["acquisition"]
    times = _once(number * segment["AcquisitionPeriodNs"] * 1e-9)
    gaps = np.diff(times)
    pauses = np.flatnonzero(gaps > PAUSE * np.median(gaps)) + 1 if len(gaps) else []
    pieces = np.split(times, pauses)
    if not together:
        return pieces[-1]
    found = []
    for piece in pieces:
        planned = together[len(found)] if len(found) < len(together) else 0
        if planned and abs(len(piece) - planned) <= max(1, NEAR * planned):
            found.append(piece)
    if len(found) != len(together):
        raise ValueError(f"{len(together)} lines are in one run, but {len(found)} were found in the shots")
    return found[part]


def _once(times):
    """The shots without those that the trigger told twice."""
    gaps = np.diff(times)
    if not len(gaps):
        return times
    least, kept = TWICE * np.median(gaps), np.ones(len(times), dtype=bool)
    for place in np.flatnonzero(gaps < least) + 1:
        kept[place] = times[place] - times[np.flatnonzero(kept[:place])[-1]] >= least
    return times[kept]


def read_line(line):
    """The signals of a line.

    Args:
        line (LaserLine): The line.

    Returns:
        tuple[np.ndarray, LineSignal]: The masses, and what was measured.
    """
    masses, counts, run_info = read_nu_directory(line.path)
    segment = run_info["SegmentInfo"][0]
    dwell = segment["AcquisitionPeriodNs"] * 1e-9 * run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
    shots = shot_times(line.path, run_info, line.part, line.together)
    return np.asarray(masses), LineSignal(np.asarray(counts, dtype=np.float32), dwell, shots)
