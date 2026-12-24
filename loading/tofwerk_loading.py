"""Loading data from TOFWERK ICP-ToF."""
from pathlib import Path

import h5py
import numpy as np
import numpy.lib.recfunctions as rfn
import logging
_itk_log = logging.getLogger("IsotopeTrack.loading.tofwerk_loading")

READ_BLOCK_BYTES = 16 * 1024 * 1024
"""Signals read from a file at a time."""


def is_tofwerk_file(path: Path) -> bool:
    """
    Check if a file is a TOFWERK file.
    
    Args:
        path (Path): Path to file to check
        
    Returns:
        bool: True if file is TOFWERK format, False otherwise
    """
    if not path.exists():
        return False
    if not path.suffix.lower() == ".h5":
        return False
    return True


def calibrate_index_to_mass(
    indices: np.ndarray, mode: int, p: list[float]
) -> np.ndarray:
    """
    Calibrate sample indices to mass / charge.

    Args:
        indices (np.ndarray): Array of sample indices
        mode (int): Mode from /FullSpectra/MassCalibMode
        p (list[float]): Coefficients from /FullSpectra/MassCalibration p_

    Returns:
        np.ndarray: Calibrated masses
    """
    match mode:
        case 0:
            return np.square((indices - p[1]) / p[0])
        case 1:
            return np.square(p[0] / (indices - p[1]))
        case 2:
            return np.power((indices - p[1]) / p[0], 1.0 / p[2])
        case 3:
            raise ValueError("perform_mass_calibration: mode 3 not supported.")
        case 4:
            raise ValueError("perform_mass_calibration: mode 4 not supported.")
        case 5:
            return p[0] * np.square(indices) + p[2]
        case _:
            raise ValueError(f"perform_mass_calibration: unknown mode {mode}.")


def calibrate_mass_to_index(
    masses: np.ndarray, mode: int, p: list[float]
) -> np.ndarray:
    """
    Calibrate mass / charge to sample indices.

    Args:
        masses (np.ndarray): Array of masses
        mode (int): Mode from /FullSpectra/MassCalibMode
        p (list[float]): Coefficients from /FullSpectra/MassCalibration p_

    Returns:
        np.ndarray: Sample indices
    """
    match mode:
        case 0:
            idx = p[0] * np.sqrt(masses) + p[1]
        case 1:
            idx = p[0] / np.sqrt(masses) + p[1]
        case 2:
            idx = p[0] * np.power(masses, p[2]) + p[1]
        case 3:
            raise ValueError("perform_mass_calibration: mode 3 not supported.")
        case 4:
            raise ValueError("perform_mass_calibration: mode 4 not supported.")
        case 5:
            idx = np.sqrt(masses - p[2] / p[0])
        case _:
            raise ValueError(f"perform_mass_calibration: unknown mode {mode}.")

    return np.around(idx, 0).astype(np.uint32)


def factor_extraction_to_acquisition(h5: h5py._hl.files.File) -> float:
    """
    Calculate factor for extraction to acquisition conversion.
    
    Args:
        h5 (h5py._hl.files.File): Opened h5 file
        
    Returns:
        float: Extraction to acquisition conversion factor
    """
    return float(
        h5.attrs["NbrWaveforms"][0]
        * h5.attrs["NbrBlocks"][0]
        * h5.attrs["NbrMemories"][0]
        * h5.attrs["NbrCubes"][0]
    )


def tofwerk_analysis_time(path) -> str | None:
    """Start of the acquisition of a TOFWERK file.

    Args:
        path (str | Path): TOFWERK .h5 file.

    Returns:
        str | None: ISO text with the time zone, or None when it is not in the file.
    """
    from loading.tofwerk_tuning import analysis_time
    try:
        with h5py.File(path, "r") as h5:
            return analysis_time(h5)
    except OSError:
        _itk_log.exception("Could not read the analysis time of %s", path)
        return None


def tofwerk_acquisition_summary(path) -> dict | None:
    """Dwell time, averaged extractions and run length of a TOFWERK file.

    Reads only the file's attributes and the shape of its peak data, so it
    is quick. Uses the same dwell time as :func:`read_tofwerk_file`:
    TofPeriod × the extractions averaged per point. TOFWERK files have no
    cycles.

    Args:
        path (str | Path): TOFWERK .h5 file.

    Returns:
        dict | None: Same keys as
        :func:`loading.vitesse_loading.acquisition_summary`, or None when the
        file cannot be read.
    """
    try:
        with h5py.File(path, "r") as h5:
            acc = factor_extraction_to_acquisition(h5)
            dwell_s = float(h5["TimingData"].attrs["TofPeriod"][0]) * 1e-9 * acc
            points = None
            if "PeakData" in h5 and "PeakData" in h5["PeakData"]:
                shape = h5["PeakData"]["PeakData"].shape
                points = int(np.prod(shape[:-1])) if len(shape) > 1 else None
    except (OSError, KeyError, IndexError, ValueError):
        _itk_log.exception("Could not read the acquisition of %s", path)
        return None
    return {
        "dwell_ms": dwell_s * 1e3,
        "acc1": int(round(acc)),
        "acc2": 1,
        "cycles": None,
        "duration_s": points * dwell_s if points else None,
    }


