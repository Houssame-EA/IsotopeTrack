from PySide6.QtWidgets import (
    QApplication, QDialog, QTabWidget, QVBoxLayout, QPushButton,
    QLabel, QScrollArea, QWidget, QHBoxLayout, QSlider,
    QSpinBox, QComboBox, QGridLayout, QGroupBox, QCheckBox,
    QDoubleSpinBox, QFrame, QButtonGroup, QStackedWidget,
    QTableWidget, QTableWidgetItem, QHeaderView,
)
from PySide6.QtCore import Qt, QTimer, QSize, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices, QColor
import qtawesome as qta
import sys
import numpy as np
import pyqtgraph as pg
from pathlib import Path
from scipy import stats as sp_stats
from widget.custom_plot_widget import EnhancedPlotWidget

from tools.theme import theme
import logging
_itk_log = logging.getLogger("IsotopeTrack.tools.help_dialogs")



def get_resource_path(relative_path):
    """Resolve a resource path relative to the app bundle or source root.

    Args:
        relative_path (str | Path): Path relative to the application root.

    Returns:
        Path: Absolute path to the resource.
    """
    # sys._MEIPASS only exists inside a PyInstaller bundle; in dev we resolve
    # relative to the project root. Use getattr so the dev case is normal
    # control flow rather than a logged AttributeError on every call.
    base_path = getattr(sys, "_MEIPASS", None)
    if base_path is None:
        base_path = Path(__file__).parent.parent
    return Path(base_path) / relative_path


# ---------------------------------------------------------------------------
#  Real CompoundPoissonLognormal — imported from peak_detection
# ---------------------------------------------------------------------------
try:
    from processing.peak_detection import CompoundPoissonLognormal
except ImportError:
    from scipy.stats import poisson as _sp_poisson, lognorm as _sp_lognorm

    def _zero_trunc_q(lam, y):
        """Convert a raw quantile to its zero-truncated form for CPLN.

        Args:
            lam (float): Poisson background rate lambda.
            y (float): Raw quantile level in [0, 1].

        Returns:
            float: Zero-truncated quantile, clamped to [0, 1].
        """
        k0 = np.exp(-lam)
        return max((y - k0) / (1.0 - k0), 0.0)

    def _sum_iid_ln(n, mu, sigma):
        """Moment-match the sum of n i.i.d. lognormals to a single lognormal.

        Args:
            n (int): Number of i.i.d. lognormal variables to sum.
            mu (float): Log-mean of each lognormal component.
            sigma (float): Log-std of each lognormal component.

        Returns:
            tuple[float, float]: (mu_x, sigma_x) parameters of the approximating lognormal.
        """
        sig2x = np.log((np.exp(sigma ** 2) - 1.0) / n + 1.0)
        mux = np.log(n) + mu + 0.5 * (sigma ** 2 - sig2x)
        return mux, np.sqrt(sig2x)

    class CompoundPoissonLognormal:
        def get_threshold(self, lambda_bkgd, alpha, sigma=0.47):
            """Compute the CPLN detection threshold via Fenton-Wilkinson approximation.

            Args:
                lambda_bkgd (float): Poisson background rate (counts per dwell).
                alpha (float): False-positive rate; threshold is the (1-alpha) quantile.
                sigma (float): Log-sigma of the single-ion response distribution.

            Returns:
                float: Detection threshold in counts.
            """
            if lambda_bkgd <= 0:
                return 0.0
            try:
                q = 1.0 - alpha
                mu = np.log(1.0) - 0.5 * sigma ** 2
                uk = int(_sp_poisson.ppf(1.0 - 1e-12, lambda_bkgd))
                k = np.arange(0, uk + 1, dtype=int)
                pdf = _sp_poisson.pmf(k, lambda_bkgd)
                valid = np.isfinite(pdf) & (pdf > 0)
                k, pdf = k[valid], pdf[valid]
                q0 = _zero_trunc_q(lambda_bkgd, q)
                if q0 <= 0.0:
                    return 0.0
                weights = pdf[1:] / pdf[1:].sum()
                k = k[1:]
                mus_arr = np.array([_sum_iid_ln(ki, mu, sigma)[0] for ki in k])
                sigs_arr = np.array([_sum_iid_ln(ki, mu, sigma)[1] for ki in k])
                upper_q = _sp_lognorm.ppf(q0, s=sigs_arr[-1], scale=np.exp(mus_arr[-1]))
                xs = np.linspace(lambda_bkgd, upper_q, 2000)
                cdf_matrix = np.column_stack([
                    _sp_lognorm.cdf(xs, s=s, scale=np.exp(m))
                    for m, s in zip(mus_arr, sigs_arr)
                ])
                cdf = cdf_matrix @ weights
                return float(xs[np.argmax(cdf > q0)])
            except Exception:
                _itk_log.exception("Handled exception in get_threshold")
                return lambda_bkgd + 3.0 * np.sqrt(max(lambda_bkgd, 1))



class SPICPToFMSSimulator:
    """
    Background — compound Poisson-lognormal per bin
    ------------------------------------------------
    Each dwell bin receives N ~ Poisson(lambda_bg) ions, where each
    ion contributes X_i ~ Lognormal(mu_sir, sigma_sir) with E[X_i]=1.
    Bin signal = sum(X_i).  When N=0 the bin reads exactly zero,
    producing the characteristic sparse, continuous-valued background
    seen in real ToF data.

    Particle peak width — derived automatically from dwell time
    -----------------------------------------------------------
    Ion cloud transit duration ~ 400 µs (fixed physical constant).

        peak_bins = max(1, round(400 µs / dwell_µs))

    Particle signal model (compound Poisson + lognormal temporal profile)
    ---------------------------------------------------------------------
    For each nanoparticle:
      1. Expected ion yield drawn from Lognormal(µ_size, sigma_size)
         to represent polydisperse particle size distribution.
      2. Actual detected ions  N ~ Poisson(expected_yield).
      3. Each ion contributes  X_i ~ Lognormal(µ_sir, sigma_sir)
         with E[X_i] = 1  (single-ion response distribution).
      4. Ions are distributed across peak_bins via Multinomial(N, probs)
         where probs follow a lognormal temporal envelope:
           probs[k] ∝ LN_PDF(k + 0.5 | µ_temporal, σ_temporal)
         This produces the asymmetric peak shape observed in real data:
         sharp rise as the ion cloud enters the plasma, followed by a
         longer lognormal tail.
      5. Per-bin signal = sum of lognormal responses for ions in that bin.

    """

    ION_CLOUD_US = 400.0
    _TEMPORAL_SIGMA = 0.85
    _TEMPORAL_SCALE_US = 3.8 * 204.4  

    def _temporal_profile(self, dwell_us):
        """
        Compute the lognormal temporal probability vector for distributing
        ions across dwell-time bins.  The profile is defined in physical
        time (µs) and sampled at the given dwell resolution.

        The ion cloud temporal envelope is:
            p(t) ∝ LN_PDF(t | σ=0.64, scale≈630 µs)
        producing the asymmetric shape observed in real data: fast rise
        to a peak at ~2 bins (at 204 µs dwell), then a lognormal tail.

        Args:
            dwell_us: Dwell time per bin in microseconds.

        Returns:
            probs: ndarray, lognormal temporal probabilities (sums to 1).
                   Length = number of significant bins for one event.
        """
        total_us = 5.0 * self.ION_CLOUD_US
        n_bins = max(2, round(total_us / dwell_us))

        t_centers = (np.arange(n_bins, dtype=np.float64) + 0.5) * dwell_us
        log_t = np.log(t_centers / self._TEMPORAL_SCALE_US)
        probs = np.exp(-0.5 * (log_t / self._TEMPORAL_SIGMA) ** 2) / t_centers

        peak_val = np.max(probs)
        significant = probs > peak_val * 0.003
        if np.any(significant):
            last_sig = np.where(significant)[0][-1]
            probs = probs[:last_sig + 1]

        probs = np.maximum(probs, 1e-15)
        probs /= probs.sum()
        return probs

    def generate(
        self,
        acq_time_s=60.0,
        dwell_us=76.71,
        lambda_bg=1.1,
        n_particles=300,
        particle_mean_counts=150.0,
        particle_sigma_log=0.5,
        sigma_sir=0.47,
        seed=None,
    ):
        rng = np.random.default_rng(seed)

        dwell_s = dwell_us * 1e-6
        n_points = max(100, round(acq_time_s / dwell_s))
        times = np.arange(n_points, dtype=np.float64) * dwell_s

        mu_sir = -0.5 * sigma_sir ** 2  

        bg_ion_counts = rng.poisson(lambda_bg, size=n_points)
        total_bg_ions = int(np.sum(bg_ion_counts))
        signal = np.zeros(n_points, dtype=np.float64)
        if total_bg_ions > 0:
            all_bg_responses = rng.lognormal(mu_sir, sigma_sir, size=total_bg_ions)
            bg_cumsum = np.cumsum(bg_ion_counts)
            bg_starts = np.zeros(n_points, dtype=int)
            bg_starts[1:] = bg_cumsum[:-1]
            for i in np.where(bg_ion_counts > 0)[0]:
                signal[i] = np.sum(all_bg_responses[bg_starts[i]:bg_cumsum[i]])

        peak_width = max(1, round(self.ION_CLOUD_US / dwell_us))

        particle_centres = np.array([], dtype=int)
        particle_totals = np.array([], dtype=float)

        if n_particles > 0 and n_points > 2 * peak_width + 2:
            mu_size = np.log(particle_mean_counts)
            expected_yields = rng.lognormal(mu_size, particle_sigma_log, size=n_particles)

            actual_ions = rng.poisson(np.maximum(expected_yields, 0).astype(np.float64))

            totals = np.zeros(n_particles, dtype=np.float64)

            temporal_probs = self._temporal_profile(dwell_us)
            event_bins = len(temporal_probs)

            centres = rng.integers(0, n_points - event_bins, size=n_particles)

            for p_idx in range(n_particles):
                onset = centres[p_idx]
                n_ions = actual_ions[p_idx]
                if n_ions <= 0:
                    continue

                ion_signals = rng.lognormal(mu_sir, sigma_sir, size=int(n_ions))
                particle_total = np.sum(ion_signals)
                totals[p_idx] = particle_total

                if event_bins == 1:
                    signal[onset] += particle_total
                else:
                    hi = min(n_points, onset + event_bins)
                    n_bins = hi - onset
                    if n_bins <= 0:
                        continue

                    probs = temporal_probs[:n_bins].copy()
                    probs /= probs.sum()

                    bin_ion_counts = rng.multinomial(int(n_ions), probs)

                    ion_idx = 0
                    for b in range(n_bins):
                        bc = bin_ion_counts[b]
                        if bc > 0:
                            signal[onset + b] += np.sum(ion_signals[ion_idx:ion_idx + bc])
                            ion_idx += bc

            peak_offset = int(np.argmax(temporal_probs))
            particle_centres = np.minimum(
                np.asarray(centres, dtype=int) + peak_offset,
                n_points - 1
            )
            particle_totals = totals

        return times, signal, particle_centres, peak_width, particle_totals


# ---------------------------------------------------------------------------
#  Style helpers
# ---------------------------------------------------------------------------

def _slider(lo, hi, val):
    """Create a horizontal QSlider with the given range and initial value.

    Args:
        lo (int): Minimum slider value.
        hi (int): Maximum slider value.
        val (int): Initial slider value.

    Returns:
        QSlider: Configured horizontal slider.
    """
    sl = QSlider(Qt.Horizontal)
    sl.setRange(lo, hi)
    sl.setValue(val)
    return sl


