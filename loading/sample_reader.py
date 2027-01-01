"""Read samples from Nu Vitesse folders, TOFWERK files and data files.

Nothing here touches a window, so it can run in a worker thread; see
:func:`ui.progress.each_in_background`.
"""

import json
import logging
from pathlib import Path
from typing import NamedTuple

import numpy as np
from numpy.lib.recfunctions import structured_to_unstructured

import loading.tofwerk_loading
import loading.vitesse_loading
from core.model import MassRules, Signals
from loading.instrument_tuning import read_tuning
from loading.nu_blanking import read_nu_blanking
from loading.nu_method import read_nu_method
from loading.spectrum import read_sample_spectrum

_itk_log = logging.getLogger("IsotopeTrack.loading.sample_reader")

DATA_FILE_SUFFIXES = ('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb')
"""Endings of the data files that can be imported, whatever wrote them."""


class SourceLostError(OSError):
    """The folder or file of a sample is gone, as after unplugging a drive.

    Args:
        path (str | Path): Run folder or file.
    """

    def __init__(self, path):
        super().__init__("Its folder or file cannot be reached.")
        self.path = path
        self.sample = None


def source_is_readable(path):
    """Whether the folder or file of a sample can be read now.

    Args:
        path (str | Path): Run folder, TOFWERK file or CSV file.

    Returns:
        bool: True when it exists and opens.
    """
    path = Path(path)
    try:
        if path.is_dir():
            next(path.iterdir(), None)
            return True
        if path.is_file():
            with open(path, "rb") as fp:
                fp.read(1)
            return True
    except OSError:
        _itk_log.exception("Cannot read %s", path)
    return False


def source_kind(path):
    """What kind of sample a path is, told from the path alone.

    Args:
        path (str | Path): Run folder, TOFWERK file or data file.

    Returns:
        str: ``"nu"``, ``"tofwerk"`` or ``"data"``.
    """
    suffix = Path(path).suffix.lower()
    if suffix == ".h5":
        return "tofwerk"
    return "data" if suffix in DATA_FILE_SUFFIXES else "nu"


def _read_masses(path):
    masses = SampleReader.get_masses_only(str(path))
    return None if masses is None else [float(m) for m in masses]


def _read_nu_acquisition(path):
    return loading.vitesse_loading.acquisition_summary(
        loading.vitesse_loading.read_run_info(path))


DETAIL_READERS = {
    "nu": {
        "masses": _read_masses,
        "method_info": read_nu_method,
        "tuning": read_tuning,
        "blanking": read_nu_blanking,
        "acquisition": _read_nu_acquisition,
    },
    "tofwerk": {
        "masses": _read_masses,
        "tuning": read_tuning,
        "acquisition": loading.tofwerk_loading.tofwerk_acquisition_summary,
    },
    "data": {},
}
"""How to read what each kind of sample tells besides its signals, by the
field of :class:`core.model.sample.SampleInfo` it goes to."""


def read_details(path, fields=None):
    """Read what a run folder or file tells about its sample, without the signals.

    Args:
        path (str | Path): Run folder, TOFWERK file or data file.
        fields (Iterable[str] | None): What to read, see
            :data:`DETAIL_READERS`; None for everything.

    Returns:
        dict: ``{field: value}`` of what was found.
    """
    readers = DETAIL_READERS[source_kind(path)]
    found = {}
    for name in readers if fields is None else fields:
        try:
            value = readers[name](path)
        except Exception:
            _itk_log.exception("Could not read the %s of %s", name, path)
            continue
        if value:
            found[name] = value
    return found


