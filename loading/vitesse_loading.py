"""Loading data from Nu Instruments."""
import gzip
import json
import logging
from pathlib import Path
from typing import BinaryIO, Generator

import numpy as np
import numpy.lib.recfunctions as rfn
from scipy.special import gammainc

from loading.nu_autoblank import closed_windows

_itk_log = logging.getLogger("IsotopeTrack.loading.vitesse_loading")

logger = logging.getLogger(__name__)


def open_nu_binary(path: Path) -> BinaryIO:
    """
    Open a Nu binary file, transparently decompressing gzip if needed.
    Uncompressed files are returned as-is,
    so both formats are supported.

    Args:
        path (Path): Path to the binary file

    Returns:
        BinaryIO: Readable binary file object
    """
    fp = path.open("rb")
    magic = fp.read(2)
    fp.seek(0)
    if magic == b"\x1f\x8b":
        return gzip.open(fp, "rb")
    return fp


def is_nu_run_info_file(path: Path) -> bool:
    """
    Check if file exists and is called 'run.info'.

    Args:
        path (Path): Path to check

    Returns:
        bool: True if file exists and is named 'run.info'
    """
    if not path.exists() or path.name != "run.info":
        return False
    return True


def is_nu_directory(path: Path) -> bool:
    """
    Check if path is a directory containing 'run.info' and 'integrated.index'.

    Args:
        path (Path): Path to check

    Returns:
        bool: True if valid Nu directory
    """
    if not path.is_dir() or not path.exists():
        return False
    if not path.joinpath("run.info").exists():
        return False
    if not path.joinpath("integrated.index").exists():
        return False
    return True


def expand_nu_run_folders(selected_paths) -> list[str]:
    """
    Expand selected folders into Nu run folders, descending into sample subfolders.

    A selected folder that holds a run.info file is kept as is. Otherwise it is
    treated as a parent run folder and each immediate subfolder holding a
    run.info file becomes a separate sample. A parent without any such
    subfolder is returned unchanged so the caller's own validation still
    reports it.

    Args:
        selected_paths (list): Folder paths chosen by the user

    Returns:
        list[str]: Folder paths, each pointing to a single Nu sample
    """
    expanded = []
    for selected in selected_paths:
        path = Path(selected)
        if (path / "run.info").exists():
            expanded.append(str(path))
            continue
        children = []
        if path.is_dir():
            children = [str(c) for c in sorted(path.iterdir())
                        if c.is_dir() and (c / "run.info").exists()]
        expanded.extend(children or [str(path)])
    return expanded


def read_run_info(folder) -> dict | None:
    """Read the ``run.info`` file of a Nu run folder.

    Args:
        folder (str | Path): Nu run folder.

    Returns:
        dict | None: The run information, None when it cannot be read.
    """
    path = Path(folder) / "run.info"
    try:
        with open(path, encoding="utf-8", errors="replace") as fp:
            info = json.load(fp)
    except (OSError, ValueError) as exc:
        _itk_log.warning("Could not read %s: %s", path, exc)
        return None
    return info if isinstance(info, dict) else None


def acquisition_summary(run_info: dict | None) -> dict | None:
    """Dwell time, accumulations, cycles and length of a run, from its run info.

    Nu ``run.info`` files give the acquisition period of the first segment,
    the accumulations (``NumAccumulations1`` × ``NumAccumulations2``), the
    cycles written and the number of points; data and TOFWERK files carry
    the same keys once loaded, without the cycles.

    Args:
        run_info (dict | None): Run information.

    Returns:
        dict | None: ``dwell_ms``, ``acc1``, ``acc2``, ``cycles`` (int or
        None), ``duration_s`` (float or None); None when the dwell time
        cannot be told.
    """
    if not run_info:
        return None
    try:
        period_ns = float(run_info["SegmentInfo"][0]["AcquisitionPeriodNs"])
        acc1 = int(run_info.get("NumAccumulations1", 1) or 1)
        acc2 = int(run_info.get("NumAccumulations2", 1) or 1)
    except (KeyError, IndexError, TypeError, ValueError):
        dwell_ms = run_info.get("DwellTimeMs")
        if not dwell_ms:
            return None
        return {"dwell_ms": float(dwell_ms), "acc1": 1, "acc2": 1,
                "cycles": None, "duration_s": None}
    dwell_s = period_ns * 1e-9 * acc1 * acc2
    cycles = run_info.get("CyclesWritten")
    points = run_info.get("TotalAcquisitions")
    return {
        "dwell_ms": dwell_s * 1e3,
        "acc1": acc1,
        "acc2": acc2,
        "cycles": int(cycles) if cycles else None,
        "duration_s": float(points) * dwell_s if points else None,
    }