# ---------------------------------------------------------------------------
#  Main interactive visualiser
# ---------------------------------------------------------------------------
class InteractiveEquationVisualizer(QWidget):
    METHODS = ["Compound_Poisson", "Manual"]

    def __init__(self, parent=None):
        """Initialise the simulator visualiser with controls, trace plot, and histogram.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setMinimumHeight(750)

        self._sim  = SPICPToFMSSimulator()
        self._cpln = CompoundPoissonLognormal()

        self._times           = np.array([])
        self._signal          = np.array([])
        self._particle_idx    = np.array([], dtype=int)
        self._particle_totals = np.array([])
        self._threshold       = 0.0
        self._lod             = 0.0
        self._background      = 0.0
        self._peak_width      = 1

        self._build_ui()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._run_simulation)

        self._run_simulation()

    def _build_ui(self):
        """Build the two-column layout: controls scroll area on the left, plots on the right.

        Args:
            None
        """
        root = QHBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(6)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFixedWidth(350)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        left_w   = QWidget()
        left_lay = QVBoxLayout(left_w)
        left_lay.setSpacing(8)
        left_lay.addWidget(self._grp_acquisition())
        left_lay.addWidget(self._grp_background())
        left_lay.addWidget(self._grp_particles())
        left_lay.addWidget(self._grp_detection())
        left_lay.addStretch()
        left_scroll.setWidget(left_w)
        root.addWidget(left_scroll)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        right_w   = QWidget()
        right_lay = QVBoxLayout(right_w)
        right_lay.setSpacing(8)
        right_lay.setContentsMargins(4, 4, 4, 4)

        self._eq_label = QLabel()
        self._eq_label.setWordWrap(True)
        self._eq_label.setTextFormat(Qt.RichText)
        self._eq_label.setMinimumHeight(52)
        self._eq_label.setMaximumHeight(72)
        self._eq_label.setObjectName("helpFormulaBanner")
        right_lay.addWidget(self._eq_label)

        trace_lbl = QLabel("Signal trace")
        trace_lbl.setObjectName("helpPlotTitle")
        right_lay.addWidget(trace_lbl)

        self._trace_plot = EnhancedPlotWidget()
        self._trace_plot.setLabel("left", "Counts per dwell")
        self._trace_plot.setLabel("bottom", "Time (s)")
        self._trace_plot.setMinimumHeight(260)
        right_lay.addWidget(_plot_card(self._trace_plot))

        hist_lbl = QLabel("Intensity histogram of detected events")
        hist_lbl.setObjectName("helpPlotTitle")
        right_lay.addWidget(hist_lbl)

        self._hist_plot = EnhancedPlotWidget()

        self._hist_plot.setLabel("bottom", "Intensity (counts per dwell)")
        self._hist_plot.setLabel("left", "Number of detected events")
        self._hist_plot.setMinimumHeight(260)
        right_lay.addWidget(_plot_card(self._hist_plot))

        right_lay.addSpacing(20)

        right_scroll.setWidget(right_w)
        root.addWidget(right_scroll, stretch=1)

    def _grp_acquisition(self):
        """Build the Acquisition Parameters group box with dwell/time spinboxes and sliders.

        Args:
            None

        Returns:
            QGroupBox: Configured group box widget.
        """
        grp = QGroupBox("Acquisition Parameters")
        lay = QGridLayout(grp)
        lay.setVerticalSpacing(5)

        lay.addWidget(QLabel("Acquisition time:"), 0, 0)
        self._acq_spin = QDoubleSpinBox()
        self._acq_spin.setRange(1.0, 180.0)
        self._acq_spin.setDecimals(1)
        self._acq_spin.setSingleStep(10.0)
        self._acq_spin.setValue(60.0)
        self._acq_spin.setSuffix(" s")
        self._acq_spin.setToolTip(
            "Total acquisition time (max 3 min = 180 s).\n"
            "n_points = round(acq_time / dwell_time)."
        )
        self._acq_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._acq_spin, 0, 1)

        self._acq_sl = _slider(10, 1800, 600)
        self._acq_sl.setToolTip("Acquisition time × 10")
        self._acq_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._acq_spin, v / 10.0))
        self._acq_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._acq_sl, int(v * 10)))
        lay.addWidget(self._acq_sl, 1, 0, 1, 2)

        lay.addWidget(QLabel("Dwell time:"), 2, 0)
        self._dwell_spin = QDoubleSpinBox()
        self._dwell_spin.setRange(25.0, 10000.0)
        self._dwell_spin.setDecimals(2)
        self._dwell_spin.setSingleStep(25.0)
        self._dwell_spin.setValue(200.0)
        self._dwell_spin.setSuffix(" us")
        self._dwell_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._dwell_spin, 2, 1)

        self._dwell_sl = _slider(10, 10000, 767)
        self._dwell_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._dwell_spin, v / 10.0))
        self._dwell_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._dwell_sl, int(v * 10)))
        lay.addWidget(self._dwell_sl, 3, 0, 1, 2)

        self._acq_info = QLabel()
        self._acq_info.setObjectName("helpMuted")
        lay.addWidget(self._acq_info, 4, 0, 1, 2)

        self._pw_label = QLabel()
        self._pw_label.setObjectName("helpAccentText")
        lay.addWidget(self._pw_label, 5, 0, 1, 2)

        lay.addWidget(QLabel("Random seed:"), 6, 0)
        self._seed_spin = QSpinBox()
        self._seed_spin.setRange(0, 9999)
        self._seed_spin.setValue(42)
        self._seed_spin.setSpecialValueText("random")
        self._seed_spin.setToolTip("0 = different result each run.")
        self._seed_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._seed_spin, 6, 1)

        return grp

    def _grp_background(self):
        """Build the Background group box with the lambda_bg spinbox and slider.

        Args:
            None

        Returns:
            QGroupBox: Configured group box widget.
        """
        grp = QGroupBox("Background")
        lay = QGridLayout(grp)
        lay.setVerticalSpacing(5)

        lay.addWidget(QLabel("lambda_bg (counts/dwell):"), 0, 0)
        self._bg_spin = QDoubleSpinBox()
        self._bg_spin.setRange(0.01, 50.0)
        self._bg_spin.setDecimals(3)
        self._bg_spin.setSingleStep(0.1)
        self._bg_spin.setValue(1.1)
        self._bg_spin.setToolTip(
            "Poisson mean background per dwell.\n"
            "lambda < 3: sparse signal, many zero bins (typical ToF).\n"
            "lambda > 10: dense dissolved-element background."
        )
        self._bg_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._bg_spin, 0, 1)

        self._bg_sl = _slider(1, 500, 11)
        self._bg_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._bg_spin, v / 10.0))
        self._bg_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._bg_sl, int(v * 10)))
        lay.addWidget(self._bg_sl, 1, 0, 1, 2)

        return grp

    def _grp_particles(self):
        """Build the Particles group box with particle count and size-distribution controls.

        Args:
            None

        Returns:
            QGroupBox: Configured group box widget.
        """
        grp = QGroupBox("Particles")
        lay = QGridLayout(grp)
        lay.setVerticalSpacing(5)

        lay.addWidget(QLabel("Number of particles:"), 0, 0)
        self._npart_spin = QSpinBox()
        self._npart_spin.setRange(0, 30000)
        self._npart_spin.setSingleStep(100)
        self._npart_spin.setValue(300)
        self._npart_spin.setToolTip("Up to 30 000 particle events.")
        self._npart_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._npart_spin, 0, 1)

        self._npart_sl = _slider(0, 30000, 300)
        self._npart_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._npart_spin, v))
        self._npart_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._npart_sl, v))
        lay.addWidget(self._npart_sl, 1, 0, 1, 2)

        lay.addWidget(QLabel("Size distribution sigma_log:"), 2, 0)
        self._psig_spin = QDoubleSpinBox()
        self._psig_spin.setRange(0.01, 3.0)
        self._psig_spin.setDecimals(3)
        self._psig_spin.setSingleStep(0.05)
        self._psig_spin.setValue(0.5)
        self._psig_spin.setToolTip(
            "Log-normal sigma of the particle size distribution.\n"
            "Controls the spread of expected ion yields across particles.\n"
            "Monodisperse ~ 0.1   Typical ~ 0.4-0.6   Very broad > 0.9"
        )
        self._psig_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._psig_spin, 2, 1)

        self._psig_sl = _slider(1, 300, 50)
        self._psig_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._psig_spin, v / 100.0))
        self._psig_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._psig_sl, int(v * 100)))
        lay.addWidget(self._psig_sl, 3, 0, 1, 2)

        return grp

    def _grp_detection(self):
        """Build the Detection Method group box with method selector, alpha, and sigma controls.

        Args:
            None

        Returns:
            QGroupBox: Configured group box widget.
        """
        grp = QGroupBox("Detection Method")
        lay = QGridLayout(grp)
        lay.setVerticalSpacing(5)

        lay.addWidget(QLabel("Method:"), 0, 0)
        self._method_combo = QComboBox()
        self._method_combo.addItems(self.METHODS)
        self._method_combo.currentTextChanged.connect(self._schedule)
        lay.addWidget(self._method_combo, 0, 1)

        lay.addWidget(QLabel("Alpha:"), 1, 0)
        self._alpha_spin = QDoubleSpinBox()
        self._alpha_spin.setRange(1e-9, 0.5)
        self._alpha_spin.setDecimals(9)
        self._alpha_spin.setValue(1e-6)
        self._alpha_spin.setToolTip(
            "Type-I error rate (false-positive probability).\n"
            "Smaller alpha -> stricter (higher) threshold."
        )
        self._alpha_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._alpha_spin, 1, 1)

        self._alpha_sl = _slider(0, 90, 60)
        self._alpha_sl.setToolTip("Left = smaller alpha (stricter)")
        self._alpha_sl.valueChanged.connect(self._alpha_moved)
        lay.addWidget(self._alpha_sl, 2, 0, 1, 2)

        lay.addWidget(QLabel("CP-LN sigma (σ_SIR):"), 3, 0)
        self._cpsig_spin = QDoubleSpinBox()
        self._cpsig_spin.setRange(0.01, 2.0)
        self._cpsig_spin.setDecimals(3)
        self._cpsig_spin.setValue(0.47)
        self._cpsig_spin.setToolTip(
            "Single-ion response log-sigma.\n"
            "Used by the Compound_Poisson method "
            "and also to shape the per-ion responses in the simulated signal."
        )
        self._cpsig_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._cpsig_spin, 3, 1)

        lay.addWidget(QLabel("Manual threshold:"), 4, 0)
        self._manual_spin = QDoubleSpinBox()
        self._manual_spin.setRange(0.0, 1e6)
        self._manual_spin.setDecimals(2)
        self._manual_spin.setValue(5.0)
        self._manual_spin.setToolTip("Used only when 'Manual' method is selected.")
        self._manual_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._manual_spin, 4, 1)

        self._log_chk = QCheckBox("Histogram: log Y-axis")
        self._log_chk.setChecked(False)
        self._log_chk.stateChanged.connect(self._update_plots)
        lay.addWidget(self._log_chk, 5, 0, 1, 2)

        self._show_lognorm_chk = QCheckBox("Show log-normal fit on histogram")
        self._show_lognorm_chk.setChecked(True)
        self._show_lognorm_chk.stateChanged.connect(self._update_plots)
        lay.addWidget(self._show_lognorm_chk, 6, 0, 1, 2)

        return grp


    def _sl_to_spin(self, spin, val):
        """Slider moved -> update spinbox (silently) then schedule update."""
        spin.blockSignals(True)
        spin.setValue(val)
        spin.blockSignals(False)
        self._schedule()

    @staticmethod
    def _spin_to_sl(sl, val):
        """Spinbox changed -> update slider (silently). Schedule already fired."""
        sl.blockSignals(True)
        sl.setValue(int(val))
        sl.blockSignals(False)

    def _alpha_moved(self, v):
        """Convert the log-scale slider position to an alpha value and sync the spinbox.

        Args:
            v (int): Slider position (0–90); maps to alpha = 10^(-v/10).
        """
        alpha = 1.0 if v == 0 else 10 ** (-v / 10.0)
        self._alpha_spin.blockSignals(True)
        self._alpha_spin.setValue(alpha)
        self._alpha_spin.blockSignals(False)
        self._schedule()

    def _schedule(self):
        """Restart the debounce timer so the simulation runs after a short idle period.

        Args:
            None
        """
        self._timer.start()

    def _run_simulation(self):
        """Generate a new simulated signal, compute the threshold, and refresh all plots.

        Args:
            None
        """
        seed = self._seed_spin.value() if self._seed_spin.value() > 0 else None

        (self._times, self._signal,
         self._particle_idx, self._peak_width,
         self._particle_totals) = self._sim.generate(
            acq_time_s=self._acq_spin.value(),
            dwell_us=self._dwell_spin.value(),
            lambda_bg=self._bg_spin.value(),
            n_particles=self._npart_spin.value(),
            particle_mean_counts=150.0,
            particle_sigma_log=self._psig_spin.value(),
            sigma_sir=self._cpsig_spin.value(),
            seed=seed,
        )

        bg    = self._bg_spin.value()
        self._background = bg
        self._threshold, eq_html, ref_html = self._calc_threshold(
            self._method_combo.currentText(), bg,
            self._alpha_spin.value(),
            self._manual_spin.value(),
            self._cpsig_spin.value())
        self._lod = bg + 3.0 * np.sqrt(max(bg, 0.5))

        self._eq_label.setText(
            f"<b>{self._method_combo.currentText()}:</b> {eq_html}"
            + (f" <span style='color:#666;font-size:10px'>[{ref_html}]</span>"
               if ref_html else "")
        )

        n_pts = len(self._times)
        total = float(self._times[-1]) if n_pts else 0.0
        dw    = self._dwell_spin.value()
        pw    = self._peak_width
        self._acq_info.setText(f"n_points = {n_pts:,}   |   total = {total:.2f} s")
        self._pw_label.setText(
            f"Peak width = {pw} bin(s)  "
            f"[round(400 us / {dw:.1f} us)]"
        )

        self._update_plots()
        self._update_stats()

    def _update_plots(self):
        """Redraw both the signal trace and the intensity histogram.

        Args:
            None
        """
        if self._times.size == 0:
            return
        self._draw_trace()
        self._draw_histogram()

    def _draw_trace(self):
        """Render the time-domain signal trace with threshold, LOD, and detected events.

        Args:
            None
        """
        p = self._trace_plot
        p.clear()
        p.addLegend(offset=(10, 10))

        t   = self._times
        s   = self._signal
        bg  = self._background
        thr = self._threshold
        lod = self._lod

        p.plot(t, s,
               pen=pg.mkPen("#2060c0", width=1), name="Signal")
        p.plot(t, np.full_like(t, bg),
               pen=pg.mkPen("#27ae60", width=1.5, style=Qt.DashLine),
               name=f"Background  (lambda={bg:.2f})")
        p.plot(t, np.full_like(t, lod),
               pen=pg.mkPen("#e67e22", width=1.5, style=Qt.DotLine),
               name=f"LOD = {lod:.2f}")
        p.plot(t, np.full_like(t, thr),
               pen=pg.mkPen("#e74c3c", width=2, style=Qt.DashLine),
               name=f"Threshold = {thr:.2f}")

        det = s > thr
        if np.any(det):
            p.addItem(pg.ScatterPlotItem(
                t[det], s[det],
                symbol="o", size=5,
                pen=pg.mkPen("#c0392b"),
                brush=pg.mkBrush(231, 76, 60, 180),
                name="Detected events",
            ))

        p.setTitle(
            f"SP-ICP-ToF-MS Trace  |  dwell={self._dwell_spin.value():.1f} us  |  "
            f"peak width={self._peak_width} bin(s)  |  {len(t):,} points"
        )

    def _draw_histogram(self):
        """
        Histogram of DETECTED events only (signal > threshold).
        X-axis: Intensity (counts per dwell)
        Y-axis: Number of detected events
        Overlaid: fitted log-normal PDF scaled to counts.
        Vertical dashed lines: LOD and Threshold.
        """
        p = self._hist_plot
        p.clear()

        s   = self._signal
        thr = self._threshold
        lod = self._lod

        detected = s[s > thr]
        n_det    = len(detected)

        if n_det < 2:
            p.setTitle("Histogram — no detected events above threshold")
            return

        max_val = float(np.percentile(detected, 99.5))
        max_val = max(max_val, thr * 2.0, 10.0)
        n_bins  = min(200, max(30, int(max_val / 2)))

        counts, edges = np.histogram(detected, bins=n_bins, range=(thr, max_val))
        centres = (edges[:-1] + edges[1:]) / 2.0
        width   = edges[1] - edges[0]

        p.addItem(pg.BarGraphItem(
            x=centres, height=counts,
            width=width,
            brush=pg.mkBrush(70, 130, 200, 180),
            pen=pg.mkPen(None),
        ))

        if self._show_lognorm_chk.isChecked() and n_det >= 5:
            try:
                ln_s, ln_loc, ln_scale = sp_stats.lognorm.fit(
                    detected, floc=0)
                x_fit = np.linspace(thr, max_val, 400)
                pdf   = sp_stats.lognorm.pdf(x_fit, ln_s, ln_loc, ln_scale)
                scale_factor = n_det * width
                y_fit = pdf * scale_factor

                p.plot(x_fit, y_fit,
                       pen=pg.mkPen("#e74c3c", width=2.5),
                       name=f"Log-normal fit  sigma={ln_s:.3f}")

                mu_fit = np.log(ln_scale)
                median_fit = np.exp(mu_fit)
                fit_text = pg.TextItem(
                    f"Log-normal fit:\n"
                    f"  median = {median_fit:.1f}\n"
                    f"  sigma  = {ln_s:.3f}",
                    color="#c0392b",
                    anchor=(0, 0),
                )
                peak_x_idx = np.argmax(y_fit)
                fit_text.setPos(x_fit[peak_x_idx] * 1.05,
                                float(np.max(y_fit)) * 0.9)
                p.addItem(fit_text)
            except Exception:
                _itk_log.exception("Handled exception in _draw_histogram")

        p.addLegend(offset=(10, 10))

        lod_line = pg.InfiniteLine(
            pos=lod, angle=90,
            pen=pg.mkPen("#e67e22", width=2, style=Qt.DashLine),
            label=f"LOD = {lod:.1f}",
            labelOpts={"color": "#e67e22", "position": 0.88,
                       "anchors": [(0, 1), (0, 1)]},
        )
        p.addItem(lod_line)

        thr_line = pg.InfiniteLine(
            pos=thr, angle=90,
            pen=pg.mkPen("#8e44ad", width=2, style=Qt.DashDotLine),
            label=f"Threshold = {thr:.1f}",
            labelOpts={"color": "#8e44ad", "position": 0.96,
                       "anchors": [(0, 1), (0, 1)]},
        )
        p.addItem(thr_line)

        p.setLogMode(y=self._log_chk.isChecked())

        method = self._method_combo.currentText()
        p.setTitle(
            f"Intensity histogram of detected events  |  "
            f"{method}  |  n={n_det:,}"
        )
        p.setLabel("bottom", "Intensity (counts per dwell)")
        p.setLabel("left",
                   "Number of detected events" +
                   (" [log]" if self._log_chk.isChecked() else ""))

    def _update_stats(self):
        """Compute and display detection statistics (TP, FP, FN, detection rate).

        Args:
            None
        """
        s      = self._signal
        thr    = self._threshold
        n_det  = int(np.sum(s > thr))
        n_true = len(self._particle_idx)
        total  = float(self._times[-1]) if len(self._times) else 0.0

        tp = fn = 0
        if n_true > 0:
            valid = self._particle_idx[
                (self._particle_idx >= 0) & (self._particle_idx < len(s))]
            tp = int(np.sum(s[valid] > thr))
            fn = n_true - tp
        fp = max(0, n_det - tp)
        dr = f"{100*tp/n_true:.1f}%" if n_true > 0 else "N/A"
        er = f"{n_det/total:.1f}/s"  if total  > 0 else "N/A"


    def _calc_threshold(self, method, bg, alpha, manual, sigma):
        """Compute the detection threshold for the selected method.

        Args:
            method (str): Detection method name (e.g. 'Compound_Poisson', 'Manual').
            bg (float): Estimated background lambda (counts per dwell).
            alpha (float): False-positive rate.
            manual (float): Manual threshold value used when method == 'Manual'.
            sigma (float): Single-ion response log-sigma for the CPLN method.

        Returns:
            tuple[float, str, str]: (threshold_counts, equation_html, reference_html).
        """
        if method == "Compound_Poisson":
            thr = self._cpln.get_threshold(bg, alpha, sigma=sigma)
            eq  = f"Compound Poisson-LogNormal (Fenton-Wilkinson)  sigma={sigma:.3f}"
            ref = "Lockwood et al. JAAS 2025"

        elif method == "Manual":
            thr = manual
            eq  = "Threshold = User-defined value"
            ref = ""
        else:
            thr = bg * 3
            eq  = ref = ""

        return float(thr), eq, ref


# ---------------------------------------------------------------------------
#  Peak integration visualiser  (three methods)
# ---------------------------------------------------------------------------
class PeakIntegrationVisualizer(QWidget):
    """
    Interactive visualizer showing three peak integration methods:
      - Background: integrate from where signal crosses background level.
      - Threshold: integrate only the region above the detection threshold.
      - Midpoint: integrate from where signal crosses (background + threshold) / 2.
    """

    METHODS = ["Background", "Threshold", "Midpoint"]
    METHOD_COLORS = {
        "Background": (100, 100, 255, 100),
        "Threshold": (255, 100, 100, 100),
        "Midpoint": (100, 200, 100, 100),
    }
    METHOD_FORMULAS = {
        "Background": (
            "<b>Background Integration</b><br>"
            "Bounds: signal crosses background level on each side of the peak.<br>"
            "<code>Total = Σ (Signal[i] − Background)  for i ∈ [left, right]</code><br>"
            "Captures the full ion cloud. Used in IsotopeTrack by default."
        ),
        "Threshold": (
            "<b>Threshold Integration</b><br>"
            "Bounds: only bins where signal exceeds the detection threshold.<br>"
            "<code>Total = Σ (Signal[i] − Background)  for i where Signal[i] > Threshold</code><br>"
            "More conservative; may undercount signal in the tails."
        ),
        "Midpoint": (
            "<b>Midpoint Integration</b><br>"
            "Bounds: signal crosses the midpoint = (Background + Threshold) / 2.<br>"
            "<code>Total = Σ (Signal[i] − Background)  for i ∈ [left_mid, right_mid]</code><br>"
            "Compromise between full-cloud and threshold-only approaches."
        ),
    }

    def __init__(self, parent=None):
        """Initialise the peak integration visualiser with method controls and a plot.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setMinimumHeight(500)
        layout = QVBoxLayout(self)

        self._formula_label = _styled_label("", bg="#fff8e1", border="#f39c12")
        self._formula_label.setMinimumHeight(70)
        layout.addWidget(self._formula_label)

        self.plot = EnhancedPlotWidget()

        layout.addWidget(_plot_card(self.plot))

        controls = QHBoxLayout()

        method_grp = QGroupBox("Integration method")
        method_lay = QVBoxLayout(method_grp)
        self._method_combo = QComboBox()
        self._method_combo.addItems(self.METHODS)
        self._method_combo.currentTextChanged.connect(self.update_visualization)
        method_lay.addWidget(self._method_combo)
        controls.addWidget(method_grp)

        bg_grp = QGroupBox("Background level")
        bg_lay = QVBoxLayout(bg_grp)
        self.bg_sl = _slider(5, 30, 10)
        self.bg_sl.valueChanged.connect(self.update_visualization)
        bg_lay.addWidget(self.bg_sl)
        controls.addWidget(bg_grp)

        thr_grp = QGroupBox("Threshold level")
        thr_lay = QVBoxLayout(thr_grp)
        self.thr_sl = _slider(20, 70, 40)
        self.thr_sl.valueChanged.connect(self.update_visualization)
        thr_lay.addWidget(self.thr_sl)
        controls.addWidget(thr_grp)

        layout.addLayout(controls)

        self._gen_data()
        self.update_visualization()

    def _gen_data(self):
        """Generate a fixed synthetic Gaussian peak with Poisson-like noise for demonstration.

        Args:
            None
        """
        self.x = np.linspace(0, 10, 500)
        self.raw = 100 * np.exp(-(self.x - 5) ** 2 / 0.5) + 10
        np.random.seed(42)
        self.raw += np.random.normal(0, 2, len(self.x))

    def update_visualization(self):
        """Recompute integration bounds for the current method and redraw the plot.

        Args:
            None
        """
        self.plot.clear()
        bg = self.bg_sl.value()
        thr = self.thr_sl.value()
        method = self._method_combo.currentText()
        sig = self.raw - 10 + bg
        midpoint = (bg + thr) / 2.0

        self._formula_label.setText(self.METHOD_FORMULAS.get(method, ""))

        self.plot.plot(self.x, sig, pen="b", name="Signal")
        self.plot.plot(self.x, [bg] * len(self.x),
                       pen=pg.mkPen("g", style=Qt.DashLine, width=2),
                       name=f"Background = {bg}")
        self.plot.plot(self.x, [thr] * len(self.x),
                       pen=pg.mkPen("r", style=Qt.DashLine, width=2),
                       name=f"Threshold = {thr}")

        if method == "Midpoint":
            self.plot.plot(self.x, [midpoint] * len(self.x),
                           pen=pg.mkPen("#8e44ad", style=Qt.DotLine, width=2),
                           name=f"Midpoint = {midpoint:.1f}")

        half = len(sig) // 2

        if method == "Background":
            li = ri = half
            for i in range(half, 0, -1):
                if sig[i] <= bg:
                    li = i
                    break
            for i in range(half, len(sig)):
                if sig[i] <= bg:
                    ri = i
                    break
            shade_x = self.x[li:ri + 1]
            shade_sig = sig[li:ri + 1]
            shade_base = np.full_like(shade_sig, bg)
            area = float(np.sum(shade_sig - bg))

        elif method == "Threshold":
            above = sig > thr
            li = ri = half
            for i in range(half, 0, -1):
                if not above[i]:
                    li = i + 1
                    break
            for i in range(half, len(sig)):
                if not above[i]:
                    ri = i - 1
                    break
            li = max(li, 0)
            ri = min(ri, len(sig) - 1)
            shade_x = self.x[li:ri + 1]
            shade_sig = sig[li:ri + 1]
            shade_base = np.full_like(shade_sig, bg)
            area = float(np.sum(shade_sig - bg))

        else:  
            li = ri = half
            for i in range(half, 0, -1):
                if sig[i] <= midpoint:
                    li = i
                    break
            for i in range(half, len(sig)):
                if sig[i] <= midpoint:
                    ri = i
                    break
            shade_x = self.x[li:ri + 1]
            shade_sig = sig[li:ri + 1]
            shade_base = np.full_like(shade_sig, bg)
            area = float(np.sum(shade_sig - bg))

        fill_color = self.METHOD_COLORS[method]
        self.plot.addItem(pg.FillBetweenItem(
            pg.PlotDataItem(shade_x, shade_sig),
            pg.PlotDataItem(shade_x, shade_base),
            brush=pg.mkBrush(*fill_color),
        ))

        ti = pg.TextItem(
            f"{method} integration\n"
            f"Integrated area: {area:.1f} counts\n"
            f"Bounds: [{self.x[li]:.2f}, {self.x[ri]:.2f}] s",
            color=theme.palette.plot_fg, anchor=(0, 0))
        ti.setPos(self.x[li], float(np.max(sig)) * 0.85)
        self.plot.addItem(ti)

        self.plot.setLabel("left", "Signal (counts)")
        self.plot.setLabel("bottom", "Time (s)")
        self.plot.setTitle(f"{method} Integration Method")
        self.plot.addLegend()