def integrate_tof_data(
    h5: h5py._hl.files.File, idx: np.ndarray | None = None, progress_callback=None
) -> np.ndarray:
    """
    Integrate TofData to recreate PeakData.
    
    Returned data is in ions/extraction for compatibility with PeakData, it can be
    converted to ions/acquisition by via * factor_extraction_to_acquisition.
    Integration is summing from int(lower index limit) + 1 to int(upper index limit).

    Reads TofData in chunks for better throughput than row-by-row.

    Args:
        h5 (h5py._hl.files.File): Opened h5 file
        idx (np.ndarray | None): Only integrate these peak idx, or None for all
        progress_callback (callable | None): Called with a 0..1 fraction after
            each chunk of TofData is integrated, so callers can report progress
            proportional to the amount of data read.

    Returns:
        np.ndarray: Data equivalent to PeakData
    """
    tof_data = h5["FullSpectra"]["TofData"]
    peak_table = h5["PeakData"]["PeakTable"]

    if idx is None:
        idx = np.arange(peak_table.shape[0])
    idx = np.asarray(idx)

    mode = h5["FullSpectra"].attrs["MassCalibMode"][0]
    ps = [
        h5["FullSpectra"].attrs["MassCalibration p1"][0],
        h5["FullSpectra"].attrs["MassCalibration p2"][0],
    ]
    if mode in [2, 5]:
        ps.append(h5["FullSpectra"].attrs["MassCalibration p3"][0])

    lower = calibrate_mass_to_index(
        peak_table["lower integration limit"][idx], mode, ps
    )
    upper = calibrate_mass_to_index(
        peak_table["upper integration limit"][idx], mode, ps
    )
    indicies = np.stack((lower, upper + 1), axis=1)

    n_samples = tof_data.shape[0]
    peaks = np.empty((*tof_data.shape[:-1], lower.size), dtype=np.float32)

    chunk_size = max(1, min(512, n_samples))
    for start in range(0, n_samples, chunk_size):
        end = min(start + chunk_size, n_samples)
        chunk = tof_data[start:end]
        peaks[start:end] = np.add.reduceat(
            chunk, indicies.flat, axis=-1
        )[..., ::2]
        if progress_callback is not None:
            try:
                progress_callback(end / max(1, n_samples))
            except Exception:
                _itk_log.exception("Handled exception in integrate_tof_data")
    chunk = None  

    scale_factor = float(
        (h5["FullSpectra"].attrs["SampleInterval"][0] * 1e9)
        / h5["FullSpectra"].attrs["Single Ion Signal"][0]
        / factor_extraction_to_acquisition(h5)
    )

    return peaks * scale_factor


def read_tofwerk_masses(path: Path | str) -> np.ndarray:
    """Masses of the peaks in a TOFWERK file, without reading its signals.

    Args:
        path (Path | str): TOFWERK .h5 file.

    Returns:
        np.ndarray: One mass per peak, in the order of the PeakTable.

    Raises:
        ValueError: The file gives no mass, and a peak's label is no number.
    """
    with h5py.File(path, "r") as h5:
        return peak_masses(h5["PeakData"]["PeakTable"][:])


def peak_masses(table: np.ndarray) -> np.ndarray:
    """Masses in a PeakTable, from the labels in files that have no mass column.

    Args:
        table (np.ndarray): Rows of the PeakTable.

    Returns:
        np.ndarray: One mass per row.
    """
    if "mass" in table.dtype.names:
        return table["mass"]
    return np.array([float(label.decode() if isinstance(label, bytes) else label)
                     for label in table["label"]])


