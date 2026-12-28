"""Writes small Nu Vitesse run folders for the tests."""

import json
import struct
from pathlib import Path

import numpy as np

MASSES = (47.948, 55.935, 106.905, 196.967)
"""Measured m/z of every run, as the instrument reports them."""

_SLOPE = 1e-3


def write_run(root, name, points=2000, files=4, masses=MASSES, seed=0, every=None, mean=2.0, called=None,
              accumulations=1):
    """Write one run folder with random signals.

    Args:
        root (Path): Folder to create it in.
        name (str): Name of the folder.
        points (int): Acquisitions of the run.
        files (int): Number of ``.integ`` files they are spread over.
        masses (tuple[float]): Measured masses.
        seed (int): Start of the random numbers.
        every (int | None): A particle of 300 counts in all masses every so many
            acquisitions; only background when None.
        mean (float): Mean counts of the background.
        called (str | None): Sample name; that of the folder when None.
        accumulations (int): Acquisitions of the instrument that make one point.

    Returns:
        str: Path of the run folder.
    """
    folder = root / name
    folder.mkdir()
    rng = np.random.default_rng(seed)
    result = np.dtype({"names": ["center", "signal"], "formats": [np.float32, np.float32],
                       "itemsize": 13})
    record = np.dtype([("cyc_number", np.uint32), ("seg_number", np.uint32),
                       ("acq_number", np.uint32), ("num_results", np.uint32),
                       ("result", result, len(masses))])
    data = np.zeros(points, dtype=record)
    data["cyc_number"] = data["seg_number"] = 1
    data["acq_number"] = np.arange(1, points + 1) * accumulations
    data["num_results"] = len(masses)
    data["result"]["center"] = np.sqrt(np.asarray(masses)) / _SLOPE * 2
    data["result"]["signal"] = rng.poisson(mean, (points, len(masses)))
    if every is not None:
        for point, counts in enumerate((75, 150, 75), every // 2 - 1):
            data["result"]["signal"][point::every] += counts
    index = []
    for number, part in enumerate(np.array_split(data, files)):
        (folder / f"{number}.integ").write_bytes(part.tobytes())
        index.append({"FileNum": number, "FirstCycNum": 1, "FirstSegNum": 1,
                      "FirstAcqNum": int(part["acq_number"][0])})
    (folder / "integrated.index").write_text(json.dumps(index))
    (folder / "autob.index").write_text("[]")
    (folder / "run.info").write_text(json.dumps({
        "SampleName": called or name, "AnalysisDateTime": "2026-12-01T10:00:00Z",
        "NumAccumulations1": accumulations, "NumAccumulations2": 1, "AverageSingleIonArea": 1.0,
        "MassCalCoefficients": [0.0, _SLOPE], "BlMassCalStartCoef": [0.0, _SLOPE],
        "BlMassCalEndCoef": [0.0, _SLOPE],
        "SegmentInfo": [{"Num": 1, "AcquisitionTriggerDelayNs": 0.0,
                         "AcquisitionPeriodNs": 50000.0 / accumulations,
                         "AcquisitionCount": points * accumulations}],
        "TotalAcquisitions": points}))
    return str(folder)


METHOD = {
    "VersionNumber": 2, "InstrumentTickFrequencyNs": 1.25,
    "Segments": [{
        "SegmentNumber": 1, "Attenuation": 1, "StartMass": 20.0, "EndMass": 239.0,
        "AcquisitionCount": 2400000, "AcquisitionPeriod": 20440,
        "AutoBlankingConfig": {"IsEnabled": True, "BlankerToUse": 1, "CombineThreshold": 7,
                               "FilterThreshold": 0, "MinBlankingWidth": 0},
        "HexapoleConfig": {"CellEntranceVoltage": -30.000000000000156,
                           "EntranceApertureVoltage": -8.0, "ExitApertureVoltage": -14.0,
                           "CellExitVoltage": -7.0, "RfReference": 1.5},
        "QuadrupoleConfig": {"BiasVoltage": -25.0, "RfReference": 0.0, "DcReference": 0.0},
        "SkipMassRanges": [{"StartMass": 45.0, "EndMass": 50.0}]}],
}
"""A method file, with the settings that Method Information shows."""

TUNING = """<?xml version="1.0" encoding="utf-8"?>
<TuningSettings><RegisterValues>
<Register AliasOrName="peripump_speed" Value="48" />
<Register AliasOrName="peltier_targettemp" Value="4.9638671875" />
<Register AliasOrName="peltier_regulate" Value="1" />
<Register AliasOrName="attenuator_vlens3a1" Value="-1.13" />
</RegisterValues></TuningSettings>"""
"""A tuning snapshot with a few registers."""


def autoblank(folder, events, start=(0.0, _SLOPE), end=(0.0, _SLOPE)):
    """Let the autoblanker close masses during a run.

    Args:
        folder (str | Path): Run folder made by :func:`write_run`.
        events (list[tuple]): Acquisition of each event, counted from 1, with
            the windows of m/z that it closes, or None when it opens them all.
        start (tuple[float, float]): ``BlMassCalStartCoef`` of the run.
        end (tuple[float, float]): ``BlMassCalEndCoef`` of the run.
    """
    folder = Path(folder)
    info = json.loads((folder / "run.info").read_text())
    info.update(BlMassCalStartCoef=list(start), BlMassCalEndCoef=list(end))
    (folder / "run.info").write_text(json.dumps(info))
    written = b""
    for acquisition, windows in events:
        ticks = [round((np.sqrt(mass) - offset) / slope / 1.25) for window in windows or ()
                 for mass, (offset, slope) in zip(window, (end, start))]
        written += struct.pack(f"<5IBi{len(ticks)}I", 1, 1, acquisition, 0, 0, windows is None, len(ticks), *ticks)
    (folder / "1.autob").write_bytes(written)
    (folder / "autob.index").write_text(json.dumps([
        {"FileNum": 1, "RecordCount": len(events), "FirstCycNum": 1, "FirstSegNum": 1,
         "FirstAcqNum": events[0][0]}]))


def add_settings(folder):
    """Add what a real run folder holds besides the signals.

    The method and the tuning, a window from m/z 45 to 50 that the method
    blanks, and one autoblanking event that closes m/z 100 to 110 during 500
    of the acquisitions.

    Args:
        folder (str | Path): Run folder made by :func:`write_run`.
    """
    folder = Path(folder)
    edge = lambda mass: float(np.sqrt(mass)) / _SLOPE
    (folder / "60s.method").write_text(json.dumps(METHOD))
    (folder / "Snapshot.tuning").write_text(TUNING)
    info = json.loads((folder / "run.info").read_text())
    info["SegmentInfo"][0]["Blanker1EdgeTimesNs"] = [edge(45.0), edge(50.0)]
    (folder / "run.info").write_text(json.dumps(info))
    autoblank(folder, [(100, [(100.0, 110.0)]), (600, None)])