# ---------------------------------------------------------------------------
#  Iterative Threshold Visualizer
# ---------------------------------------------------------------------------
def _section_label(text):
    """Small grey heading placed above a card."""
    lbl = QLabel(text)
    lbl.setObjectName("helpSecLabel")
    return lbl


def _steps_card(steps, equations, reference):
    """Card listing numbered steps, highlighted equations and a small reference.

    Args:
        steps (list[str]): Rich-text step descriptions, numbered from 1.
        equations (list[str]): Rich-text equations shown in highlighted boxes.
        reference (str): Citation shown in small muted text.

    Returns:
        QFrame: The card.
    """
    card = QFrame()
    card.setObjectName("helpPanel")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    for i, text in enumerate(steps, 1):
        row = QHBoxLayout()
        row.setSpacing(10)
        num = QLabel(str(i))
        num.setObjectName("helpStepNum")
        num.setAlignment(Qt.AlignCenter)
        row.addWidget(num, 0, Qt.AlignTop)
        body = QLabel(text)
        body.setObjectName("helpStepText")
        body.setTextFormat(Qt.RichText)
        body.setWordWrap(True)
        row.addWidget(body, 1)
        lay.addLayout(row)
    for eq in equations:
        box = QLabel(eq)
        box.setObjectName("helpEq")
        box.setTextFormat(Qt.RichText)
        box.setWordWrap(True)
        lay.addWidget(box)
    ref = QLabel(reference)
    ref.setObjectName("helpRef")
    ref.setWordWrap(True)
    lay.addWidget(ref)
    return card


def _linked_slider(spin, scale):
    """Slider that moves together with *spin*; slider value = spin value × scale."""
    sl = QSlider(Qt.Horizontal)
    sl.setRange(int(round(spin.minimum() * scale)), int(round(spin.maximum() * scale)))
    sl.setValue(int(round(spin.value() * scale)))

    def _from_slider(v):
        spin.blockSignals(True)
        spin.setValue(v / scale)
        spin.blockSignals(False)
        spin.valueChanged.emit(spin.value())

    def _from_spin(v):
        sl.blockSignals(True)
        sl.setValue(int(round(v * scale)))
        sl.blockSignals(False)

    sl.valueChanged.connect(_from_slider)
    spin.valueChanged.connect(_from_spin)
    return sl


def _params_card(rows):
    """Card of parameter rows: name and number box, with an optional slider below.

    Args:
        rows (list[tuple]): ``(name, spin_box, slider_scale_or_None, tooltip)``.

    Returns:
        QFrame: The card.
    """
    card = QFrame()
    card.setObjectName("helpPanel")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 4, 14, 4)
    lay.setSpacing(0)
    for i, (name, spin, scale, tip) in enumerate(rows):
        if i:
            div = QFrame()
            div.setObjectName("helpDivider")
            lay.addWidget(div)
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 6, 0, 6)
        g.setVerticalSpacing(2)
        lbl = QLabel(name)
        lbl.setObjectName("helpRowName")
        g.addWidget(lbl, 0, 0)
        spin.setFixedWidth(118)
        g.addWidget(spin, 0, 1, Qt.AlignRight)
        if tip:
            lbl.setToolTip(tip)
            spin.setToolTip(tip)
        if scale is not None:
            g.addWidget(_linked_slider(spin, scale), 1, 0, 1, 2)
        lay.addWidget(w)
    return card


def _hide_empty_legend(plot):
    """Hide the legend box a plot creates by default when nothing is listed in it."""
    legend = getattr(plot.getPlotItem(), "legend", None)
    if legend is not None:
        legend.clear()
        legend.setVisible(False)


def _left_column(widgets):
    """Fixed-width scrollable column for the explanation and parameter cards."""
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 8, 0)
    lay.setSpacing(4)
    for w in widgets:
        if w is None:
            lay.addSpacing(10)
        else:
            lay.addWidget(w)
    lay.addStretch()
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setFixedWidth(350)
    scroll.setWidget(inner)
    return scroll