def _read_peak_data(peaks, idx: np.ndarray, progress_callback=None) -> np.ndarray:
    """Read some peaks of the PeakData block by block.

    HDF5 answers one reader at a time, so a single large read makes every
    other one wait, even a small one of the window.

    Args:
        peaks (h5py.Dataset): Data with the peaks along the last axis.
        idx (np.ndarray): Peaks to keep.
        progress_callback (callable | None): Called with a 0..1 fraction
            after each block.

    Returns:
        np.ndarray: The data of these peaks.
    """
    rows = peaks.shape[0]
    chunk = peaks.chunks[0] if peaks.chunks else 1
    row_bytes = max(1, int(np.prod(peaks.shape[1:])) * peaks.dtype.itemsize)
    step = chunk * max(1, READ_BLOCK_BYTES // (row_bytes * chunk))
    whole = np.array_equal(idx, np.arange(peaks.shape[-1]))
    data = np.empty((*peaks.shape[:-1], len(idx)), dtype=peaks.dtype)
    for start in range(0, rows, step):
        end = min(start + step, rows)
        block = peaks[start:end]
        data[start:end] = block if whole else block[..., idx]
        if progress_callback is not None:
            progress_callback(end / rows)
    return data


def read_tofwerk_file(
    path: Path | str, idx: np.ndarray | None = None, progress_callback=None
) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Read a TOFWERK TofDaq .hdf file and return peak data and peak info.

    Args:
        path (Path | str): Path to .hdf archive
        idx (np.ndarray | None): Limit extraction to these idx, or None for all
        progress_callback (callable | None): Called with a 0..1 fraction as the
            data is read.

    Returns:
        tuple: (data, info, dwell_time) where:
            - data (np.ndarray): Structured array of peak data in ions/acquisition
            - info (np.ndarray): Information from the PeakTable
            - dwell_time (float): Dwell time in seconds
    """
    path = Path(path)

    with h5py.File(path, "r") as h5:
        if idx is None:
            idx = np.arange(h5["PeakData"]["PeakTable"].shape[0])
        idx = np.asarray(idx)

        if "PeakData" in h5["PeakData"]:
            data = _read_peak_data(h5["PeakData"]["PeakData"], idx, progress_callback)
        else:
            data = integrate_tof_data(h5, idx=idx, progress_callback=progress_callback)

        data *= factor_extraction_to_acquisition(h5)
        info = h5["PeakData"]["PeakTable"][idx]
        dwell = (
            float(h5["TimingData"].attrs["TofPeriod"][0])
            * 1e-9
            * factor_extraction_to_acquisition(h5)
        )

    if progress_callback is not None:
        try:
            progress_callback(1.0)
        except Exception:
            _itk_log.exception("Handled exception in read_tofwerk_file")

    names = [x.decode() for x in info["label"]]
   
    data = rfn.unstructured_to_structured(data.reshape(-1, data.shape[-1]), names=names)
    del names  

    return data, info, dwell

def read_tofwerk_spectrum(path) -> dict | None:
    """Read the summed spectrum of a TOFWERK file for the Spectrum view.

    TOFWERK writes the spectrum of the whole run (``FullSpectra/SumSpectrum``,
    summed over every extraction) with its calibrated mass axis, so nothing
    has to be rebuilt as for Nu runs. The integration windows come from the
    PeakTable, and one ion corresponds to ``Single Ion Signal`` divided by
    the sample interval in ns, the same unit as Nu's ``AverageSingleIonArea``.

    Args:
        path (str | Path | None): TOFWERK .h5 file.

    Returns:
        dict | None: ``spectrum``, ``n_snapshots`` (extractions summed),
        ``masses``, ``windows`` (``(start, end, mass)`` per peak),
        ``single_ion_area`` and ``source`` ('tofwerk'), or None when the file
        has no full spectrum.
    """
    if not path or not str(path).lower().endswith(".h5") or not Path(path).is_file():
        return None
    try:
        with h5py.File(path, "r") as h5:
            if "FullSpectra" not in h5 or "MassAxis" not in h5["FullSpectra"]:
                return None
            full = h5["FullSpectra"]
            masses = np.asarray(full["MassAxis"][:], dtype=np.float64)
            if "SumSpectrum" in full:
                spectrum = np.asarray(full["SumSpectrum"][:], dtype=np.float64)
            elif "TofData" in full:
                tof = full["TofData"]
                spectrum = np.zeros(tof.shape[-1], dtype=np.float64)
                for i in range(tof.shape[0]):
                    spectrum += np.asarray(tof[i], dtype=np.float64).reshape(-1, tof.shape[-1]).sum(axis=0)
            else:
                return None
            if spectrum.size != masses.size or spectrum.size == 0:
                return None
            sis = float(full.attrs["Single Ion Signal"][0]) if "Single Ion Signal" in full.attrs else None
            interval_ns = float(full.attrs["SampleInterval"][0]) * 1e9 if "SampleInterval" in full.attrs else None
            single_ion_area = sis / interval_ns if sis and interval_ns else None
            windows = []
            if "PeakData" in h5 and "PeakTable" in h5["PeakData"]:
                table = h5["PeakData"]["PeakTable"][:]
                names = table.dtype.names or ()
                if {"mass", "lower integration limit", "upper integration limit"} <= set(names):
                    windows = [(float(r["lower integration limit"]), float(r["upper integration limit"]),
                                float(r["mass"])) for r in table]
            points = 1
            if "PeakData" in h5 and "PeakData" in h5["PeakData"]:
                shape = h5["PeakData"]["PeakData"].shape
                points = int(np.prod(shape[:-1])) if len(shape) > 1 else 1
            elif "TofData" in full:
                points = int(np.prod(full["TofData"].shape[:-1]))
            extractions = int(round(factor_extraction_to_acquisition(h5) * points))
    except (OSError, KeyError, IndexError, ValueError):
        _itk_log.exception("Could not read the spectrum of %s", path)
        return None
    return {
        "spectrum": spectrum.astype(np.float32),
        "n_snapshots": extractions,
        "masses": masses.astype(np.float32),
        "windows": windows,
        "single_ion_area": single_ion_area,
        "source": "tofwerk",
    }