def scan_samples(paths, kind, report, only_masses=False):
    """Read what an import needs to know about each new sample, without its signals.

    Args:
        paths (list[str]): Run folders or TOFWERK files.
        kind (str): ``"nu"`` or ``"tofwerk"``.
        report (callable): Called with the index of the path that is read next.
        only_masses (bool): Read the name and the masses, but no other details
            and no spectrum.

    Yields:
        dict: ``path``, ``name``, ``details`` (output of :func:`read_details`),
        ``spectrum``, ``spectrum_read`` and ``error`` of one sample. A folder
        without ``run.info`` is no sample, it has no ``details`` and no
        ``error``.
    """
    for index, path in enumerate(paths):
        report(index)
        found = dict(path=path, name=None, details=None, spectrum=None,
                     spectrum_read=False, error=None)
        try:
            if kind == "nu":
                run_info = Path(path) / "run.info"
                if run_info.exists():
                    with open(run_info, "r", encoding="utf-8", errors="replace") as fp:
                        found["name"] = json.load(fp).get("SampleName", Path(path).name)
            else:
                found["name"] = Path(path).stem
            if found["name"] is not None:
                details = read_details(path, ("masses",) if only_masses else None)
                if not details.get("masses"):
                    raise ValueError("Its masses could not be read.")
                found["details"] = details
        except Exception as exc:
            _itk_log.exception("Could not read %s", path)
            found["error"] = exc
        if kind == "nu" and found["details"] is not None and not only_masses:
            try:
                found["spectrum"] = read_sample_spectrum(path)
                found["spectrum_read"] = True
            except Exception:
                _itk_log.exception("Could not read the resolved spectrum of %s", path)
        yield found


class Job(NamedTuple):
    """What to read of a sample.

    Attributes:
        name (str): Name of the sample.
        path (str | Path): Its run folder, TOFWERK file or data file.
        masses (dict[str, float]): The mass of each isotope to read, by its name.
        setup (dict | None): How to read a data file, see
            :mod:`loading.csv.reader`.
        rules (MassRules): Which measured mass each isotope takes.
    """

    name: str
    path: str | Path
    masses: dict
    setup: dict | None = None
    rules: MassRules = MassRules()


def read_samples(jobs, report):
    """Read the signals of many samples, one after the other.

    Args:
        jobs (list[Job]): The samples.
        report (callable): Called with ``(index, percent)`` of the sample
            that is being read.

    Yields:
        tuple: ``(index, result, error)``, where ``result`` is what
        :meth:`SampleReader.read` returns, or None after an error.
    """
    for index, job in enumerate(jobs):
        report((index, 0))
        if not source_is_readable(job.path):
            yield index, None, SourceLostError(job.path)
            continue
        try:
            signals, *rest = _read(job, lambda percent: report((index, percent)))
            yield index, (Signals(signals), *rest), None
        except Exception as exc:
            _itk_log.exception("Could not read %s", job.name)
            yield index, None, exc


def read_every_mass(path, setup=None):
    """Read the signals of all masses of a run, as the Sensitivity window needs them.

    Args:
        path (str | Path): Run folder, TOFWERK file or data file.
        setup (dict | None): How to read a data file, see
            :mod:`loading.csv.reader`.

    Returns:
        tuple[np.ndarray, np.ndarray, dict]: The masses, the counts of each
        point with a column for each mass, and what is known about the run,
        under the names that a Nu run uses.
    """
    kind = source_kind(path)
    if kind == "nu":
        return loading.vitesse_loading.read_nu_directory(str(path))
    if kind == "data":
        from loading.csv.reader import read_data_file
        signals, run_info, _ = read_data_file(path, setup)
        return np.array(list(signals)), np.column_stack(list(signals.values())), run_info
    signals, _, dwell_time = loading.tofwerk_loading.read_tofwerk_file(path)
    return (loading.tofwerk_loading.read_tofwerk_masses(path), structured_to_unstructured(signals),
            {"DataFormat": "TOFWERK", "DwellTime": dwell_time, "SampleName": Path(path).stem,
             "OriginalFile": str(path), "NumAccumulations1": 1, "NumAccumulations2": 1,
             "SegmentInfo": [{"AcquisitionPeriodNs": dwell_time * 1e9}]})


def _read(job, report):
    if source_kind(job.path) != "data":
        return SampleReader(job.path, job.masses, job.name, report, job.rules).read()
    if not job.setup:
        raise ValueError("Its columns are not known any more. Import the file again.")
    from loading.csv.reader import masses_of, read_data_file
    columns = _measured_masses(job.masses, masses_of(job.setup), job.rules)
    signals, run_info, time = read_data_file(job.path, job.setup, columns.values())
    return ({name: signals[mass] for name, mass in columns.items() if mass in signals},
            run_info, time, None)


def _measured_masses(isotopes, masses, rules):
    """The measured mass of each isotope.

    Args:
        isotopes (dict[str, float]): Masses of the isotopes, by name.
        masses (Iterable[float]): Every mass that was measured.
        rules (MassRules): Which of them each isotope takes.

    Returns:
        dict[str, float]: By isotope, without those that were not measured.
    """
    found = {name: rules.measured(name, mass, masses) for name, mass in isotopes.items()}
    return {name: mass for name, mass in found.items() if mass is not None}


