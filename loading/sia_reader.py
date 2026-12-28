"""Reading a single-ion distribution from a Nu Vitesse folder or a TOFWERK file, in the background."""
import logging
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal, Slot
from scipy.special import gammainc

import loading.tofwerk_loading
import loading.vitesse_loading
from core.detection.settings import DEFAULT_SIGMA
from loading import nu_blanking, sia_stats

_itk_log = logging.getLogger("IsotopeTrack.loading.sia_reader")

POI2_LOW         = 1e-5
POI2_HIGH        = 1e-3
PER_MASS_MIN_PTS = 10
PER_MASS_BINS    = 50


def _compute_poi2(signals: np.ndarray) -> np.ndarray:
    """
    Compute the poi2 filter array from a 2-D signal matrix.
    Called exactly once per load and passed downstream — never recomputed.

    Args:
        signals (np.ndarray): Signal array of shape (n_acquisitions, n_masses).

    Returns:
        np.ndarray: poi2 values of shape (n_masses,).
    """
    pzeros = np.count_nonzero(signals, axis=0) / signals.shape[0]
    return gammainc(3, pzeros)


def _weighted_stats(values: np.ndarray, weights: np.ndarray) -> tuple:
    """
    Compute weighted mean, weighted standard deviation, and lognormal sigma
    from histogram bin centres and counts.

    Args:
        values  (np.ndarray): Bin centre values.
        weights (np.ndarray): Bin counts (need not be normalised).

    Returns:
        tuple:
            mean  (float): Weighted mean.
            std   (float): Weighted standard deviation.
            sigma (float): Lognormal sigma derived from the coefficient of variation.
    """
    w     = weights / weights.sum()
    mean  = np.dot(w, values)
    var   = np.dot(w, (values - mean) ** 2)
    std   = np.sqrt(var)
    cv    = std / mean if mean > 0 else 0.0
    sigma = np.sqrt(np.log(1.0 + cv ** 2)) if cv > 0 else DEFAULT_SIGMA
    return mean, std, sigma


def _blanked_mask(masses, blanking, n: int) -> np.ndarray:
    """Masses that lie inside a window blanked by the method.

    Args:
        masses (np.ndarray): Mass of each column.
        blanking (dict | None): Output of :func:`loading.nu_blanking.read_nu_blanking`.
        n (int): Number of signal columns.

    Returns:
        np.ndarray: Boolean mask of length ``n``.
    """
    mask = np.zeros(n, dtype=bool)
    if not blanking:
        return mask
    m = np.atleast_1d(np.asarray(masses, dtype=float)).flatten()[:n]
    flags = nu_blanking.mass_flags(m, blanking)
    mask[:len(m)] = [flags[float(x)]['blanked'] for x in m]
    return mask


def _build_histogram(data: np.ndarray, n_bins: int) -> tuple:
    """
    Build a histogram from 1-D positive data.

    Args:
        data   (np.ndarray): 1-D array of positive values.
        n_bins (int):        Number of bins.

    Returns:
        tuple:
            centres (np.ndarray): Bin centre values of shape (n_bins,).
            counts  (np.ndarray): Bin counts of shape (n_bins,).
    """
    counts, edges = np.histogram(data, bins=n_bins)
    centres       = 0.5 * (edges[:-1] + edges[1:])
    return centres, counts