def run_attenuation(run_info: dict | None) -> list[float]:
    """How many times the ion beam was weakened during a run.

    The attenuator of the Vitesse lets the whole beam through (1) or weakens
    it 35 or 1000 times. The counts of two runs can only be compared when
    this value is the same.

    Args:
        run_info (dict | None): Content of ``run.info``.

    Returns:
        list[float]: One value per segment, empty when the run does not say.
    """
    segments = (run_info or {}).get("SegmentInfo") or []
    values = [segment.get("Attenuation") for segment in segments]
    return [float(v) for v in values if isinstance(v, (int, float)) and v > 0]


def acquisition_text(summary: dict | None) -> tuple[str, str]:
    """Short line and tooltip describing a run's acquisition.

    Args:
        summary (dict | None): Output of :func:`acquisition_summary`.

    Returns:
        tuple[str, str]: e.g. ``("dwell 0.204 ms · 8 acc. · 1 cycle · 61.3 s",
        tooltip)``; empty strings without a summary.
    """
    if not summary:
        return "", ""
    acc = summary["acc1"] * summary["acc2"]
    dwell_ms = summary["dwell_ms"]
    dwell = f"{dwell_ms / 1000:.3g} s" if dwell_ms >= 100 else f"{dwell_ms:.3g} ms"
    parts = [f"dwell {dwell}", f"{acc:,} acc."]
    cycles = summary.get("cycles")
    if cycles:
        parts.append(f"{cycles} cycle{'s' if cycles != 1 else ''}"
                     + (" (joined)" if cycles > 1 else ""))
    if summary.get("duration_s"):
        parts.append(f"{summary['duration_s']:.1f} s")
    tip = (f"Dwell time: {summary['dwell_ms']:.4f} ms\n"
           f"Accumulations: {acc:,}"
           + (f" ({summary['acc1']:,} × {summary['acc2']:,})" if summary['acc2'] != 1 else ""))
    if cycles:
        tip += f"\nCycles: {cycles}"
        if cycles > 1:
            tip += " — joined end to end into one signal"
    if summary.get("duration_s"):
        tip += f"\nRun length: {summary['duration_s']:.1f} s"
    return " · ".join(parts), tip


def blank_nu_signal_data(
    autob_events: list[np.ndarray],
    signals: np.ndarray,
    masses: np.ndarray,
    num_acc: int,
    start_coef: tuple[float, float],
    end_coef: tuple[float, float],
    lengths: dict[int, int],
) -> np.ndarray:
    """
    Take out the points of the masses that the autoblanker closed.

    They are no numbers (NaN) afterwards, so that they do not count as a time
    without particles, see :func:`core.detection.exclusions.closed_ranges`.

    Args:
        autob_events (list[np.ndarray]): List of events from read_nu_autob_binary
        signals (np.ndarray): Signals from get_signals_from_nu_data, changed in place
        masses (np.ndarray): 1D array of masses from get_masses_from_nu_data
        num_acc (int): Number of accumulations per acquisition
        start_coef (tuple[float, float]): 'BlMassCalStartCoef'
        end_coef (tuple[float, float]): 'BlMassCalEndCoef'
        lengths (dict[int, int]): Points of each cycle, from get_cycle_lengths

    Returns:
        np.ndarray: The signals
    """
    starts, start = {}, 0
    for cycle, length in lengths.items():
        starts[cycle] = start
        start += length
    for closed in closed_windows(autob_events, num_acc, start_coef, end_coef, lengths):
        if closed.cycle not in starts:
            continue
        begin, length = starts[closed.cycle], lengths[closed.cycle]
        low, high = np.searchsorted(masses, closed.low), np.searchsorted(masses, closed.high, "right")
        signals[begin + closed.first:begin + min(closed.end, length), low:high] = np.nan
    return signals


