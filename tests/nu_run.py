"""Writes small Nu Vitesse run folders for the tests."""

import json

import numpy as np

MASSES = (47.948, 55.935, 106.905, 196.967)
"""Measured m/z of every run, as the instrument reports them."""

_SLOPE = 1e-3


def write_run(root, name, points=2000, files=4, masses=MASSES, seed=0):
    """Write one run folder with random signals.

    Args:
        root (Path): Folder to create it in.
        name (str): Sample name, also the name of the folder.
        points (int): Acquisitions of the run.
        files (int): Number of ``.integ`` files they are spread over.
        masses (tuple[float]): Measured masses.
        seed (int): Start of the random numbers.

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
    data["acq_number"] = np.arange(1, points + 1)
    data["num_results"] = len(masses)
    data["result"]["center"] = np.sqrt(np.asarray(masses)) / _SLOPE * 2
    data["result"]["signal"] = rng.poisson(2.0, (points, len(masses)))
    index = []
    for number, part in enumerate(np.array_split(data, files)):
        (folder / f"{number}.integ").write_bytes(part.tobytes())
        index.append({"FileNum": number, "FirstCycNum": 1, "FirstSegNum": 1,
                      "FirstAcqNum": int(part["acq_number"][0])})
    (folder / "integrated.index").write_text(json.dumps(index))
    (folder / "autob.index").write_text("[]")
    (folder / "run.info").write_text(json.dumps({
        "SampleName": name, "AnalysisDateTime": "2026-12-01T10:00:00Z",
        "NumAccumulations1": 1, "NumAccumulations2": 1, "AverageSingleIonArea": 1.0,
        "MassCalCoefficients": [0.0, _SLOPE], "BlMassCalStartCoef": [0.0, _SLOPE],
        "BlMassCalEndCoef": [0.0, _SLOPE],
        "SegmentInfo": [{"Num": 1, "AcquisitionTriggerDelayNs": 0.0,
                         "AcquisitionPeriodNs": 50000.0, "AcquisitionCount": points}]}))
    return str(folder)