class SIAWorker(QObject):
    """Worker — processes SIA data in a background thread."""

    progress      = Signal(int)
    status_update = Signal(str)
    finished      = Signal(dict)
    error         = Signal(str)

    def __init__(self, data_path: str = "", file_type: str = "nu"):
        """Initialise the SIA worker.

        Args:
            data_path (str): Path to a Nu Vitesse folder or TOFWERK .h5 file.
            file_type (str): Instrument type — ``'nu'`` or ``'tofwerk'``.
        """
        super().__init__()
        self._data_path = data_path
        self._file_type = file_type
        self._should_stop = False

    # ── public slots ──────────────────────────────────────────────────────────

    @Slot()
    def run(self):
        """Process the file of this worker.

        The thread's ``started`` signal has to reach a method of the worker
        itself: a lambda would run on the main thread and freeze the window.
        """
        self.process_sia_data(self._data_path, self._file_type)

    @Slot(str, str)
    def process_sia_data(self, data_path: str, file_type: str = "nu"):
        """Entry point — dispatch to the correct instrument handler.

        Args:
            data_path (str): Path to a Nu Vitesse folder or TOFWERK .h5 file.
            file_type (str): Instrument type — ``'nu'`` or ``'tofwerk'``.
        """
        try:
            self._should_stop = False
            path = Path(data_path)

            if file_type == "nu":
                self._process_nu(path)
            elif file_type == "tofwerk":
                self._process_tofwerk(path)
            else:
                self.error.emit(f"Unknown file type: {file_type}")

        except Exception as e:
            _itk_log.exception("Handled exception in process_sia_data")
            self.error.emit(f"Error processing single-ion distribution: {e}")
            _itk_log.error(f"SIAWorker error:\n{traceback.format_exc()}")

    @Slot()
    def stop_processing(self):
        """Request cancellation of the current processing run.

        Args:
            None
        """
        self._should_stop = True

    # ── Nu Vitesse ────────────────────────────────────────────────────────────

    def _process_nu(self, path: Path):
        """Load and process a Nu Vitesse data folder.

        Args:
            path (Path): Path to the Nu Vitesse folder containing ``run.info``.
        """
        if not (path / "run.info").exists():
            self.error.emit(
                "Selected folder does not contain run.info file.\n"
                "Please select a Nu Vitesse data folder."
            )
            return

        self._emit(10, "Loading Nu Vitesse data...")
        if self._should_stop: return

        self._emit(20, "Reading Nu directory...")
        masses, signals, run_info = loading.vitesse_loading.read_nu_directory(
            path=str(path), max_integ_files=None, autoblank=True, raw=True
        )
        if self._should_stop: return

        self._emit(50, "Calculating single-ion distribution...")
        signals_2d = np.atleast_2d(signals) if signals.ndim == 1 else signals
        blanking   = nu_blanking.read_nu_blanking(path)
        blanked    = _blanked_mask(masses, blanking, signals_2d.shape[1])
        single_ion_dist = loading.vitesse_loading.single_ion_distribution(
            counts=signals_2d[:, ~blanked], bins="auto"
        )
        if self._should_stop: return

        self._emit(70, "Processing distribution statistics...")
        run_info['InstrumentType'] = 'Nu Vitesse'

        poi2       = _compute_poi2(signals_2d)

        result = self._build_result(single_ion_dist, str(path), run_info,
                                    masses, signals_2d, poi2, blanked)
        result['single_ion_info']['blanked_windows'] = [
            (lo, hi) for lo, hi in (blanking or {}).get('fixed', []) if 1 < lo and hi < 300]
        if self._should_stop: return

        self.progress.emit(100)
        self.finished.emit(result)

    # ── TOFWERK ───────────────────────────────────────────────────────────────

    def _process_tofwerk(self, path: Path):
        """Load and process a TOFWERK .h5 file.

        Args:
            path (Path): Path to the TOFWERK HDF5 file.
        """
        if not path.exists():
            self.error.emit("Selected file does not exist.")
            return
        if not loading.tofwerk_loading.is_tofwerk_file(path):
            self.error.emit("Selected file is not a valid TOFWERK .h5 file.")
            return

        self._emit(10, "Loading TOFWERK data...")
        if self._should_stop: return

        self._emit(20, "Reading TOFWERK file...")
        try:
            import h5py
            with h5py.File(path, "r") as h5:
                if "PeakData" in h5["PeakData"]:
                    data = h5["PeakData"]["PeakData"][...]
                else:
                    data = loading.tofwerk_loading.integrate_tof_data(h5, idx=None)

                factor            = loading.tofwerk_loading.factor_extraction_to_acquisition(h5)
                data             *= factor
                single_ion_signal = float(h5["FullSpectra"].attrs["Single Ion Signal"][0])
                masses            = h5["PeakData"]["PeakTable"]["mass"].astype(np.float32)
                signals           = data * single_ion_signal

                run_info = {
                    "SampleName"          : path.stem,
                    "AnalysisDateTime"    : "Unknown",
                    "AverageSingleIonArea": single_ion_signal,
                    "InstrumentType"      : "TOFWERK",
                    "TotalAcquisitions"   : data.shape[0],
                }
        except Exception as e:
            _itk_log.exception("Handled exception in _process_tofwerk")
            self.error.emit(f"Error reading TOFWERK file: {e}")
            return

        if self._should_stop: return

        self._emit(50, "Calculating single-ion distribution...")
        poi2       = _compute_poi2(signals)
        valid_mask = (poi2 > POI2_LOW) & (poi2 < POI2_HIGH)
        positive   = signals[:, valid_mask][signals[:, valid_mask] > 0]

        counts, edges   = np.histogram(positive, bins="auto")
        centres         = 0.5 * (edges[:-1] + edges[1:])
        single_ion_dist = np.stack((centres, counts), axis=1)

        if self._should_stop: return

        self._emit(70, "Processing distribution statistics...")
        result = self._build_result(single_ion_dist, str(path), run_info,
                                    masses, signals, poi2)
        if self._should_stop: return

        self.progress.emit(100)
        self.finished.emit(result)

    # ── shared result builder ─────────────────────────────────────────────────

    def _build_result(
        self,
        single_ion_dist : np.ndarray,
        data_path       : str,
        run_info        : dict,
        masses          : np.ndarray,
        signals         : np.ndarray,
        poi2            : np.ndarray,
        blanked         : np.ndarray | None = None,
    ) -> dict:
        """
        Build the full result dictionary from pre-computed inputs.
        poi2 is accepted as a parameter — never recomputed here.

        Args:
            single_ion_dist (np.ndarray): Overall distribution array of shape (N, 2)
                                          with columns [bin_centre, count].
            data_path       (str):        Path to the source file or folder.
            run_info        (dict):       Instrument metadata dict.
            masses          (np.ndarray): Mass array of shape (n_masses,).
            signals         (np.ndarray): Signal matrix of shape (n_acq, n_masses).
            poi2            (np.ndarray): Pre-computed poi2 array of shape (n_masses,).
            blanked         (np.ndarray | None): True for masses inside a window
                                          blanked by the method; they are left
                                          out of the per-mass distributions.

        Returns:
            dict: Result dictionary with keys:
                - ``'single_ion_distribution_data'`` (np.ndarray)
                - ``'single_ion_source_folder'``      (str)
                - ``'per_mass_distributions'``        (dict)
                - ``'single_ion_info'``               (dict)
        """
        avg_sia = float(run_info.get("AverageSingleIonArea", 1.0))
        if avg_sia <= 0 or not np.isfinite(avg_sia):
            avg_sia = 1.0

        instrument_type = run_info.get("InstrumentType", "Unknown")

        sig_vals                      = single_ion_dist[:, 0]
        raw_w                         = single_ion_dist[:, 1]
        mean_sig, std_sig, calc_sigma = _weighted_stats(sig_vals, raw_w)
        weights                       = raw_w / raw_w.sum()

        masses = np.atleast_1d(masses).flatten()
        poi2   = np.atleast_1d(poi2).flatten()
        n      = min(len(masses), len(poi2), signals.shape[1] if signals.ndim > 1 else 1)
        masses = masses[:n]
        poi2   = poi2[:n]

        keep = (poi2 > POI2_LOW) & (poi2 < POI2_HIGH)
        if blanked is not None:
            keep &= ~np.asarray(blanked, dtype=bool)[:len(keep)]
        valid_indices = np.where(keep)[0]
        per_mass      = {}

        for i in valid_indices:
            if self._should_stop:
                break
            try:
                col = signals[:, i] if signals.ndim > 1 else signals
                pos = col[col > 0]
                if len(pos) < PER_MASS_MIN_PTS:
                    continue

                centres, counts = _build_histogram(pos, PER_MASS_BINS)
                if counts.sum() == 0:
                    continue

                m_mean, m_std, m_sigma = _weighted_stats(centres, counts)

                mass_key = f"{masses[i]:.4f}"

                per_mass[mass_key] = {
                    'distribution': np.stack((centres, counts), axis=1),
                    'mass'        : float(masses[i]),
                    'mean_signal' : m_mean,
                    'std_signal'  : m_std,
                    'sigma'       : m_sigma,
                    'num_points'  : int(len(pos)),
                }
            except (ValueError, ArithmeticError, IndexError, KeyError) as e:
                _itk_log.exception("Handled exception in _build_result")
                _itk_log.error(f"Warning: failed to process mass {masses[i]}: {e}")

        summary      = sia_stats.summarize_per_mass(per_mass)
        global_sigma = (float(summary['mean'])
                        if summary is not None and np.isfinite(summary['mean'])
                        else float(calc_sigma))

        sample_name = run_info.get("SampleName", Path(data_path).name)

        return {
            'single_ion_distribution_data': single_ion_dist,
            'single_ion_source_folder'    : data_path,
            'per_mass_distributions'      : per_mass,
            'single_ion_info'             : {
                'source_folder'          : data_path,
                'sample_name'            : sample_name,
                'instrument_type'        : instrument_type,
                'total_counts'           : float(np.nansum(signals)),
                'num_acquisitions'       : signals.shape[0],
                'num_masses'             : len(masses),
                'mass_range'             : (float(masses.min()), float(masses.max())),
                'distribution_points'    : len(single_ion_dist),
                'mean_signal'            : mean_sig,
                'std_signal'             : std_sig,
                'calculated_sigma'       : global_sigma,
                'pooled_sigma'           : float(calc_sigma),
                'analysis_datetime'      : run_info.get("AnalysisDateTime", "Unknown"),
                'signal_values'          : sig_vals.copy(),
                'weights'                : weights.copy(),
                'average_single_ion_area': avg_sia,
                'num_valid_masses'       : len(per_mass),
                'num_blanked_masses'     : int(np.count_nonzero(blanked)) if blanked is not None else 0,
            },
        }

    # ── private helper ────────────────────────────────────────────────────────

    def _emit(self, pct: int, msg: str):
        """Emit progress and status signals together.

        Args:
            pct (int): Progress percentage (0–100).
            msg (str): Status message string.
        """
        self.progress.emit(pct)
        self.status_update.emit(msg)