def collect_nu_autob_data(
    root: Path,
    index: list[dict],
    cyc_number: int | None = None,
    seg_number: int | None = None,
) -> list[np.ndarray]:
    """
    Collect Nu autoblank data from multiple files.

    Args:
        root (Path): Root directory path
        index (list[dict]): List of index dictionaries
        cyc_number (int | None): Cycle number to filter, or None for all
        seg_number (int | None): Segment number to filter, or None for all

    Returns:
        list[np.ndarray]: List of autoblank event arrays
    """
    autobs = []
    for idx in index:
        autob_path = root.joinpath(f"{idx['FileNum']}.autob")
        if autob_path.exists():
            events = read_nu_autob_binary(
                autob_path,
                idx["FirstCycNum"],
                idx["FirstSegNum"],
                idx["FirstAcqNum"],
            )
            if cyc_number is not None:
                events = [ev for ev in events if ev["cyc_number"] == cyc_number]
            if seg_number is not None:
                events = [ev for ev in events if ev["seg_number"] == seg_number]
            autobs.extend(events)
        else:
            logger.warning(
                f"collect_nu_autob_data: missing autob {idx['FileNum']}, skipping"
            )
    return autobs


def collect_nu_integ_data(
    root: Path,
    index: list[dict],
    cyc_number: int | None = None,
    seg_number: int | None = None,
    progress_callback=None,
) -> list[np.ndarray]:
    """
    Collect Nu integrated data from multiple files.

    Args:
        root (Path): Root directory path
        index (list[dict]): List of index dictionaries
        cyc_number (int | None): Cycle number to filter, or None for all
        seg_number (int | None): Segment number to filter, or None for all
        progress_callback (callable | None): Called with a 0..1 fraction after
            each integ file is read, so callers can report read progress that
            is proportional to the number of .integ files.

    Returns:
        list[np.ndarray]: List of integrated data arrays
    """
    integs = []
    total = max(1, len(index))
    for file_pos, idx in enumerate(index):
        integ_path = root.joinpath(f"{idx['FileNum']}.integ")
        if integ_path.exists():
            data = read_nu_integ_binary(
                integ_path,
                idx["FirstCycNum"],
                idx["FirstSegNum"],
                idx["FirstAcqNum"],
            )
            if cyc_number is not None:
                data = data[data["cyc_number"] == cyc_number]
            if seg_number is not None:
                data = data[data["seg_number"] == seg_number]
            if data.size > 0:
                integs.append(data)
        else:
            logger.warning(
                f"collect_nu_integ_data: missing integ {idx['FileNum']}, skipping"
            )
        if progress_callback is not None:
            try:
                progress_callback((file_pos + 1) / total)
            except Exception:
                _itk_log.exception("Handled exception in collect_nu_integ_data")
    return integs


def get_dwelltime_from_info(info: dict) -> float:
    """
    Read the dwell time (total acquisition time) from run.info.

    Rounds to the nearest nanosecond.

    Args:
        info (dict): Dictionary of parameters from read_nu_directory

    Returns:
        float: Dwell time in seconds
    """
    seg = info["SegmentInfo"][0]
    acqtime = seg["AcquisitionPeriodNs"] * 1e-9
    accumulations = info["NumAccumulations1"] * info["NumAccumulations2"]
    return np.around(acqtime * accumulations, 9)