class IterativeThresholdVisualizer(QWidget):
    """
    Interactive view of the iterative threshold.

    The algorithm is a fixed-point iteration:
        T_{n+1} = f(mean(signal[signal < T_n]))

    Aitken acceleration uses three consecutive iterates to extrapolate
    directly to the fixed point:
        T_accel = T0 - (T1 - T0)^2 / (T2 - 2*T1 + T0)
    """

    WINDOW_S = 2.0

    def __init__(self, parent=None):
        """Initialise the iterative threshold visualiser with parameter controls and convergence plots.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setMinimumHeight(700)

        self._sim = SPICPToFMSSimulator()
        self._cpln = CompoundPoissonLognormal()

        self._bg_spin = QDoubleSpinBox()
        self._bg_spin.setRange(0.1, 20.0)
        self._bg_spin.setDecimals(2)
        self._bg_spin.setSingleStep(0.1)
        self._bg_spin.setValue(1.5)

        self._npart_spin = QSpinBox()
        self._npart_spin.setRange(10, 10000)
        self._npart_spin.setSingleStep(100)
        self._npart_spin.setValue(3000)

        self._alpha_spin = QDoubleSpinBox()
        self._alpha_spin.setRange(1e-9, 0.1)
        self._alpha_spin.setDecimals(9)
        self._alpha_spin.setValue(1e-6)

        self._sigma_spin = QDoubleSpinBox()
        self._sigma_spin.setRange(0.1, 2.0)
        self._sigma_spin.setDecimals(3)
        self._sigma_spin.setSingleStep(0.01)
        self._sigma_spin.setValue(0.47)

        self._maxiter_spin = QSpinBox()
        self._maxiter_spin.setRange(1, 20)
        self._maxiter_spin.setValue(8)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"),
            _steps_card(
                ["Start with λ = mean of the whole signal (particles included, so it is too high).",
                 "Compute the threshold T from λ, α and σ (compound Poisson-lognormal).",
                 "Re-estimate λ from the points <b>below</b> T only.",
                 "Repeat until λ stops changing."],
                ["T<sub>k</sub> = F<sup>−1</sup>(1 − α ; λ<sub>k</sub>, σ)<br>"
                 "λ<sub>k+1</sub> = mean( x &lt; T<sub>k</sub> )",
                 "Aitken Δ²:  T* = T<sub>0</sub> − (T<sub>1</sub> − T<sub>0</sub>)² / "
                 "(T<sub>2</sub> − 2T<sub>1</sub> + T<sub>0</sub>)"],
                "Aitken, A.C. Proc. Roy. Soc. Edinburgh 46, 289–305 (1926)."),
            None,
            _section_label("Simulation"),
            _params_card([
                ("True background λ", self._bg_spin, 10, "Mean background counts per dwell used to simulate the signal."),
                ("Particles", self._npart_spin, 1, "Number of particle events in the 30 s trace."),
                ("Alpha", self._alpha_spin, None, "False-positive rate used for the threshold."),
                ("σ (single-ion)", self._sigma_spin, 100, "Log-normal σ of the single-ion response."),
                ("Max iterations", self._maxiter_spin, None, None),
            ]),
        ]))

        right = QVBoxLayout()
        right.setSpacing(6)
        self._result = _lut_info("", border="#2980b9")
        right.addWidget(self._result)
        right.addSpacing(4)
        right.addWidget(_section_label(f"Signal and threshold at each iteration (first {self.WINDOW_S:g} s)"))
        self._trace_plot = EnhancedPlotWidget()
        self._trace_plot.setLabel("left", "Counts")
        self._trace_plot.setLabel("bottom", "Time (s)")
        self._trace_plot.setMinimumHeight(250)
        right.addWidget(_plot_card(self._trace_plot), 3)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        conv_col = QVBoxLayout()
        conv_col.addWidget(_section_label("Convergence of T"))
        self._conv_plot = EnhancedPlotWidget()
        self._conv_plot.setLabel("left", "Threshold T")
        self._conv_plot.setLabel("bottom", "Iteration")
        self._conv_plot.setMinimumHeight(220)
        conv_col.addWidget(_plot_card(self._conv_plot), 1)
        bottom.addLayout(conv_col, 3)

        table_col = QVBoxLayout()
        table_col.addWidget(_section_label("Iterations"))
        table_card = QFrame()
        table_card.setObjectName("helpPanel")
        tl = QVBoxLayout(table_card)
        tl.setContentsMargins(10, 8, 10, 8)
        self._table = QTableWidget(0, 4)
        self._table.setObjectName("helpTable")
        self._table.setHorizontalHeaderLabels(["k", "λ", "T", "Points > T"])
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)
        self._table.setFocusPolicy(Qt.NoFocus)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        tl.addWidget(self._table)
        table_col.addWidget(table_card, 1)
        bottom.addLayout(table_col, 2)
        right.addLayout(bottom, 2)
        root.addLayout(right, 1)

        self._signal = np.array([])
        self._times = np.array([])

        self._regen_timer = QTimer(self, singleShot=True, interval=150)
        self._regen_timer.timeout.connect(self._regenerate)
        self._iter_timer = QTimer(self, singleShot=True, interval=60)
        self._iter_timer.timeout.connect(self._run_iteration)
        self._bg_spin.valueChanged.connect(lambda *_: self._regen_timer.start())
        self._npart_spin.valueChanged.connect(lambda *_: self._regen_timer.start())
        self._sigma_spin.valueChanged.connect(lambda *_: self._regen_timer.start())
        self._alpha_spin.valueChanged.connect(lambda *_: self._iter_timer.start())
        self._maxiter_spin.valueChanged.connect(lambda *_: self._iter_timer.start())

        self._regenerate()

    def _regenerate(self):
        """Generate new signal data and re-run iteration."""
        _, self._signal, _, _, _ = self._sim.generate(
            acq_time_s=30.0,
            dwell_us=76.71,
            lambda_bg=self._bg_spin.value(),
            n_particles=self._npart_spin.value(),
            particle_mean_counts=100.0,
            particle_sigma_log=0.5,
            sigma_sir=self._sigma_spin.value(),
            seed=42,
        )
        dwell_s = 76.71e-6
        self._times = np.arange(len(self._signal)) * dwell_s
        self._run_iteration()

    def _iterate(self):
        """Run the standard iteration and the Aitken shortcut on the current signal.

        Returns:
            tuple: ``(rows, aitken)`` where rows are ``(k, λ, T, points above T)``
            and aitken is the extrapolated threshold or None.
        """
        signal = self._signal
        alpha = self._alpha_spin.value()
        sigma = self._sigma_spin.value()
        lam = float(np.mean(signal))
        rows = []
        for it in range(self._maxiter_spin.value()):
            thr = float(self._cpln.get_threshold(lam, alpha, sigma=sigma))
            rows.append((it, lam, thr, int(np.count_nonzero(signal >= thr))))
            below = signal[signal < thr]
            lam_new = float(np.mean(below)) if len(below) > 0 else lam
            if abs(lam_new - lam) < 1e-4 and it > 0:
                break
            lam = lam_new
        aitken = None
        if len(rows) >= 3:
            t0, t1, t2 = rows[0][2], rows[1][2], rows[2][2]
            denom = t2 - 2.0 * t1 + t0
            if abs(denom) > 1e-15:
                t_accel = t0 - (t1 - t0) ** 2 / denom
                if t_accel > 0 and min(t0, t1, t2) * 0.8 <= t_accel <= max(t0, t1, t2) * 1.2:
                    aitken = float(t_accel)
        return rows, aitken

    def _run_iteration(self):
        """Run the iteration and redraw the result, plots and table."""
        if self._signal.size == 0:
            return
        p = theme.palette
        rows, aitken = self._iterate()
        thresholds = [r[2] for r in rows]
        final_lam, final_thr, final_above = rows[-1][1], rows[-1][2], rows[-1][3]
        true_bg = self._bg_spin.value()

        converged = len(rows) < self._maxiter_spin.value() or len(rows) == 1
        head = (f"<b>Converged after {len(rows)} iteration{'s' if len(rows) != 1 else ''}.</b>"
                if converged else f"<b>Stopped after {len(rows)} iterations (maximum).</b>")
        aitken_txt = (f"Aitken Δ² gives T* = {aitken:.2f} from the first three steps."
                      if aitken is not None else "Aitken Δ² needs at least three steps.")
        self._result.setText(
            f"{head}  Final λ = {final_lam:.3f} counts · final T = {final_thr:.2f} counts · "
            f"{final_above:,} points above T.<br>{aitken_txt}  "
            f"<span style='color:{p.text_secondary}'>The simulation's true λ is {true_bg:.2f}"
            f"{': particle tails below T keep the estimate higher.' if final_lam > true_bg * 1.05 else '.'}"
            f"</span>")

        tp = self._trace_plot
        tp.clear()
        _hide_empty_legend(tp)
        m = self._times < self.WINDOW_S
        t, s = self._times[m], self._signal[m]
        tp.plot(t, s, pen=pg.mkPen(p.accent, width=1))
        above = s >= final_thr
        tp.plot(t[above], s[above], pen=None, symbol="o", symbolSize=4,
                symbolBrush=pg.mkBrush(p.danger), symbolPen=None)
        for i, thr in enumerate(thresholds):
            last = i == len(thresholds) - 1
            tp.addItem(pg.InfiniteLine(
                pos=thr, angle=0,
                pen=pg.mkPen(p.danger if last else p.warning, width=1.6 if last else 1,
                             style=Qt.DashLine)))
        x_end = self.WINDOW_S
        start = pg.TextItem(f"T0 = {thresholds[0]:.2f} (start)", color=p.warning, anchor=(1, 1))
        start.setPos(x_end, thresholds[0])
        tp.addItem(start)
        if len(thresholds) > 1:
            final = pg.TextItem(f"T{len(thresholds) - 1} = {final_thr:.2f} (final)",
                                color=p.danger, anchor=(1, 0))
            final.setPos(x_end, final_thr)
            tp.addItem(final)
        tp.setXRange(0, x_end, padding=0.01)

        cp = self._conv_plot
        cp.clear()
        _hide_empty_legend(cp)
        it = np.arange(len(thresholds))
        cp.plot(it, thresholds, pen=pg.mkPen(p.accent, width=2), symbol="o", symbolSize=8,
                symbolBrush=pg.mkBrush(p.accent), symbolPen=None)
        values = list(thresholds)
        if aitken is not None:
            cp.addItem(pg.ScatterPlotItem([2], [aitken], symbol="star", size=16,
                                          brush=pg.mkBrush(p.success), pen=None))
            label = pg.TextItem("Aitken T*", color=p.success, anchor=(0, 0))
            label.setPos(2.08, aitken)
            cp.addItem(label)
            values.append(aitken)
        span = max(values) - min(values)
        pad = span * 0.25 if span > 0 else max(abs(values[0]) * 0.02, 0.1)
        cp.setYRange(min(values) - pad, max(values) + pad, padding=0)
        cp.setXRange(-0.2, max(len(thresholds) - 1, 2) + 0.2, padding=0)

        self._table.setRowCount(len(rows))
        for r, (k, lam, thr, n_above) in enumerate(rows):
            for c, text in enumerate((str(k), f"{lam:.4f}", f"{thr:.3f}", f"{n_above:,}")):
                item = QTableWidgetItem(text)
                item.setTextAlignment((Qt.AlignRight if c else Qt.AlignCenter) | Qt.AlignVCenter)
                self._table.setItem(r, c, item)


# ---------------------------------------------------------------------------
#  Watershed Splitting Visualizer
# ---------------------------------------------------------------------------
class WatershedSplittingVisualizer(QWidget):
    """
    Interactive visualizer for the 1D watershed peak splitting algorithm.

    The algorithm detects merged (overlapping) particle events and splits them:
      1. Find local maxima above the threshold in a contiguous region.
      2. For each pair of adjacent maxima, find the valley minimum.
      3. Check two criteria:
           a) Valley depth ratio:  valley / min(peak_left, peak_right)  < valley_ratio
           b) Prominence: both sub-peaks have prominence > threshold × min_prominence_factor
      4. If both criteria are met, split at the valley minimum.

    References
    ----------
    Beucher, S. & Lantuéjoul, C. "Use of Watersheds in Contour Detection."
        Int. Workshop on Image Processing, CCETT/IRISA, Rennes (1979).
    Adapted to 1D peak splitting for spICP-ToF-MS by IsotopeTrack.
    """

    def __init__(self, parent=None):
        """Initialise the watershed splitting visualiser with peak and criteria controls.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setMinimumHeight(650)
        self._cpln = CompoundPoissonLognormal()

        self._sep_spin = QDoubleSpinBox()
        self._sep_spin.setRange(0.5, 5.0)
        self._sep_spin.setDecimals(2)
        self._sep_spin.setSingleStep(0.1)
        self._sep_spin.setValue(2.0)

        self._h1_spin = QDoubleSpinBox()
        self._h1_spin.setRange(20, 500)
        self._h1_spin.setValue(100)

        self._h2_spin = QDoubleSpinBox()
        self._h2_spin.setRange(20, 500)
        self._h2_spin.setValue(70)

        self._bg_spin = QDoubleSpinBox()
        self._bg_spin.setRange(1, 30)
        self._bg_spin.setValue(5)

        self._valley_spin = QDoubleSpinBox()
        self._valley_spin.setRange(0.1, 1.0)
        self._valley_spin.setDecimals(2)
        self._valley_spin.setSingleStep(0.05)
        self._valley_spin.setValue(0.5)

        self._prom_spin = QDoubleSpinBox()
        self._prom_spin.setRange(0.1, 5.0)
        self._prom_spin.setDecimals(2)
        self._prom_spin.setSingleStep(0.1)
        self._prom_spin.setValue(1.0)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"),
            _steps_card(
                ["Find the local maxima above the threshold in one event.",
                 "Between two neighbouring maxima, find the valley minimum.",
                 "Check the two criteria below.",
                 "If both pass, split the event at the valley."],
                ["valley / min(peak<sub>1</sub>, peak<sub>2</sub>)  &lt;  valley ratio",
                 "prominence of each peak  ≥  threshold × factor"],
                "Beucher & Lantuéjoul, Int. Workshop on Image Processing, Rennes (1979). "
                "1D adaptation: IsotopeTrack."),
            None,
            _section_label("Peaks"),
            _params_card([
                ("Peak separation", self._sep_spin, 100, "Distance between the two peak centres (a.u.)."),
                ("Peak 1 height", self._h1_spin, 1, None),
                ("Peak 2 height", self._h2_spin, 1, None),
                ("Background", self._bg_spin, 10, None),
            ]),
            None,
            _section_label("Splitting criteria"),
            _params_card([
                ("Valley ratio", self._valley_spin, 100,
                 "Maximum valley/peak ratio to allow splitting.\n"
                 "Lower value = more conservative (requires deeper valley)."),
                ("Min prominence factor", self._prom_spin, 100,
                 "Minimum prominence as fraction of threshold.\n"
                 "Both sub-peaks must exceed: threshold × factor."),
            ]),
        ]))

        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(_section_label("Result"))
        res = QFrame()
        res.setObjectName("helpPanel")
        rl = QVBoxLayout(res)
        rl.setContentsMargins(16, 10, 16, 10)
        rl.setSpacing(6)
        self._res_head = QLabel()
        self._res_head.setObjectName("helpResultHead")
        rl.addWidget(self._res_head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(4)
        self._checks = []
        self._facts = []
        for r in range(3):
            mark = QLabel()
            text = QLabel()
            text.setObjectName("helpStepText")
            fact = QLabel()
            fact.setObjectName("helpStepText")
            fact.setTextFormat(Qt.RichText)
            grid.addWidget(mark, r, 0)
            grid.addWidget(text, r, 1)
            grid.addWidget(fact, r, 2, Qt.AlignRight)
            self._checks.append((mark, text))
            self._facts.append(fact)
        grid.setColumnStretch(1, 1)
        rl.addLayout(grid)
        right.addWidget(res)
        right.addSpacing(4)

        right.addWidget(_section_label("Merged signal"))
        self._merged_plot = EnhancedPlotWidget()
        self._merged_plot.setLabel("left", "Signal (counts)")
        self._merged_plot.setLabel("bottom", "Time (a.u.)")
        self._merged_plot.setMinimumHeight(230)
        right.addWidget(_plot_card(self._merged_plot), 1)

        right.addWidget(_section_label("After splitting"))
        self._split_plot = EnhancedPlotWidget()
        self._split_plot.setLabel("left", "Signal (counts)")
        self._split_plot.setLabel("bottom", "Time (a.u.)")
        self._split_plot.setMinimumHeight(230)
        right.addWidget(_plot_card(self._split_plot), 1)
        root.addLayout(right, 1)

        for spin in (self._sep_spin, self._h1_spin, self._h2_spin, self._bg_spin,
                     self._valley_spin, self._prom_spin):
            spin.valueChanged.connect(self._update)

        self._update()

    def _update(self):
        """Regenerate the merged peak signal and redraw the result and both plots.

        Args:
            None
        """
        p = theme.palette
        sep = self._sep_spin.value()
        h1 = self._h1_spin.value()
        h2 = self._h2_spin.value()
        bg = self._bg_spin.value()
        valley_ratio = self._valley_spin.value()
        prom_factor = self._prom_spin.value()

        n_pts = 300
        x = np.linspace(0, 10, n_pts)
        sigma_t = 0.85
        scale_t = 1.2

        def lognormal_peak(x_arr, onset, height, scale=scale_t, sigma=sigma_t):
            """Generate a single lognormal-shaped particle event."""
            t = x_arr - onset
            result = np.zeros_like(x_arr)
            pos = t > 0
            if not np.any(pos):
                return result
            log_t = np.log(t[pos] / scale)
            result[pos] = np.exp(-0.5 * (log_t / sigma) ** 2) / t[pos]
            mx = np.max(result)
            if mx > 0:
                result = result / mx * height
            return result

        peak1 = lognormal_peak(x, 5.0 - sep / 2 - 0.5, h1)
        peak2 = lognormal_peak(x, 5.0 + sep / 2 - 0.5, h2)
        rng = np.random.default_rng(42)
        sig = np.maximum(peak1 + peak2 + bg + rng.normal(0, 0.3, len(x)), 0)
        threshold = float(self._cpln.get_threshold(bg, alpha=1e-6, sigma=0.47))
        top = max(float(np.max(sig)), max(h1, h2) + bg)

        mp, sp = self._merged_plot, self._split_plot
        for plot in (mp, sp):
            plot.clear()
            _hide_empty_legend(plot)

        from scipy.signal import find_peaks as _find_peaks
        peak_region = np.where(sig > threshold)[0]
        if len(peak_region) < 3:
            self._show_result(None, threshold)
            return
        start_idx, end_idx = int(peak_region[0]), int(peak_region[-1])
        region = sig[start_idx:end_idx + 1]
        raw_peaks, props = _find_peaks(region, prominence=max(region) * 0.20)
        single = len(raw_peaks) < 2
        if len(raw_peaks) < 2:
            raw_peaks = np.sort(np.argsort(region)[::-1][:2])
        if len(raw_peaks) > 2:
            prominences = props.get("prominences", region[raw_peaks])
            raw_peaks = np.sort(raw_peaks[np.argsort(prominences)[::-1][:2]])

        left_idx, right_idx = int(raw_peaks[0]), int(raw_peaks[1])
        valley_idx = left_idx + int(np.argmin(region[left_idx:right_idx + 1]))
        valley_val = float(region[valley_idx])
        valley_global = start_idx + valley_idx
        min_peak = min(region[left_idx], region[right_idx])
        ratio = valley_val / min_peak if min_peak > 0 else 0.0
        left_prom = float(region[left_idx] - valley_val)
        right_prom = float(region[right_idx] - valley_val)
        need = threshold * prom_factor
        split = (not single and ratio < valley_ratio
                 and left_prom >= need and right_prom >= need)

        legend = mp.addLegend(colCount=1)
        legend.anchor(itemPos=(0, 0), parentPos=(0, 0), offset=(70, 10))
        legend.setVisible(True)
        mp.plot(x, peak1 + bg, pen=pg.mkPen("#3498db", width=1.3, style=Qt.DotLine), name="Particle 1")
        mp.plot(x, peak2 + bg, pen=pg.mkPen("#e67e22", width=1.3, style=Qt.DotLine), name="Particle 2")
        mp.plot(x, sig, pen=pg.mkPen(p.accent, width=2), name="Measured")
        for y, text, col in ((bg, "background", p.success), (threshold, "threshold", p.danger)):
            mp.addItem(pg.InfiniteLine(pos=y, angle=0, pen=pg.mkPen(col, width=1.2, style=Qt.DashLine)))
            lbl = pg.TextItem(text, color=col, anchor=(0, 1))
            lbl.setPos(0.1, y)
            mp.addItem(lbl)
        if not single:
            mp.addItem(pg.ScatterPlotItem([x[valley_global]], [sig[valley_global]], symbol="t", size=12,
                                          brush=pg.mkBrush("#9b59b6"), pen=None))
            vt = pg.TextItem("valley", color="#9b59b6", anchor=(0.5, 0))
            vt.setPos(x[valley_global], sig[valley_global] - 2)
            mp.addItem(vt)
        mp.setYRange(0, top * 1.15, padding=0)

        if split:
            left_mask = np.zeros_like(x, dtype=bool)
            left_mask[start_idx:valley_global + 1] = True
            right_mask = np.zeros_like(x, dtype=bool)
            right_mask[valley_global + 1:end_idx + 1] = True
            areas = []
            sp.plot(x, sig, pen=pg.mkPen(p.text_muted, width=1))
            for mask, rgb, name in ((left_mask, (52, 152, 219), "Peak 1"),
                                    (right_mask, (231, 76, 60), "Peak 2")):
                area = float(np.sum(sig[mask] - bg))
                areas.append(area)
                sp.addItem(pg.FillBetweenItem(
                    pg.PlotDataItem(x[mask], sig[mask]),
                    pg.PlotDataItem(x[mask], np.full(np.sum(mask), bg)),
                    brush=pg.mkBrush(*rgb, 110)))
                sp.plot(x[mask], sig[mask], pen=pg.mkPen(QColor(*rgb), width=2))
                lbl = pg.TextItem(f"{name}\n{area:,.0f} counts", color=QColor(*rgb), anchor=(0.5, 0))
                lbl.setPos(float(x[mask][np.argmax(sig[mask])]), top * 1.34)
                sp.addItem(lbl)
            sp.addItem(pg.InfiniteLine(pos=x[valley_global], angle=90,
                                       pen=pg.mkPen("#9b59b6", width=1.5, style=Qt.DashLine)))
            facts = (f"<span style='color:{p.text_secondary}'>Peak 1</span>  <b>{areas[0]:,.0f}</b> counts",
                     f"<span style='color:{p.text_secondary}'>Peak 2</span>  <b>{areas[1]:,.0f}</b> counts")
        else:
            seg = slice(start_idx, end_idx + 1)
            area = float(np.sum(sig[seg] - bg))
            sp.plot(x, sig, pen=pg.mkPen(p.accent, width=1.5))
            sp.addItem(pg.FillBetweenItem(
                pg.PlotDataItem(x[seg], sig[seg]),
                pg.PlotDataItem(x[seg], np.full(end_idx - start_idx + 1, bg)),
                brush=pg.mkBrush(52, 152, 219, 80)))
            lbl = pg.TextItem(f"One event\n{area:,.0f} counts", color=p.accent, anchor=(0.5, 0))
            lbl.setPos(float(x[start_idx + int(np.argmax(region))]), top * 1.34)
            sp.addItem(lbl)
            facts = (f"<span style='color:{p.text_secondary}'>Event</span>  <b>{area:,.0f}</b> counts", "")
        sp.addItem(pg.InfiniteLine(pos=bg, angle=0, pen=pg.mkPen(p.success, width=1, style=Qt.DashLine)))
        sp.addItem(pg.InfiniteLine(pos=threshold, angle=0, pen=pg.mkPen(p.danger, width=1, style=Qt.DashLine)))
        sp.setYRange(0, top * 1.38, padding=0)

        if single:
            checks = (("Only one maximum above the threshold, so there is no valley to test", False),
                      ("", None), ("", None))
        else:
            checks = ((f"Valley ratio  {ratio:.3f}  <  {valley_ratio:.2f}", ratio < valley_ratio),
                      (f"Left prominence  {left_prom:.1f}  ≥  {need:.1f}", left_prom >= need),
                      (f"Right prominence  {right_prom:.1f}  ≥  {need:.1f}", right_prom >= need))
        self._show_result((split, checks, facts), threshold)

    def _show_result(self, result, threshold):
        """Fill the result card with the split decision and the criteria checks."""
        p = theme.palette
        if result is None:
            self._res_head.setText("No event above the threshold")
            for mark, text in self._checks:
                mark.clear()
                text.clear()
            for f in self._facts:
                f.clear()
            return
        split, checks, facts = result
        self._res_head.setText("Split into two events" if split else "Not split: kept as one event")
        for (mark, text), (label, ok) in zip(self._checks, checks):
            mark.setText("" if ok is None else ("✓" if ok else "✗"))
            mark.setStyleSheet(f"color:{p.success if ok else p.danger}; font-weight:700;")
            text.setText(label)
        self._facts[0].setText(facts[0])
        self._facts[1].setText(facts[1])
        self._facts[2].setText(
            f"<span style='color:{p.text_secondary}'>Threshold</span>  <b>{threshold:.1f}</b> counts")


# ---------------------------------------------------------------------------
#  Help manager
# ---------------------------------------------------------------------------
class HelpManager:
    def __init__(self, parent=None):
        """Initialise the HelpManager and store dialog references.

        Args:
            parent (QWidget | None): Parent widget passed to child dialogs.
        """
        self.parent             = parent
        self.user_guide_dialog  = None
        self.detection_dialog   = None
        self.calibration_dialog = None

    def show_user_guide(self):
        """Show the user guide dialog."""
        try:
            from tools.tutorial import UserGuideDialog
        except ImportError:
            _itk_log.debug("Handled exception in show_user_guide")
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(
                self.parent, "User Guide",
                "User guide module is not available in this context.")
            return
        if not self.user_guide_dialog:
            self.user_guide_dialog = UserGuideDialog(self.parent)
        self.user_guide_dialog.show()
        self.user_guide_dialog.raise_()

    def show_detection_methods(self):
        """Show the Detection Methods dialog, creating it on first call.

        Args:
            None
        """
        if not self.detection_dialog:
            self.detection_dialog = DetectionMethodsDialog(self.parent)
        self.detection_dialog.show()
        self.detection_dialog.raise_()

    def show_calibration_methods(self):
        """Show the Calibration Methods dialog, creating it on first call.

        Args:
            None
        """
        if not self.calibration_dialog:
            self.calibration_dialog = CalibrationMethodsDialog(self.parent)
        self.calibration_dialog.show()
        self.calibration_dialog.raise_()


# ---------------------------------------------------------------------------
#  Detection Methods Dialog
# ---------------------------------------------------------------------------
def _help_colors():
    """Surface colours of the help windows for the current palette."""
    p = theme.palette
    dark = p.name == "dark"
    return {
        "content": p.bg_primary if dark else p.bg_secondary,
        "header": p.bg_sidebar_alt if dark else p.bg_tertiary,
        "card": p.bg_secondary if dark else "#ffffff",
        "input": p.bg_tertiary if dark else "#ffffff",
    }


_NOTE_TONES = {
    "#2980b9": "info", "#4a90d9": "info", "#3498db": "info",
    "#95a5a6": "neutral", "#7f8c8d": "neutral",
    "#f39c12": "warn", "#e67e22": "warn",
    "#27ae60": "ok", "#2ecc71": "ok",
    "#e74c3c": "danger", "#c0392b": "danger",
}


def _note_tone(border):
    """Map an old hard-coded accent colour to a theme-aware note tone."""
    return _NOTE_TONES.get(str(border or "").lower(), "info")


def _help_dialog_qss() -> str:
    """Shared QSS for the help windows (Detection Methods, Equations, About).

    Matches the Settings and Application Log windows: a header band, a
    segmented tab switch, rounded cards and rounded inputs, all from the
    live theme palette so light and dark modes both read well.
    """
    from widget.modern_controls import check_icon, chevron_icon, mix_colors

    p = theme.palette
    c = _help_colors()
    dark = p.name == "dark"
    tab_track = mix_colors(c["header"], p.text_primary, 0.06).name()
    hover = mix_colors(c["card"], p.text_primary, 0.06).name()
    up = chevron_icon(p.text_secondary, True)
    down = chevron_icon(p.text_secondary, False)
    tick = check_icon("#ffffff")
    tones = {
        "info": p.accent,
        "neutral": p.text_muted,
        "warn": p.warning,
        "ok": p.success,
        "danger": p.danger,
    }
    tint = 0.16 if dark else 0.08
    note_rules = "".join(
        f"""
        QLabel#helpNote[tone="{name}"] {{
            background: {mix_colors(c['card'], color, tint).name()};
            border: none;
            border-left: 3px solid {color};
            border-radius: 8px;
            padding: 10px 14px;
            font-size: 12px;
            color: {p.text_primary};
        }}"""
        for name, color in tones.items()
    )
    return f"""
        QWidget {{
            background-color: transparent;
            color: {p.text_primary};
        }}
        QDialog {{
            background-color: {c['content']};
            color: {p.text_primary};
        }}
        QWidget#helpContent {{
            background-color: {c['content']};
        }}
        QLabel {{
            background-color: transparent;
        }}
        QLabel#helpProse {{
            font-size: 13px;
            padding: 4px 2px;
        }}
        QLabel#helpEquation {{
            font-size: 13px;
            padding: 6px 14px;
            margin: 2px 0 2px 8px;
            border: none;
            border-left: 3px solid {p.accent};
        }}
        QLabel#helpCode {{
            background: {c['input']};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 10px 16px;
            font-family: "Menlo", "SF Mono", "Consolas", monospace;
            font-size: 12px;
        }}
        QLabel#helpFormulaBanner {{
            background: {mix_colors(c['card'], p.accent, tint).name()};
            border: 1px solid {mix_colors(c['card'], p.accent, 0.45).name()};
            border-radius: 10px;
            padding: 6px 12px;
            font-family: "Menlo", "SF Mono", "Consolas", monospace;
            font-size: 11px;
        }}
        QLabel#helpPlotTitle {{
            color: {p.text_muted};
            font-size: 12px;
            font-weight: 600;
            padding: 6px 2px 0 2px;
        }}
        QLabel#helpSecLabel {{
            color: {p.text_muted};
            font-size: 12px;
            font-weight: 600;
            padding: 2px 2px 0 2px;
        }}
        QFrame#helpPanel {{
            background-color: {c['card']};
            border: 1px solid {p.border};
            border-radius: 12px;
        }}
        QLabel#helpStepNum {{
            background: {mix_colors(c['card'], p.accent, 0.15).name()};
            color: {p.accent};
            border-radius: 10px;
            font-size: 11px;
            font-weight: 700;
            min-width: 20px;
            max-width: 20px;
            min-height: 20px;
            max-height: 20px;
        }}
        QLabel#helpStepText {{
            font-size: 12px;
        }}
        QLabel#helpEq {{
            background: {mix_colors(c['card'], p.accent, tint + 0.02).name()};
            border-radius: 8px;
            padding: 8px 10px;
            font-family: "Menlo", "SF Mono", "Consolas", monospace;
            font-size: 12px;
        }}
        QLabel#helpRef {{
            color: {p.text_muted};
            font-size: 10px;
        }}
        QLabel#helpRowName {{
            font-size: 12px;
        }}
        QLabel#helpResultHead {{
            font-size: 14px;
            font-weight: 700;
        }}
        QTableWidget#helpTable {{
            background: transparent;
            border: none;
            font-size: 12px;
            selection-background-color: {p.accent_soft};
            selection-color: {p.text_primary};
        }}
        QTableWidget#helpTable::item {{
            padding: 3px 6px;
            border-bottom: 1px solid {p.border_subtle if not dark else p.border};
        }}
        QTableWidget#helpTable QHeaderView::section {{
            background: transparent;
            color: {p.text_muted};
            border: none;
            border-bottom: 1px solid {p.border};
            font-size: 11px;
            font-weight: 600;
            padding: 4px 6px;
        }}
        QFrame#helpSidebar {{
            background-color: {c['header']};
            border: none;
            border-right: 1px solid {p.border};
        }}
        QLabel#helpBrand {{
            font-size: 17px;
            font-weight: 700;
            padding-left: 8px;
        }}
        QPushButton#helpNav {{
            text-align: left;
            padding: 0 12px;
            border: none;
            border-radius: 8px;
            background: transparent;
            color: {p.text_secondary};
            font-size: 13px;
            font-weight: 500;
            min-width: 0;
        }}
        QPushButton#helpNav:hover {{
            background: {mix_colors(c['header'], p.text_primary, 0.07).name()};
            color: {p.text_primary};
            border: none;
        }}
        QPushButton#helpNav:checked {{
            background: {mix_colors(c['header'], p.text_primary, 0.12).name()};
            color: {p.text_primary};
            font-weight: 600;
        }}
        QLabel#helpPageTitle {{
            font-size: 24px;
            font-weight: 700;
        }}
        QLabel#helpPageSub {{
            color: {p.text_secondary};
            font-size: 13px;
        }}
        QFrame#helpCard {{
            background-color: {p.plot_bg if dark else '#ffffff'};
            border: 1px solid {p.border};
            border-radius: 12px;
        }}
        QLabel#helpChip {{
            background: {mix_colors(c['content'], p.accent, 0.14).name()};
            color: {p.accent};
            border-radius: 9px;
            padding: 2px 10px;
        }}
        QPushButton#helpLinkRow {{
            background: transparent;
            border: none;
            border-radius: 8px;
            min-width: 0;
            padding: 0;
            text-align: left;
        }}
        QPushButton#helpLinkRow:hover {{
            background: {hover};
        }}
        QLabel#helpLinkTitle {{
            font-size: 13px;
            font-weight: 600;
        }}
        QLabel#helpLinkValue {{
            color: {p.text_secondary};
            font-size: 12px;
        }}
        QLabel#helpSection {{
            font-size: 15px;
            font-weight: 700;
            padding-top: 6px;
        }}
        QLabel#helpMuted {{
            color: {p.text_secondary};
            font-size: 11px;
        }}
        QLabel#helpAccentText {{
            color: {p.accent};
            font-size: 11px;
            font-weight: 600;
        }}
        QFrame#helpDivider {{
            background: {p.border};
            border: none;
            max-height: 1px;
            min-height: 1px;
            margin: 4px 0;
        }}
        {note_rules}
        QTabWidget::pane {{
            border: none;
            background: transparent;
            top: 0;
        }}
        QTabWidget::tab-bar {{
            left: 0;
        }}
        QTabBar {{
            background: transparent;
            qproperty-drawBase: 0;
        }}
        QTabBar::tab {{
            background: {tab_track};
            color: {p.text_secondary};
            border: 1px solid {p.border};
            border-left: none;
            border-right: none;
            padding: 6px 14px;
            margin: 0;
            font-size: 12px;
            font-weight: 500;
        }}
        QTabBar::tab:first {{
            border-left: 1px solid {p.border};
            border-top-left-radius: 9px;
            border-bottom-left-radius: 9px;
        }}
        QTabBar::tab:last {{
            border-right: 1px solid {p.border};
            border-top-right-radius: 9px;
            border-bottom-right-radius: 9px;
        }}
        QTabBar::tab:only-one {{
            border: 1px solid {p.border};
            border-radius: 9px;
        }}
        QTabBar::tab:hover:!selected {{
            color: {p.text_primary};
        }}
        QTabBar::tab:selected {{
            background: {c['card']};
            color: {p.text_primary};
            font-weight: 600;
        }}
        QScrollArea {{
            border: none;
            background: transparent;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
            margin: 2px;
            border: none;
        }}
        QScrollBar::handle:vertical {{
            background: {p.border if not dark else p.disabled};
            border-radius: 3px;
            min-height: 24px;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 10px;
            margin: 2px;
            border: none;
        }}
        QScrollBar::handle:horizontal {{
            background: {p.border if not dark else p.disabled};
            border-radius: 3px;
            min-width: 24px;
        }}
        QScrollBar::handle:hover {{
            background: {p.text_muted};
        }}
        QScrollBar::add-line, QScrollBar::sub-line,
        QScrollBar::add-page, QScrollBar::sub-page {{
            background: none;
            width: 0;
            height: 0;
        }}
        QPushButton {{
            background-color: {c['card']};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 6px 16px;
            font-weight: 600;
            min-width: 70px;
        }}
        QPushButton:hover {{
            background-color: {hover};
            border-color: {p.text_muted};
        }}
        QGraphicsView QPushButton {{
            min-width: 0px;
            padding: 0px;
        }}
        QPushButton:default {{
            background-color: {p.accent};
            color: #ffffff;
            border: 1px solid {p.accent};
        }}
        QPushButton:default:hover {{
            background-color: {p.accent_hover};
        }}
        QGroupBox {{
            background-color: {c['card']};
            border: 1px solid {p.border};
            border-radius: 12px;
            margin-top: 22px;
            padding: 12px 10px 10px 10px;
            font-size: 11px;
            font-weight: 700;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 4px;
            top: 2px;
            padding: 0 2px;
            color: {p.text_muted};
            background: transparent;
        }}
        QGroupBox QLabel {{
            font-size: 12px;
            font-weight: 400;
        }}
        QDialog QLineEdit, QDialog QComboBox, QDialog QSpinBox, QDialog QDoubleSpinBox {{
            background-color: {c['input']};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 7px;
            padding: 3px 8px;
            min-height: 20px;
            font-size: 12px;
            font-weight: 400;
            selection-background-color: {p.accent};
        }}
        QDialog QLineEdit:hover, QDialog QComboBox:hover,
        QDialog QSpinBox:hover, QDialog QDoubleSpinBox:hover {{
            border-color: {p.text_muted};
        }}
        QDialog QLineEdit:focus, QDialog QComboBox:focus,
        QDialog QSpinBox:focus, QDialog QDoubleSpinBox:focus {{
            border-color: {p.accent};
        }}
        QDialog QComboBox::drop-down {{
            border: none;
            width: 22px;
        }}
        QDialog QComboBox::down-arrow {{
            image: url({down});
            width: 10px;
            height: 10px;
        }}
        QDialog QComboBox QAbstractItemView {{
            background: {c['card']};
            color: {p.text_primary};
            border: 1px solid {p.border};
            selection-background-color: {p.accent_soft};
            selection-color: {p.text_primary};
            outline: 0;
        }}
        QDialog QSpinBox, QDialog QDoubleSpinBox {{
            padding-right: 20px;
        }}
        QDialog QSpinBox::up-button, QDialog QDoubleSpinBox::up-button,
        QDialog QSpinBox::down-button, QDialog QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            width: 18px;
            border: none;
            background: transparent;
        }}
        QDialog QSpinBox::up-button, QDialog QDoubleSpinBox::up-button {{
            subcontrol-position: top right;
            margin-top: 3px;
        }}
        QDialog QSpinBox::down-button, QDialog QDoubleSpinBox::down-button {{
            subcontrol-position: bottom right;
            margin-bottom: 3px;
        }}
        QDialog QSpinBox::up-arrow, QDialog QDoubleSpinBox::up-arrow {{
            image: url({up});
            width: 9px;
            height: 9px;
        }}
        QDialog QSpinBox::down-arrow, QDialog QDoubleSpinBox::down-arrow {{
            image: url({down});
            width: 9px;
            height: 9px;
        }}
        QCheckBox {{
            spacing: 8px;
            font-size: 12px;
            font-weight: 400;
        }}
        QCheckBox::indicator {{
            width: 16px;
            height: 16px;
            border-radius: 5px;
        }}
        QCheckBox::indicator:unchecked {{
            border: 1px solid {p.text_muted if dark else p.border};
            background-color: {c['input']};
        }}
        QCheckBox::indicator:unchecked:hover {{
            border-color: {p.accent};
        }}
        QCheckBox::indicator:checked {{
            border: 1px solid {p.accent};
            background-color: {p.accent};
            image: url({tick});
        }}
        QSlider {{
            min-height: 20px;
        }}
        QSlider::groove:horizontal {{
            height: 4px;
            background: {p.border if not dark else p.bg_tertiary};
            border: none;
            border-radius: 2px;
        }}
        QSlider::sub-page:horizontal {{
            background: {p.accent};
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: #ffffff;
            border: 1px solid {p.border if not dark else p.disabled};
            width: 14px;
            height: 14px;
            margin: -6px 0;
            border-radius: 8px;
        }}
        QSlider::handle:horizontal:hover {{
            border-color: {p.accent};
        }}
    """



# ===========================================================================
# CPLN Lookup Table — helpers and widgets
# ===========================================================================

def _lut_load():
    """
    Load cpln_quantiles.npz from the app resource folder.
    Returns (lambdas, sigmas, ys, quantiles) or None on failure.
    """
    try:
        path = get_resource_path("processing/cpln_quantiles.npz")
        if not path.exists():
            path = get_resource_path("processing/cpln_quantiles.npz")
        if not path.exists():
            path = get_resource_path("cpln_quantiles.npz")
        data = np.load(path)
        return (data["lambdas"], data["sigmas"],
                data["ys"],     data["quantiles"])
    except Exception as e:
        _itk_log.exception("Handled exception in _lut_load")
        _itk_log.error(f"[LUT] Could not load cpln_quantiles.npz: {e}")
        return None


def _lut_color_for(v, mn, mx):
    """Map a value to a blue-white-red colour string + luminance."""
    t = (v - mn) / (mx - mn) if mx > mn else 0.0
    t = max(0.0, min(1.0, t))
    stops = [
        (0.043,0.369,0.627),(0.129,0.569,0.800),(0.259,0.710,0.855),
        (0.569,0.851,0.918),(0.894,0.957,0.980),(0.996,0.878,0.565),
        (0.992,0.682,0.380),(0.957,0.427,0.263),(0.843,0.188,0.153),
    ]
    n  = len(stops)
    si = min(int(t * (n - 1)), n - 2)
    lt = t * (n - 1) - si
    a, b = stops[si], stops[si + 1]
    r  = int((a[0] + (b[0]-a[0])*lt) * 255)
    g  = int((a[1] + (b[1]-a[1])*lt) * 255)
    bl = int((a[2] + (b[2]-a[2])*lt) * 255)
    return f"rgb({r},{g},{bl})", 0.299*r + 0.587*g + 0.114*bl


def _lut_info(html, bg="#eaf4fb", border="#2980b9"):
    """Create a note QLabel with a coloured left bar that follows the theme.

    Args:
        html (str): HTML content for the label.
        bg (str): Ignored; kept so existing callers still work.
        border (str): Old accent colour, used to pick the note tone
            (info, neutral, warn, ok or danger).

    Returns:
        QLabel: Note label styled by the help window style sheet.
    """
    lbl = QLabel(html)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setObjectName("helpNote")
    lbl.setProperty("tone", _note_tone(border))
    return lbl


def _lut_eq(html):
    """Create a monospaced equation QLabel styled by the help window style sheet.

    Args:
        html (str): HTML content containing the equation(s).

    Returns:
        QLabel: Equation label.
    """
    lbl = QLabel(html)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setObjectName("helpCode")
    return lbl


def _lut_ref(text):
    """Create a small muted reference citation QLabel.

    Args:
        text (str): Plain text citation string.

    Returns:
        QLabel: Muted reference label with a document emoji prefix.
    """
    p = theme.palette
    lbl = QLabel(f"<span style='color:{p.text_muted};font-size:10px;'>📄 {text}</span>")
    lbl.setTextFormat(Qt.RichText)
    return lbl


def _lut_section(title):
    """Create a section heading QLabel styled by the help window style sheet.

    Args:
        title (str): Section heading text.

    Returns:
        QLabel: Heading label.
    """
    lbl = QLabel(title)
    lbl.setObjectName("helpSection")
    return lbl


def _lut_hline():
    """Create a thin horizontal divider styled by the help window style sheet.

    Returns:
        QFrame: Divider widget.
    """
    f = QFrame()
    f.setObjectName("helpDivider")
    return f


def _lut_scroll(widgets):
    """Wrap a list of widgets in a vertical scroll area suitable for LUT sub-tabs.

    Args:
        widgets (list[QWidget | None]): Widgets to stack; None inserts spacing.

    Returns:
        QScrollArea: Configured scroll area containing all widgets.
    """
    w = QWidget(); w.setObjectName("helpContent"); w.setAutoFillBackground(True)
    lay = QVBoxLayout(w)
    lay.setContentsMargins(20, 14, 20, 20)
    lay.setSpacing(10)
    for item in widgets:
        lay.addWidget(item) if item else lay.addSpacing(8)
    lay.addStretch()
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QScrollArea.NoFrame)
    sa.viewport().setAutoFillBackground(False)
    sa.setWidget(w)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return sa


