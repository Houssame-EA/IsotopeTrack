"""Writes small laser runs for the tests: lines with their plan, and a signal while the laser shoots."""
from __future__ import annotations

import json

import numpy as np

from loading.nu_laser import PULSE
from tests.nu_run import write_run

PERIOD_NS = 100_000
"""Time of an acquisition."""

TOGETHER = 100
"""Acquisitions in a spectrum of 10 ms."""

WARM_UP, PAUSE = 10, 30
"""Shots behind the closed shutter, and periods from the last of them until the line begins."""

MASSES = (26.982, 87.906, 196.967)


def plan(number, name, y, image="", x=0.0, shots=50, step=1.0, spot=5.0, rate=50, direction=0):
    """A line in a ``laser.info``."""
    return {"ln": number, "na": name, "imna": image, "sx": x, "sy": y, "sz": 0.0, "sp": step, "ss": spot, "lt": direction,
            "ns": shots, "Metadata": {"RepRate": rate, "Fluence": 8.0}}


def write_line(folder, line, name="00001", when="10:43:59", counts=(200, 40, 0), blank=(2, 1, 1), changed=None,
               together=TOGETHER, delay=0.0, single=None, twice=(), more=0):
    """Write the run of a line.

    Args:
        folder (Path): The folder with the ``laser.info``.
        line (dict): From :func:`plan`.
        name (str): Name of the run folder.
        when (str): Time of the measurement.
        counts (tuple[float]): Counts per spectrum of each mass while the laser shoots.
        blank (tuple[float]): Counts per spectrum of each mass all the time.
        changed (callable | None): Gets the counts of all spectra, to change them.
        together (int): Acquisitions in a spectrum.
        delay (float): Time from a shot to its signal, in s.
        single (float | None): How long the signal of a shot lasts in s, None for a steady signal.
        twice (tuple[int]): Shots that the trigger tells twice.
        more (int): Shots after the planned ones.

    Returns:
        np.ndarray: When the laser shot the line, in s.
    """
    period = 1 / line["Metadata"]["RepRate"]
    warm = np.arange(WARM_UP) * period + 0.1
    shots = warm[-1] + PAUSE * period + np.arange((line["ns"] or 20) + more) * period
    dwell = together * PERIOD_NS * 1e-9
    points = int((shots[-1] + period) / dwell) + 20
    write_run(folder, name, points=points, masses=MASSES, accumulations=together, mean=0, called=folder.parent.name)
    run = folder / name
    about = json.loads((run / "run.info").read_text())
    about |= {"FirstLaserLineNumber": line["ln"], "AnalysisDateTime": f"2026-12-22T{when}.5-05:00"}
    about["SegmentInfo"][0] |= {"AcquisitionPeriodNs": PERIOD_NS, "AcquisitionCount": points * together}
    (run / "run.info").write_text(json.dumps(about))

    starts = np.arange(points) * dwell
    begin, end = (shots[:1], shots[-1:] + period) if single is None else (shots, shots + single)
    on = sum(np.clip(np.minimum(starts + dwell, last + delay) - np.maximum(starts, first + delay), 0, dwell)
             for first, last in zip(begin, end)) / dwell
    signal = np.outer(on, counts) + np.asarray(blank)
    _write_counts(run, signal if changed is None else changed(signal))
    write_pulses(run, np.sort(np.concatenate([warm, shots, shots[list(twice)] + PERIOD_NS * 1e-9])))
    return np.round(shots / (PERIOD_NS * 1e-9)) * PERIOD_NS * 1e-9


def write_pulses(run, times):
    """Write the shots of a run.

    Args:
        run (Path): The run folder.
        times (np.ndarray): When the trigger came, in s.
    """
    pulses = np.zeros(len(times), PULSE)
    pulses["cycle"] = pulses["segment"] = 1
    pulses["acquisition"] = np.round(times / (PERIOD_NS * 1e-9))
    (run / "1.pulse").write_bytes(pulses.tobytes())


def write_transit(folder, ms, mode=0):
    """Write the time from a shot to its signal beside the lines, as Codaq does; mode 1 is "Non-uniform"."""
    (folder / "TriggerCorrections.dat").write_text(json.dumps(
        {"CorrectionMode": mode, "Trigger1Time": 0.0, "Transit1Time": ms, "Trigger2Time": 0.0, "Transit2Time": 0.0}))


def _write_counts(run, signal):
    """Put other counts in the files of a run."""
    result = np.dtype({"names": ["center", "signal"], "formats": [np.float32, np.float32], "itemsize": 13})
    record = np.dtype([("cycle", np.uint32), ("segment", np.uint32), ("acquisition", np.uint32), ("results", np.uint32),
                       ("result", result, len(MASSES))])
    first = 0
    for file in sorted(run.glob("*.integ"), key=lambda path: int(path.stem)):
        data = np.frombuffer(file.read_bytes(), record).copy()
        data["result"]["signal"] = signal[first:first + len(data)]
        first += len(data)
        file.write_bytes(data.tobytes())


def write_cell_gas(folder, *flows):
    """Write the flows of the gases in the reaction cell, in mL/min, for a measurement."""
    registers = "".join(f'<Register AliasOrName="cellgas_flow{number}" Value="{flow}"/>' for number, flow in enumerate(flows, 1))
    (folder / "Snapshot.tuning").write_text(f"<Tuning>{registers}</Tuning>")


def write_image(root, name="Image", lines=4, distance=5.0, transit=None, **line):
    """Write a measurement of which the lines lie below each other.

    Args:
        root (Path): Folder to create it in.
        name (str): Name of the measurement and its lines.
        lines (int): Number of lines.
        distance (float): Between two lines, in µm.
        transit (float | None): Time from a shot to its signal that is written beside the lines, in ms.
        **line: For :func:`write_line`.

    Returns:
        Path: The folder of the measurement.
    """
    folder = root / name / "Image001"
    folder.mkdir(parents=True)
    plans = [plan(number + 1, f"{name} {number + 1}", number * distance) for number in range(lines)]
    (folder / "laser.info").write_text(json.dumps({"LaserLineInfo": plans}))
    if transit is not None:
        write_transit(folder, transit)
    for number, one in enumerate(plans):
        write_line(folder, one, f"{number + 1:05d}", f"10:{10 + number}:00", **line)
    return folder.parent