def get_cycle_lengths(integs: list[np.ndarray], num_acc: int) -> dict[int, int]:
    """
    Points of each cycle of a run.

    Args:
        integs (list[np.ndarray]): List of data from read_integ_binary
        num_acc (int): Number of accumulations per acquisition

    Returns:
        dict[int, int]: Number of points by number of the cycle, in order
    """
    last = {}
    for integ in integs:
        for cycle in np.unique(integ["cyc_number"]):
            highest = int(integ["acq_number"][integ["cyc_number"] == cycle].max())
            last[int(cycle)] = max(last.get(int(cycle), 0), highest)
    return {cycle: last[cycle] // num_acc for cycle in sorted(last)}


def get_signals_from_nu_data(integs: list[np.ndarray], num_acc: int) -> np.ndarray:
    """
    Convert signals from integ data to counts.

    Vectorized placement per-chunk — processes each integ array with
    NumPy index math and writes directly into the output.

    Args:
        integs (list[np.ndarray]): List of data from read_integ_binary
        num_acc (int): Number of accumulations per acquisition

    Returns:
        np.ndarray: Signals in counts
    """
    lengths = get_cycle_lengths(integs, num_acc)
    cycle_offsets, signal_length = {}, 0
    for cycle, length in lengths.items():
        cycle_offsets[cycle] = signal_length
        signal_length += length

    signal_width = integs[0]["result"]["signal"].shape[1] if integs[0].size > 0 else 0
    signals = np.full((signal_length, signal_width), np.nan, dtype=np.float32)

    for integ in integs:
        if integ.size == 0:
            continue

        acq_indices = (integ["acq_number"] // num_acc).astype(np.int64) - 1

        offsets = np.empty(len(integ), dtype=np.int64)
        for cycle, offset in cycle_offsets.items():
            offsets[integ["cyc_number"] == cycle] = offset

        target_indices = acq_indices + offsets

        valid = (target_indices >= 0) & (target_indices < signal_length)
        if np.all(valid):
            signals[target_indices] = integ["result"]["signal"]
        else:
            signals[target_indices[valid]] = integ["result"]["signal"][valid]

    return signals


def get_masses_from_nu_data(
    integ: np.ndarray, cal_coef: tuple[float, float], segment_delays: dict[int, float]
) -> np.ndarray:
    """
    Convert Nu peak centers into masses.

    Args:
        integ (np.ndarray): Data from read_integ_binary
        cal_coef (tuple[float, float]): Calibration coefficients from run.info 'MassCalCoefficients'
        segment_delays (dict[int, float]): Dictionary of segment numbers and delays from SegmentInfo

    Returns:
        np.ndarray: 2D array of masses
    """
    delays = np.zeros(max(segment_delays.keys()))
    for k, v in segment_delays.items():
        delays[k - 1] = v
    delays = np.atleast_1d(delays[integ["seg_number"] - 1])

    masses = (integ["result"]["center"] * 0.5) + delays[:, None]
    return (cal_coef[0] + masses * cal_coef[1]) ** 2


def read_nu_autob_binary(
    path: Path,
    first_cyc_number: int | None = None,
    first_seg_number: int | None = None,
    first_acq_number: int | None = None,
) -> list[np.ndarray]:
    """
    Read Nu autoblank binary file.

    Supports both plain and gzip-compressed '.autob' files.

    Args:
        path (Path): Path to .autob file
        first_cyc_number (int | None): Expected first cycle number
        first_seg_number (int | None): Expected first segment number
        first_acq_number (int | None): Expected first acquisition number

    Returns:
        list[np.ndarray]: List of autoblank event arrays
    """
    def autob_dtype(size: int) -> np.dtype:
        """
        Build the numpy dtype for an autoblank event.

        Args:
            size (int): Number of edges in the event

        Returns:
            np.dtype: Structured dtype for the event
        """
        return np.dtype(
            [
                ("cyc_number", np.uint32),
                ("seg_number", np.uint32),
                ("acq_number", np.uint32),
                ("trig_start_time", np.uint32),
                ("trig_end_time", np.uint32),
                ("type", np.uint8),
                ("num_edges", np.int32),
                ("edges", np.uint32, size),
            ]
        )

    def read_autob_events(fp: BinaryIO) -> Generator[np.ndarray, None, None]:
        """
        Yield autoblank events from an open binary file object.

        Args:
            fp (BinaryIO): Open binary file object

        Yields:
            np.ndarray: Single autoblank event array
        """
        while fp:
            data = fp.read(4 + 4 + 4 + 4 + 4 + 1 + 4)
            if not data:
                return
            size = int.from_bytes(data[-4:], "little")
            autob = np.empty(1, dtype=autob_dtype(size))
            autob.data.cast("B")[: len(data)] = data
            if size > 0:
                autob["edges"] = np.frombuffer(fp.read(size * 4), dtype=np.uint32)
            yield autob

    with open_nu_binary(path) as fp:
        autob_events = list(read_autob_events(fp))

    return autob_events


def read_nu_integ_binary(
    path: Path,
    first_cyc_number: int | None = None,
    first_seg_number: int | None = None,
    first_acq_number: int | None = None,
) -> np.ndarray:
    """
    Read Nu integrated binary file.

    Supports both plain and gzip-compressed '.integ' files.

    Args:
        path (Path): Path to .integ file
        first_cyc_number (int | None): Expected first cycle number
        first_seg_number (int | None): Expected first segment number
        first_acq_number (int | None): Expected first acquisition number

    Returns:
        np.ndarray: Integrated data array
    """
    def integ_dtype(size: int) -> np.dtype:
        """
        Build the numpy dtype for an integrated data record.

        Args:
            size (int): Number of integration results per record

        Returns:
            np.dtype: Structured dtype for the record
        """
        data_dtype = np.dtype(
            {
                "names": ["center", "signal"],
                "formats": [np.float32, np.float32],
                "itemsize": 4 + 4 + 4 + 1,
            }
        )
        return np.dtype(
            [
                ("cyc_number", np.uint32),
                ("seg_number", np.uint32),
                ("acq_number", np.uint32),
                ("num_results", np.uint32),
                ("result", data_dtype, size),
            ]
        )

    with open_nu_binary(path) as fp:
        cyc_number = int.from_bytes(fp.read(4), "little")
        if first_cyc_number is not None and cyc_number != first_cyc_number:
            raise ValueError("read_integ_binary: incorrect FirstCycNum")
        seg_number = int.from_bytes(fp.read(4), "little")
        if first_seg_number is not None and seg_number != first_seg_number:
            raise ValueError("read_integ_binary: incorrect FirstSegNum")
        acq_number = int.from_bytes(fp.read(4), "little")
        if first_acq_number is not None and acq_number != first_acq_number:
            raise ValueError("read_integ_binary: incorrect FirstAcqNum")
        num_results = int.from_bytes(fp.read(4), "little")
        fp.seek(0)

        return np.frombuffer(fp.read(), dtype=integ_dtype(num_results))


def read_nu_directory(
    path: str | Path,
    max_integ_files: int | None = None,
    autoblank: bool = True,
    cycle: int | None = None,
    segment: int | None = None,
    raw: bool = False,
    progress_callback=None,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """
    Read the Nu Instruments raw data directory, returning data and run info.

    Directory must contain 'run.info', 'integrated.index' and at least one '.integ'
    file. Data is read from '.integ' files listed in the 'integrated.index' and
    are checked for correct starting cycle, segment and acquisition numbers.
    Both plain and gzip-compressed '.integ' and '.autob' files are supported.

    Args:
        path (str | Path): Path to data directory
        max_integ_files (int | None): Maximum number of files to read
        autoblank (bool): Apply autoblanking to overrange regions
        cycle (int | None): Limit import to cycle
        segment (int | None): Limit import to segment
        raw (bool): Return raw ADC counts
        progress_callback (callable | None): Called with a 0..1 fraction as the
            read proceeds. Most of the range tracks the .integ files; the tail
            covers signal assembly and autoblanking.

    Returns:
        tuple: (masses, signals, run_info) where:
            - masses (np.ndarray): Masses from first acquisition
            - signals (np.ndarray): Signals in counts
            - run_info (dict): Dictionary of parameters from run.info
    """
    path = Path(path)
    if not is_nu_directory(path):
        raise ValueError("read_nu_directory: missing 'run.info' or 'integrated.index'")

    with path.joinpath("run.info").open("r", encoding="utf-8", errors="replace") as fp:
        run_info = json.load(fp)
    with path.joinpath("autob.index").open("r", encoding="utf-8", errors="replace") as fp:
        autob_index = json.load(fp)
    with path.joinpath("integrated.index").open("r", encoding="utf-8", errors="replace") as fp:
        integ_index = json.load(fp)

    if max_integ_files is not None:
        integ_index = integ_index[:max_integ_files]

    segment_delays = {
        s["Num"]: s["AcquisitionTriggerDelayNs"] for s in run_info["SegmentInfo"]
    }

    accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]

    def _integ_progress(frac):
        """
        Scale integ read progress into the 0..0.85 range.

        Args:
            frac (float): Fraction of integ files read (0..1)
        """
        if progress_callback is not None:
            try:
                progress_callback(frac * 0.85)
            except Exception:
                _itk_log.exception("Handled exception in _integ_progress")

    integs = collect_nu_integ_data(
        path, integ_index, cyc_number=cycle, seg_number=segment,
        progress_callback=_integ_progress,
    )
    masses = get_masses_from_nu_data(
        integs[0], run_info["MassCalCoefficients"], segment_delays
    )[0]
    signals = get_signals_from_nu_data(integs, accumulations)
    lengths = get_cycle_lengths(integs, accumulations)
    del integs
    if progress_callback is not None:
        try:
            progress_callback(0.93)
        except Exception:
            _itk_log.exception("Handled exception in read_nu_directory")

    if not raw:
        signals /= run_info["AverageSingleIonArea"]

    if autoblank:
        autobs = collect_nu_autob_data(
            path, autob_index, cyc_number=cycle, seg_number=segment
        )
        signals = blank_nu_signal_data(
            autobs,
            signals,
            masses,
            accumulations,
            run_info["BlMassCalStartCoef"],
            run_info["BlMassCalEndCoef"],
            lengths,
        )

    if progress_callback is not None:
        try:
            progress_callback(1.0)
        except Exception:
            _itk_log.exception("Handled exception in read_nu_directory")

    return masses, signals, run_info


def select_nu_signals(
    masses: np.ndarray,
    signals: np.ndarray,
    selected_masses: dict[str, float],
    max_mass_diff: float = 0.1,
) -> np.ndarray:
    """
    Reduce signals to the isotopes in selected_masses.

    'masses' must be sorted.

    Args:
        masses (np.ndarray): Masses from read_nu_directory
        signals (np.ndarray): Signals from read_nu_directory
        selected_masses (dict[str, float]): Dictionary of isotope name to mass
        max_mass_diff (float): Maximum difference (Da) from mass to allow

    Returns:
        np.ndarray: Structured array of signals

    Raises:
        ValueError: If the smallest mass difference from 'selected_masses' is
            greater than 'max_mass_diff'
    """
    def find_closest_idx(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """
        Find indices of the closest values of x for each value in y.

        Args:
            x (np.ndarray): Sorted array to search in
            y (np.ndarray): Values to search for

        Returns:
            np.ndarray: Indices of closest values
        """
        idx = np.searchsorted(x, y, side="left")
        prev_less = np.abs(y - x[np.maximum(idx - 1, 0)]) < np.abs(
            y - x[np.minimum(idx, len(x) - 1)]
        )
        prev_less = (idx == len(x)) | prev_less
        idx[prev_less] -= 1
        return idx

    assert np.all(masses[:-1] <= masses[1:])

    selected = np.fromiter(selected_masses.values(), dtype=np.float32)
    idx = find_closest_idx(masses, selected)

    diffs = np.abs(masses[idx] - selected)

    if np.any(diffs > max_mass_diff):
        raise ValueError(
            "select_nu_signals: could not find mass closer than 'max_mass_diff'"
        )

    dtype = np.dtype(
        {
            "names": list(selected_masses.keys()),
            "formats": [np.float32 for _ in idx],
        }
    )
    return rfn.unstructured_to_structured(signals[:, idx], dtype=dtype)


def single_ion_distribution(
    counts: np.ndarray, bins: str | int | np.ndarray = "auto"
) -> np.ndarray:
    """
    Calculate the single ion distribution from calibration data.

    SIA is calculated as an average of all isotopes with a >1e-5 and <1e-3
    chance of containing a two ion event.

    Args:
        counts (np.ndarray): Raw ADC counts
        bins (str | int | np.ndarray): Binning of histogram, see np.histogram_bin_edges

    Returns:
        np.ndarray: Array of stacked bin centers and counts
    """
    pzeros = np.count_nonzero(counts, axis=0) / counts.shape[0]

    poi2 = gammainc(3, pzeros)

    x = counts[:, (poi2 > 1e-5) & (poi2 < 1e-3)]

    hist, bins = np.histogram(x[x > 0], bins=bins)
    return np.stack(((bins[1:] + bins[:-1]) / 2.0, hist), axis=1)