# ── Heatmap widget ─────────────────────────────────────────────────────────────
class _LUTHeatmapWidget(QWidget):
    """Colour-coded threshold grid loaded directly from cpln_quantiles.npz.

    Improvements over the original:
    - Fully theme-aware (dark-mode safe) — no hardcoded light colours.
    - Heatmap grid is horizontally centred inside a scroll area.
    - Row *and* column of the selected cell are highlighted with a subtle
      accent ring so the user can trace λ and σ at a glance.
    - The info bar at the top of the heatmap sub-tab is now inside this
      widget so it re-reads the theme when the dialog is re-shown.
    - A compact "selected cell" details strip lives below the grid.
    """

    def __init__(self, parent=None):
        """Build the interactive heatmap grid with alpha dropdown, centred grid, and details strip.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self._selected = None
        self._cells    = {}
        self._row_lbls = {}
        self._col_lbls = {}
        self._mn = self._mx = 0.0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        self._lut = _lut_load()

        if self._lut is None:
            lay.addWidget(_lut_info(
                "⚠️  cpln_quantiles.npz not found.  "
                "Place the file in the app resources folder and reopen this dialog.",
                bg="#fdecea", border="#e74c3c",
            ))
            return

        lambdas, sigmas, ys, quantiles = self._lut
        self._lambdas   = lambdas
        self._sigmas    = sigmas
        self._ys        = ys
        self._quantiles = quantiles

        self._li = list(range(0, len(lambdas), max(1, len(lambdas) // 15)))
        self._si = list(range(0, len(sigmas),  max(1, len(sigmas)  // 15)))

        targets = [1 - 1e-6, 1 - 1e-4, 1 - 1e-2]
        self._yi_choices = [int(np.argmin(np.abs(ys - t))) for t in targets]
        alpha_labels = ["α = 1×10⁻⁶", "α = 1×10⁻⁴", "α = 0.01"]

        ctrl = QHBoxLayout()
        p = theme.palette
        lbl_a = QLabel("<b>Error rate α:</b>")
        lbl_a.setStyleSheet(f"color:{p.text_primary};")
        ctrl.addWidget(lbl_a)
        self._cb = QComboBox()
        for lbl in alpha_labels:
            self._cb.addItem(lbl)
        self._cb.currentIndexChanged.connect(self._draw)
        ctrl.addWidget(self._cb)
        ctrl.addStretch()
        self._hint = QLabel()
        self._hint.setTextFormat(Qt.RichText)
        ctrl.addWidget(self._hint)
        lay.addLayout(ctrl)

        self._grid_w   = QWidget()
        self._grid_lay = QGridLayout(self._grid_w)
        self._grid_lay.setSpacing(2)
        self._grid_lay.setContentsMargins(0, 0, 0, 0)

        centre_w   = QWidget()
        centre_lay = QHBoxLayout(centre_w)
        centre_lay.setContentsMargins(0, 0, 0, 0)
        centre_lay.addStretch()
        centre_lay.addWidget(self._grid_w)
        centre_lay.addStretch()

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.NoFrame)
        sa.setWidget(centre_w)
        lay.addWidget(sa, stretch=1)


        self._legend = QLabel()
        self._legend.setTextFormat(Qt.RichText)
        self._legend.setAlignment(Qt.AlignCenter)
        lay.addWidget(self._legend)

        self._draw()

    # ------------------------------------------------------------------
    def _theme_colours(self):
        """Return current palette convenience shorthand."""
        return theme.palette

    def _draw(self):
        """Rebuild the full heatmap grid for the currently selected alpha level.

        Args:
            None
        """
        p  = self._theme_colours()
        gl = self._grid_lay
        yi = self._yi_choices[self._cb.currentIndex()]

        self._hint.setText(
            f"<span style='color:{p.text_muted};font-size:11px;'>"
            "Warm = high threshold · "
            "<b style='color:{};'>Click</b> a cell to pin details"
            "</span>".format(p.accent)
        )


        for i in reversed(range(gl.count())):
            w = gl.itemAt(i).widget()
            if w:
                w.deleteLater()
        self._cells    = {}
        self._row_lbls = {}
        self._col_lbls = {}
        self._selected = None

        lam  = self._lambdas
        sig  = self._sigmas
        q    = self._quantiles
        data = [[float(q[li, si, yi]) for si in self._si] for li in self._li]
        mn   = min(v for row in data for v in row)
        mx   = max(v for row in data for v in row)
        self._mn, self._mx = mn, mx

        corner = QLabel("λ \\ σ")
        corner.setStyleSheet(
            f"font-size:10px; font-weight:bold; color:{p.text_primary};"
        )
        gl.addWidget(corner, 0, 0)

        for j, si in enumerate(self._si):
            h = QLabel(f"<b>{sig[si]:.2f}</b>")
            h.setAlignment(Qt.AlignCenter)
            h.setStyleSheet(f"font-size:10px; color:{p.text_primary};")
            gl.addWidget(h, 0, j + 1)
            self._col_lbls[j] = h

        for i, li in enumerate(self._li):
            row_lbl = QLabel(f"{lam[li]:.4g}")
            row_lbl.setStyleSheet(
                f"font-size:10px; color:{p.text_secondary}; padding-right:4px;"
            )
            row_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            gl.addWidget(row_lbl, i + 1, 0)
            self._row_lbls[i] = row_lbl

            for j, si in enumerate(self._si):
                val = data[i][j]
                bg_col, lum = _lut_color_for(val, mn, mx)
                fg = "#111" if lum > 128 else "#fff"
                cell = QLabel(f"{val:.1f}")
                cell.setAlignment(Qt.AlignCenter)
                cell.setFixedSize(50, 24)
                cell.setStyleSheet(
                    f"background:{bg_col}; color:{fg}; font-size:9px; "
                    f"border-radius:3px; padding:1px 2px; border:1px solid transparent;"
                )
                cell.setToolTip(
                    f"λ = {lam[li]:.4g}\n"
                    f"σ = {sig[si]:.3f}\n"
                    f"Threshold = {val:.3f} counts"
                )
                cell.setProperty("row_i",  i)
                cell.setProperty("col_j",  j)
                cell.setProperty("lambda", float(lam[li]))
                cell.setProperty("sigma",  float(sig[si]))
                cell.setProperty("val",    val)
                cell.setProperty("bg",     bg_col)
                cell.setProperty("fg",     fg)
                cell.mousePressEvent = self._make_click_handler(cell)
                gl.addWidget(cell, i + 1, j + 1)
                self._cells[(i, j)] = cell

        stops = ["#0b5fa0","#218dcc","#42b5da","#91d9ea","#e4f4fb",
                 "#fee080","#fd9e41","#f56940","#d73027"]
        self._legend.setText(
            f"<div style='display:inline-block;width:320px;height:12px;"
            f"background:linear-gradient(to right,{','.join(stops)});"

        )

    # ------------------------------------------------------------------
    def _make_click_handler(self, cell):
        """Return a mousePressEvent function bound to *cell*."""
        def _handler(event):
            """Forward a mouse-press event to _select_cell for the bound cell.

            Args:
                event (QMouseEvent): The mouse-press event (unused).
            """
            self._select_cell(cell)
        return _handler

    def _select_cell(self, cell):
        """Handle a cell click: highlight its row/column and update the details strip.

        Args:
            cell (QLabel): The cell widget that was clicked.
        """
        p   = self._theme_colours()
        i   = cell.property("row_i")
        j   = cell.property("col_j")
        lam = cell.property("lambda")
        sig = cell.property("sigma")
        val = cell.property("val")

        prev = self._selected
        if prev is not None:
            pi, pj = prev
            for (ri, rj), c in self._cells.items():
                if ri == pi or rj == pj:
                    self._reset_cell_style(c)
            if pi in self._row_lbls:
                self._row_lbls[pi].setStyleSheet(
                    f"font-size:10px; color:{p.text_secondary}; padding-right:4px;"
                )
            if pj in self._col_lbls:
                self._col_lbls[pj].setStyleSheet(
                    f"font-size:10px; color:{p.text_primary};"
                )

        self._selected = (i, j)
        for (ri, rj), c in self._cells.items():
            if ri == i or rj == j:
                bg_c = c.property("bg")
                fg_c = c.property("fg")
                c.setStyleSheet(
                    f"background:{bg_c}; color:{fg_c}; font-size:9px; "
                    f"border-radius:3px; padding:1px 2px; "
                    f"border:2px solid {p.accent};"
                )
        cell.setStyleSheet(
            f"background:{cell.property('bg')}; color:{cell.property('fg')}; "
            f"font-size:9px; border-radius:3px; padding:1px 2px; "
            f"border:2px solid {p.accent}; font-weight:bold;"
        )
        if i in self._row_lbls:
            self._row_lbls[i].setStyleSheet(
                f"font-size:10px; font-weight:bold; color:{p.accent}; padding-right:4px;"
            )
        if j in self._col_lbls:
            self._col_lbls[j].setStyleSheet(
                f"font-size:10px; font-weight:bold; color:{p.accent};"
            )

     
    def _reset_cell_style(self, cell):
        """Restore a cell to its default (unselected) stylesheet."""
        bg_c = cell.property("bg")
        fg_c = cell.property("fg")
        cell.setStyleSheet(
            f"background:{bg_c}; color:{fg_c}; font-size:9px; "
            f"border-radius:3px; padding:1px 2px; border:1px solid transparent;"
        )


# ── Profile widget ─────────────────────────────────────────────────────────────
class _LUTProfileWidget(QWidget):
    """Threshold vs λ loaded directly from cpln_quantiles.npz."""

    def __init__(self, parent=None):
        """Build the λ-profile plot from cpln_quantiles.npz at a fixed sigma of 0.47.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        lut = _lut_load()

        if lut is None:
            lay.addWidget(_lut_info(
                "⚠️  cpln_quantiles.npz not found.",
                bg="#fdecea", border="#e74c3c",
            ))
            return

        lambdas, sigmas, ys, quantiles = lut

        si = int(np.argmin(np.abs(sigmas - 0.47)))

        plot = EnhancedPlotWidget()
        plot.setLabel("bottom", "λ  (background counts / dwell)")
        plot.setLabel("left",   "Detection threshold  (counts)")
        plot.setLogMode(x=True, y=False)
        plot.addLegend(offset=(10, 10))
        plot.setMinimumHeight(320)
        lay.addWidget(_plot_card(plot), stretch=1)

        targets = {"α = 1×10⁻⁶": (1-1e-6, "#2980b9"),
                   "α = 1×10⁻⁴": (1-1e-4, "#27ae60"),
                   "α = 0.01":   (1-1e-2, "#e74c3c")}

        for label, (y_target, col) in targets.items():
            yi = int(np.argmin(np.abs(ys - y_target)))
            vals = quantiles[:, si, yi].astype(float)
            plot.plot(
                lambdas, vals,
                pen=pg.mkPen(col, width=2.5), name=label,
                symbol="o", symbolSize=4, symbolBrush=col, symbolPen=None,
            )

        lay.addWidget(_lut_ref(
            "Data: cpln_quantiles.npz (Lockwood et al., 2025). "
            "α = 10⁻⁶ is the IsotopeTrack default."
        ))