class SampleReader:
    """Reads the selected isotopes of one sample.

    Args:
        folder_path (str): Run folder or TOFWERK file.
        selected_masses (dict[str, float]): The mass of each isotope to read, by its name.
        sample_name (str): Name of the sample, for the log.
        report (callable | None): Called with the percent that is done.
        rules (MassRules): Which measured mass each isotope takes.
    """

    def __init__(self, folder_path, selected_masses, sample_name, report=None, rules=MassRules()):
        self.folder_path = folder_path
        self.selected_masses = selected_masses
        self.sample_name = sample_name
        self.rules = rules
        self._report = report or (lambda percent: None)

    @staticmethod
    def detect_data_format(folder_path):
        """
        Detect whether data is Nu Instruments or TOFWERK format.
        
        Args:
            folder_path (str): Path to data folder or file
            
        Returns:
            str: Data format ('nu', 'tofwerk', or 'unknown')
        """
        path = Path(folder_path)
        
        if path.is_dir() and (path / "run.info").exists():
            return "nu"
        
        if path.is_file() and loading.tofwerk_loading.is_tofwerk_file(path):
            return "tofwerk"
        
        if path.is_dir():
            h5_files = list(path.glob("*.h5"))
            if h5_files and any(loading.tofwerk_loading.is_tofwerk_file(f) for f in h5_files):
                return "tofwerk"
        
        return "unknown"

    @staticmethod
    def get_masses_only(folder_path):
        """
        Extract only masses from the data directory without loading full signals.
        
        Args:
            folder_path (str): Path to data folder or file
            
        Returns:
            np.ndarray | None: Array of masses or None if error
        """
        try:
            path = Path(folder_path)
            data_format = SampleReader.detect_data_format(folder_path)
            
            _itk_log.debug("\n=== DEBUG: get_masses_only ===")
            _itk_log.debug(f"Path: {path}")
            _itk_log.debug(f"Data format detected: {data_format}")
            
            if data_format == "nu":
                masses, _, _ = loading.vitesse_loading.read_nu_directory(
                    path=folder_path,
                    max_integ_files=1,
                    autoblank=False,
                    raw=False
                )
                _itk_log.debug(f"NU masses found: {len(masses)} masses")
                return masses
            
            elif data_format == "tofwerk":
                _itk_log.debug("Processing TOFWERK file...")
                
                if path.is_file():
                    h5_file = path
                    _itk_log.debug(f"Using file: {h5_file}")
                else:
                    h5_files = [f for f in path.glob("*.h5") if loading.tofwerk_loading.is_tofwerk_file(f)]
                    if not h5_files:
                        _itk_log.debug("No .h5 files found in directory")
                        return None
                    h5_file = h5_files[0]
                    _itk_log.debug(f"Using first .h5 file in directory: {h5_file}")
                
                masses = loading.tofwerk_loading.read_tofwerk_masses(h5_file)
                _itk_log.debug(f"TOFWERK masses found: {len(masses)} masses")
                return masses

        except Exception as e:
            _itk_log.exception("Handled exception in get_masses_only")
            _itk_log.error(f"Error getting masses: {e!s}")
            import traceback
            traceback.print_exc()
            return None

    def process_nu_data(self):
        """
        Process Nu Instruments data.
        
        Args:
            None
            
        Returns:
            tuple: (selected_data_dict, run_info, time_array, analysis_datetime)
        """
        run_info_path = Path(self.folder_path) / "run.info"
        if not run_info_path.exists():
            raise FileNotFoundError(f"run.info not found in {self.folder_path}")

        with open(run_info_path, "r", encoding="utf-8", errors="replace") as fp:
            run_info = json.load(fp)
        analysis_datetime = run_info.get("AnalysisDateTime", "Unknown")
        self._report(10)
        
        seg = run_info["SegmentInfo"][0]
        acqtime = seg["AcquisitionPeriodNs"] * 1e-9
        accumulations = run_info["NumAccumulations1"] * run_info["NumAccumulations2"]
        dwell_time = acqtime * accumulations

        self._report(20)

        def _read_progress(frac):
            self._report(int(20 + frac * 40))

        masses, signals, run_info = loading.vitesse_loading.read_nu_directory(
            path=self.folder_path,
            max_integ_files=None,
            autoblank=True,
            cycle=None,
            segment=None,
            raw=False,
            progress_callback=_read_progress,
        )
        
        self._report(60)

        found = _measured_masses(self.selected_masses, masses, self.rules)
        
        if not found:
            _itk_log.info(
                "%s has none of the selected isotopes (measured m/z %.1f–%.1f); nothing loaded for it",
                self.sample_name, float(np.min(masses)), float(np.max(masses)))
            return {}, run_info, np.arange(len(signals)) * dwell_time, analysis_datetime

        self._report(75)

        selected_data = loading.vitesse_loading.select_nu_signals(
            masses=masses,
            signals=signals,
            selected_masses=found
        )
        
        self._report(90)

        selected_data_dict = {name: selected_data[name].copy() for name in found}

        del selected_data  

        time_array = np.arange(len(signals)) * dwell_time
        
        return selected_data_dict, run_info, time_array, analysis_datetime

    def process_tofwerk_data(self):
        """
        Process TOFWERK data.
        
        Args:
            None
            
        Returns:
            tuple: (selected_data_dict, run_info, time_array, analysis_datetime)
        """
        path = Path(self.folder_path)
        
        _itk_log.debug("\n=== DEBUG: process_tofwerk_data ===")
        _itk_log.debug(f"Processing path: {path}")
        _itk_log.debug(f"Selected masses: {self.selected_masses}")
        
        if path.is_file():
            h5_file = path
            _itk_log.debug(f"Using single file: {h5_file}")
        else:
            h5_files = [f for f in path.glob("*.h5") if loading.tofwerk_loading.is_tofwerk_file(f)]
            if not h5_files:
                raise FileNotFoundError("No valid TOFWERK .h5 files found")
            h5_file = h5_files[0]
            _itk_log.debug(f"Using first .h5 file in directory: {h5_file}")
        
        masses = loading.tofwerk_loading.read_tofwerk_masses(h5_file)
        _itk_log.debug(f"Mass range: {np.min(masses):.4f} to {np.max(masses):.4f}")
        found = _measured_masses(self.selected_masses, masses, self.rules)
        _itk_log.debug(f"Mass mapping found: {found}")
        if not found:
            raise ValueError("No matching masses found within tolerance. Available masses: " +
                             ", ".join(f"{m:.4f}" for m in masses[:20]))

        peak_of = {name: int(np.argmin(np.abs(masses - mass))) for name, mass in found.items()}
        peaks = sorted(set(peak_of.values()))
        self._report(10)
        data, _info, dwell_time = loading.tofwerk_loading.read_tofwerk_file(
            h5_file, idx=np.array(peaks),
            progress_callback=lambda share: self._report(int(10 + share * 70)))
        self._report(80)
        selected_data_dict = {name: data[data.dtype.names[peaks.index(peak)]].copy()
                              for name, peak in peak_of.items()}
        n_timepoints = len(data)
        del data

        self._report(90)
        
        time_array = np.arange(n_timepoints) * dwell_time
        _itk_log.debug(f"Time array length: {len(time_array)}, range: {time_array[0]:.6f} to {time_array[-1]:.6f}")
        
        analysis_datetime = loading.tofwerk_loading.tofwerk_analysis_time(h5_file) or "Unknown"

        run_info = {
            "DataFormat": "TOFWERK",
            "DwellTime": dwell_time,
            "NumberOfMasses": len(masses),
            "OriginalFile": str(h5_file),
            "AnalysisDateTime": analysis_datetime
        }
        
        _itk_log.debug("=== END DEBUG ===\n")
        return selected_data_dict, run_info, time_array, analysis_datetime

    def read(self):
        """Read the sample.

        Returns:
            tuple: ``(signals, run_info, time_array, analysis_datetime)``, where
            ``signals`` maps each isotope that was found to its signal.

        Raises:
            ValueError: The folder or file is of no known kind.
        """
        self._report(0)
        kind = self.detect_data_format(self.folder_path)
        if kind == "nu":
            result = self.process_nu_data()
        elif kind == "tofwerk":
            result = self.process_tofwerk_data()
        else:
            raise ValueError(f"Unknown data format in {self.folder_path}")
        self._report(100)
        return result