class DetectionMethodsDialog(QDialog):

    def __init__(self, parent=None):
        """Initialise the Detection Methods dialog with all five sub-tabs.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Detection Methods - IsotopeTrack")

        screen = QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            w = min(1500, int(avail.width() * 0.85))
            h = min(950, int(avail.height() * 0.85))
        else:
            w, h = 1200, 800
        self.resize(w, h)

        _build_sidebar_window(self, "Detection Methods", [
            ("Signal Simulator", "fa6s.wave-square",
             "Simulate a spICP-ToF-MS trace and see which events the detection method "
             "keeps. Compound Poisson background, compound Poisson-lognormal particles "
             "(Lockwood et al., JAAS 2025).",
             self._tab_simulator()),
            ("Peak Integration", "fa6s.chart-area",
             "Compare how each method sets the integration bounds and the area of an event.",
             self._tab_integration()),
            ("Iterative Threshold", "fa6s.arrows-rotate",
             "How the threshold and the background λ are refined together until they converge.",
             self._tab_iterative()),
            ("Watershed Splitting", "fa6s.code-branch",
             "Separate the signals of two particles that arrive in the same ion cloud.",
             self._tab_watershed()),
            ("Lookup Table", "fa6s.table-cells",
             "Compound Poisson-lognormal detection thresholds for each λ and σ. "
             "Lockwood et al., J. Anal. At. Spectrom. 2025, 40, 2633–2640 · "
             "DOI: 10.1039/d5ja00230c",
             self._tab_lut()),
        ])

        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        """Reapply the palette-aware QSS whenever the theme changes.

        Args:
            None
        """
        self.setStyleSheet(_help_dialog_qss())
        _tint_nav(self)
        vis = getattr(self, "_integration_vis", None)
        if vis is not None:
            vis.update_visualization()
        vis = getattr(self, "_iterative_vis", None)
        if vis is not None:
            vis._run_iteration()
        vis = getattr(self, "_watershed_vis", None)
        if vis is not None:
            vis._update()

    def showEvent(self, event):
        """Reapply the theme each time the dialog becomes visible."""
        self.apply_theme()
        super().showEvent(event)

    def _tab_simulator(self):
        """Build the Signal Simulator sub-tab containing the interactive visualiser.

        Args:
            None

        Returns:
            QWidget: Tab content widget.
        """
        w   = QWidget()
        w.setObjectName("helpContent")
        w.setAutoFillBackground(True)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.addWidget(InteractiveEquationVisualizer())
        return w

    def _tab_integration(self):
        """Build the Peak Integration sub-tab with method description and visualiser.

        Args:
            None

        Returns:
            QScrollArea: Scrollable tab content.
        """
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        cw = QWidget()
        cw.setObjectName("helpContent")
        cw.setAutoFillBackground(True)
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(20, 16, 20, 24)
        cl.setSpacing(10)
        cl.setContentsMargins(0, 0, 12, 16)
        cl.addWidget(_lut_info(
            "<p style='margin-top:0'>IsotopeTrack supports three integration approaches for quantifying "
            "the total signal of a detected nanoparticle event. "
            "Use the selector below to compare how each method defines the "
            "integration bounds and the resulting area.</p>"
            "<p><b>Background:</b> integrates from where the signal returns to the "
            "background level — captures the full ion cloud (default).<br>"
            "<b>Threshold:</b> integrates only bins exceeding the detection threshold "
            "— more conservative, avoids noise tails.<br>"
            "<b>Midpoint:</b> integrates from (background + threshold) / 2 — "
            "a compromise between the two.</p>",
            border="#2980b9",
        ))
        self._integration_vis = PeakIntegrationVisualizer()
        cl.addWidget(self._integration_vis)
        scroll.setWidget(cw)
        return scroll

    def _tab_iterative(self):
        """Build the Iterative Threshold sub-tab containing the convergence visualiser.

        The visualiser fits the window; its left column scrolls on its own.

        Returns:
            QWidget: Page content.
        """
        self._iterative_vis = IterativeThresholdVisualizer()
        self._iterative_vis.setMinimumHeight(0)
        return self._iterative_vis

    def _tab_watershed(self):
        """Build the Watershed Splitting sub-tab containing the splitting visualiser.

        The visualiser fits the window; its left column scrolls on its own.

        Returns:
            QWidget: Page content.
        """
        self._watershed_vis = WatershedSplittingVisualizer()
        self._watershed_vis.setMinimumHeight(0)
        return self._watershed_vis

    def _tab_lut(self):
        """CPLN lookup table — Heatmap and λ Profile sub-tabs."""
        outer = QWidget()
        outer.setObjectName("helpContent")
        outer.setAutoFillBackground(True)
        lay = QVBoxLayout(outer)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)
        lay.setContentsMargins(0, 0, 0, 0)
        sub = QTabWidget()
        sub.setDocumentMode(True)
        sub.addTab(self._lut_sub_heatmap(),  "Heatmap (λ × σ)")
        sub.addTab(self._lut_sub_profile(),  "λ Profile")
        lay.addWidget(sub, stretch=1)
        return outer


    def _lut_sub_heatmap(self):
        """Build the Heatmap sub-tab with the interactive threshold grid and references.

        Args:
            None

        Returns:
            QWidget: Tab content widget containing the heatmap and reference list.
        """
        w = QWidget(); w.setObjectName("helpContent"); w.setAutoFillBackground(True)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)
        lay.addWidget(_lut_info(
            "Each cell shows the detection threshold (counts) for a (λ, σ) pair at "
            "the selected α level. <b>Warm colours = higher threshold.</b> "
            "Switch α using the dropdown. Hover over any cell for the exact value. "
            "<b>Click</b> a cell to pin λ, σ, and threshold details below the grid.",
            bg="#eaf4fb", border="#2980b9",
        ))
        lay.addWidget(_LUTHeatmapWidget(), stretch=1)
        lay.addWidget(_lut_hline())
        lay.addWidget(_lut_section("References"))
        lay.addWidget(_lut_info(
            "<ol>"
            "<li>Lockwood T.E. et al. <i>J. Anal. At. Spectrom.</i> <b>2025</b>, 40, 2633. "
            "DOI: 10.1039/d5ja00230c</li>"
            "<li>Lockwood T.E. et al. <i>J. Anal. At. Spectrom.</i> <b>2024</b>, 40, 130.</li>"
            "</ol>",
            bg="#f8f9fa", border="#95a5a6",
        ))
        return w

    def _lut_sub_profile(self):
        """Build the λ Profile sub-tab with the threshold-vs-lambda line chart.

        Args:
            None

        Returns:
            QWidget: Tab content widget containing the profile plot.
        """
        w = QWidget(); w.setObjectName("helpContent"); w.setAutoFillBackground(True)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)
        lay.addWidget(_LUTProfileWidget(), stretch=1)
        return w




def _plot_card(plot):
    """Put a plot in a rounded card that matches the help window style.

    Args:
        plot (QWidget): Plot widget to wrap.

    Returns:
        QFrame: Card containing the plot.
    """
    card = QFrame()
    card.setObjectName("helpCard")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(8, 8, 8, 8)
    lay.addWidget(plot)
    return card


def _build_sidebar_window(dialog, title, pages):
    """Lay out a help window as a sidebar of pages and the selected page.

    Each page shows a large title and a short subtitle above its content,
    like the Settings window.

    Args:
        dialog (QDialog): Window to fill.
        title (str): Heading at the top of the sidebar.
        pages (list[tuple]): ``(label, icon, subtitle, widget)`` for each page.
            The label is also the page title; write ``&&`` for an ampersand.
    """
    root = QHBoxLayout(dialog)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)

    side = QFrame()
    side.setObjectName("helpSidebar")
    side.setFixedWidth(236)
    sl = QVBoxLayout(side)
    sl.setContentsMargins(12, 22, 12, 16)
    sl.setSpacing(2)
    brand = QLabel(title)
    brand.setObjectName("helpBrand")
    sl.addWidget(brand)
    sl.addSpacing(16)

    stack = QStackedWidget()
    group = QButtonGroup(dialog)
    group.setExclusive(True)
    buttons = []

    def _show(index):
        stack.setCurrentIndex(index)
        buttons[index].setChecked(True)

    for index, (label, icon, subtitle, widget) in enumerate(pages):
        btn = QPushButton(label)
        btn.setObjectName("helpNav")
        btn.setCheckable(True)
        btn.setFixedHeight(36)
        btn.setIconSize(QSize(14, 14))
        btn.setCursor(Qt.PointingHandCursor)
        btn.setProperty("iconName", icon)
        btn.clicked.connect(lambda _=False, i=index: _show(i))
        group.addButton(btn)
        buttons.append(btn)
        sl.addWidget(btn)

        page = QWidget()
        page.setObjectName("helpContent")
        pl = QVBoxLayout(page)
        pl.setContentsMargins(36, 28, 36, 20)
        pl.setSpacing(4)
        heading = QLabel(label.replace("&&", "&"))
        heading.setObjectName("helpPageTitle")
        pl.addWidget(heading)
        sub = QLabel(subtitle)
        sub.setObjectName("helpPageSub")
        sub.setWordWrap(True)
        pl.addWidget(sub)
        pl.addSpacing(16)
        pl.addWidget(widget, 1)
        stack.addWidget(page)

    sl.addStretch()
    root.addWidget(side)
    root.addWidget(stack, 1)
    dialog._help_nav = buttons
    dialog._help_stack = stack
    dialog.show_page = _show
    _show(0)


def _tint_nav(dialog):
    """Recolour the sidebar icons of *dialog* for the current theme."""
    p = theme.palette
    for btn in getattr(dialog, "_help_nav", []):
        btn.setIcon(qta.icon(btn.property("iconName"),
                             color=p.text_secondary, color_on=p.text_primary))


def _styled_label(html, bg=None, border=None):
    """
    Rich-text prose label styled by the help window style sheet.

    Args:
        html (str): HTML content for the label.
        bg: Ignored (kept for backwards compatibility).
        border: Ignored (kept for backwards compatibility).

    Returns:
        QLabel: Rich-text label with no box.
    """
    lbl = QLabel(html)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    lbl.setObjectName("helpProse")
    return lbl


def _equation_label(html):
    """
    Equation block with a thin accent bar on the left.

    Args:
        html (str): HTML content containing the equation(s).

    Returns:
        QLabel: Equation-styled label.
    """
    lbl = QLabel(html)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText)
    lbl.setObjectName("helpEquation")
    lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return lbl


class CalibrationMethodsDialog(QDialog):
    """Dialog displaying calibration method descriptions and equations."""

    def __init__(self, parent=None):
        """Initialise the Calibration Methods dialog with Overview, Ionic, and Transport tabs.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Equations – IsotopeTrack")
        self.resize(980, 780)

        _build_sidebar_window(self, "Equations", [
            ("Sensitivity", "fa6s.chart-line",
             "Signal of dissolved standards against their concentration; the model "
             "with the highest R² is used.",
             self._tab_ionic()),
            ("Transport Rate", "fa6s.droplet",
             "How the transport rate η is calculated, with the equations of each method.",
             self._tab_transport()),
            ("Detection && SIA", "fa6s.magnifying-glass",
             "Detection thresholds and the single-ion area (SIA) equations.",
             self._topic_tab("detection")),
            ("Quantification", "fa6s.scale-balanced",
             "From counts to mass, moles, diameter and concentration.",
             self._topic_tab("quantification")),
            ("Clustering", "fa6s.circle-nodes",
             "How particles are grouped by their composition.",
             self._topic_tab("clustering")),
        ])

        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        """Reapply the palette-aware QSS whenever the theme changes.

        Args:
            None
        """
        self.setStyleSheet(_help_dialog_qss())
        _tint_nav(self)

    def showEvent(self, event):
        """Reapply the theme each time the dialog becomes visible."""
        self.apply_theme()
        super().showEvent(event)

    def _img(self, path, w=600, h=400):
        """
        Load and scale an image resource into a QLabel.

        Args:
            path (str): Relative path under the resource directory.
            w (int): Maximum display width.
            h (int): Maximum display height.

        Returns:
            QLabel: Label containing the scaled pixmap, or an error message.
        """
        try:
            pm = QPixmap(str(get_resource_path(path)))
            if not pm.isNull():
                lbl = QLabel()
                lbl.setPixmap(
                    pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
                lbl.setAlignment(Qt.AlignCenter)
                return lbl
        except Exception:
            _itk_log.exception("Handled exception in _img")
        return QLabel(f"<i style='color:red'>Image not found: {path}</i>")

    def _scroll(self, *widgets):
        """
        Wrap an arbitrary number of widgets inside a scrollable area.

        Uses the same auto-fill-background trick as the User Guide dialog
        so the content widget actually paints the theme background on
        macOS instead of falling back to white.

        Args:
            *widgets: Widgets to add vertically inside the scroll area.

        Returns:
            QScrollArea: Scrollable container widget.
        """
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        sc.viewport().setAutoFillBackground(False)

        cw = QWidget()
        cw.setObjectName("helpContent")
        cw.setAutoFillBackground(True)
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(0, 0, 12, 24)
        cl.setSpacing(10)
        for w in widgets:
            cl.addWidget(w)
        cl.addStretch()
        sc.setWidget(cw)
        return sc


    def _tab_ionic(self):
        """
        Build the Sensitivity tab: intro, figure, and the LaTeX equations
        with worked examples and clickable references.

        Returns:
            QScrollArea: Tab widget with description, image and equations.
        """
        return self._scroll(
            _styled_label(
                "<h2>Ionic Calibration (Sensitivity)</h2>"
                "<p>Standard solutions of known concentration are measured "
                "and a regression of signal (counts·s⁻¹) vs. concentration "
                "is performed. IsotopeTrack fits three models automatically "
                "and selects the one with the highest R².</p>",
                bg="#eef4ff", border="#4a90d9",
            ),
            self._img("images/ionic_calibration.png"),
            self._equations_widget("sensitivity"),
        )


    def _topic_tab(self, topic_key):
        """
        Build a scrollable tab from one equations-reference topic, with
        LaTeX equations, parameter definitions, worked examples and
        references.

        Args:
            topic_key (str): Topic key ('detection', 'quantification',
                'clustering').

        Returns:
            QWidget: Scrollable tab widget.
        """
        return self._scroll(self._equations_widget(topic_key))

    def _equations_widget(self, topic_key):
        """
        Safely build the equations widget for one topic.

        Args:
            topic_key (str): Topic key in tools/equations_reference.py.

        Returns:
            QWidget: The topic widget, or a fallback label on failure.
        """
        try:
            from tools.equations_reference import build_topic_widget
            return build_topic_widget(topic_key, self)
        except Exception:
            _itk_log.exception(
                "Could not build equations topic %s", topic_key)
            fallback = QLabel("The equations reference could not be loaded.")
            fallback.setAlignment(Qt.AlignCenter)
            return fallback

    def _tab_transport(self):
        """
        Build the Transport Rate tab with all three method equations.

        Returns:
            QScrollArea: Tab widget with descriptions, equations, and images.
        """
        return self._scroll(
            _styled_label(
                "<h2>Transport Rate Calibration</h2>"
                "<p>The transport rate (η, µL·s⁻¹) is the volume of sample "
                "delivered to the plasma per second. It is required to convert "
                "detected particle counts into mass and number concentration.</p>"
                "<p>Errors in transport rate propagate directly into size and "
                "concentration errors — see the clickable references below.</p>",
                bg="#eef4ff", border="#4a90d9",
            ),

            self._img("images/methods.png"),
            self._img("images/transport_effect.png"),
            self._equations_widget("transport"),
        )
        
class AboutDialog(QDialog):
    """About IsotopeTrack: logo, version, short description and useful links."""

    _DOCS_URL = "https://isotopetrack.readthedocs.io/"
    _SOURCE_URL = "https://github.com/Houssame-EA/IsotopeTrack"

    def __init__(self, parent=None):
        """Initialise the About dialog with version info and app icon.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("About IsotopeTrack")
        self.setFixedSize(460, 500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 28, 28, 22)
        lay.setSpacing(6)

        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        try:
            pm = QPixmap(str(get_resource_path("images/isotrack_icon.png")))
            if not pm.isNull():
                logo.setPixmap(pm.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception:
            _itk_log.exception("Handled exception in __init__")
        lay.addWidget(logo)
        lay.addSpacing(6)

        name = QLabel("IsotopeTrack")
        name.setObjectName("helpPageTitle")
        name.setAlignment(Qt.AlignCenter)
        lay.addWidget(name)

        version_row = QHBoxLayout()
        version_row.addStretch()
        version = QLabel("<h3 style='margin:0; font-size:11px; font-weight:600;'>Version 1.14.0</h3>")
        version.setObjectName("helpChip")
        version_row.addWidget(version)
        version_row.addStretch()
        lay.addLayout(version_row)

        about = QLabel("Single-particle ICP-ToF-MS data analysis:\n"
                       "peak detection, calibration and nanoparticle quantification.")
        about.setObjectName("helpPageSub")
        about.setAlignment(Qt.AlignCenter)
        lay.addSpacing(6)
        lay.addWidget(about)
        lay.addSpacing(14)

        card = QFrame()
        card.setObjectName("helpCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(6, 4, 6, 4)
        cl.setSpacing(0)
        self._link_rows = []
        rows = (
            ("fa6s.cloud-arrow-down", "Check for updates", "", self._check_updates),
            ("fa6s.book", "Documentation", "isotopetrack.readthedocs.io",
             lambda: QDesktopServices.openUrl(QUrl(self._DOCS_URL))),
            ("fa6b.github", "Source code", "github.com/Houssame-EA",
             lambda: QDesktopServices.openUrl(QUrl(self._SOURCE_URL))),
            ("fa6s.scale-balanced", "License", "GPL-3.0", None),
        )
        for i, (icon, text, value, action) in enumerate(rows):
            if i:
                div = QFrame()
                div.setObjectName("helpDivider")
                cl.addWidget(div)
            btn = QPushButton()
            btn.setObjectName("helpLinkRow")
            btn.setProperty("iconName", icon)
            btn.setEnabled(action is not None)
            if action is not None:
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(action)
            row = QHBoxLayout(btn)
            row.setContentsMargins(10, 0, 10, 0)
            row.setSpacing(10)
            icon_lbl = QLabel()
            icon_lbl.setObjectName("helpLinkIcon")
            row.addWidget(icon_lbl)
            title = QLabel(text)
            title.setObjectName("helpLinkTitle")
            row.addWidget(title)
            row.addStretch()
            if value:
                val = QLabel(value)
                val.setObjectName("helpLinkValue")
                row.addWidget(val)
            chevron = QLabel()
            chevron.setObjectName("helpLinkChevron")
            chevron.setVisible(action is not None)
            row.addWidget(chevron)
            btn.setFixedHeight(42)
            cl.addWidget(btn)
            self._link_rows.append((btn, icon_lbl, chevron))
        lay.addWidget(card)
        lay.addStretch()

        btn = QPushButton("Close")
        btn.setDefault(True)
        btn.clicked.connect(self.accept)
        lay.addWidget(btn, alignment=Qt.AlignCenter)

        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def _check_updates(self):
        """Run a visible update check from the window that opened About."""
        owner = self.parent()
        windows = [owner] if owner is not None else list(
            getattr(QApplication.instance(), "main_windows", []) or [])
        for w in windows:
            checker = getattr(w, "_update_checker", None)
            if checker is not None:
                checker.check(silent=False)
                return

    def apply_theme(self):
        """Reapply the palette-aware QSS whenever the theme changes.

        Args:
            None
        """
        p = theme.palette
        self.setStyleSheet(_help_dialog_qss())
        for btn, icon_lbl, chevron in self._link_rows:
            icon_lbl.setPixmap(qta.icon(btn.property("iconName"),
                                        color=p.text_secondary).pixmap(15, 15))
            chevron.setPixmap(qta.icon("fa6s.chevron-right", color=p.text_muted).pixmap(10, 10))

    def showEvent(self, event):
        """Reapply the theme each time the dialog becomes visible."""
        self.apply_theme()
        super().showEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    dlg = DetectionMethodsDialog()
    dlg.showMaximized()
    sys.exit(app.exec())