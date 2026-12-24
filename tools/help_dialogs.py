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
from utils.qt_layouts import remove_widgets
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
    Simulated spICP-ToF-MS signal, tuned to measured Nu Vitesse data.

    Background — compound Poisson-lognormal
    ---------------------------------------
    Ions arrive at random times at a mean rate of ``ion_rate`` per dwell.
    Each ion adds a pulse X ~ Lognormal(ln(sir_median), sigma_sir).

    Single-ion response (``ELEMENT_TYPES`` and ``RESPONSES``)
    ---------------------------------------------------------
    Measured on single ions of the A6-10 project (204.4 µs dwell): the
    pulse is log-normal with σ ≈ 0.63–0.72 and a median that depends on
    the isotope (0.31 for Sn-120 up to 0.61 for Al-27), so one ion reads
    0.4–0.8 on average instead of 1.  Dwells that read less than 0.22
    are recorded as zero.  The "ideal" response (median such that the
    mean is 1, no floor) is kept for comparison with the theory.

    The background level ``lambda_bg`` is the mean signal per dwell, as
    IsotopeTrack measures it; the ion rate is lambda_bg / mean pulse.

    Particle peak shape
    -------------------
    The ion arrival rate of one particle in physical time (µs) from its
    maximum, so the same shape holds at any dwell time:

        rise    f(t) = exp(-(|t| / tau_rise) ** beta_rise)                        t < 0
        decay   f(t) = a·exp(-(t / tau_1) ** beta_1) + (1-a)·exp(-t / tau_2)     t ≥ 0

    Fitted to the mean profile of bright events at 204.4 µs dwell
    (samples A6, A9 and A10):

      * ``light`` — Al-27 and Ti-48: the signal falls to 0.64, 0.28 and
        0.10 of the maximum in the next three dwells.
      * ``heavy`` — Sn-120 and Bi-209: a longer tail, 0.68, 0.42, 0.26.

    Particle signal model
    ---------------------
    For each nanoparticle:
      1. Expected ion yield drawn from Lognormal(ln(particle_mean_ions), sigma_size).
      2. Detected ions  N ~ Poisson(expected yield).
      3. Each ion gets an arrival time drawn from the peak shape and a pulse
         from the single-ion response.
    """

    PEAK_SHAPES = {
        "heavy": dict(tau_rise=159.0, beta_rise=1.0, tau_1=364.0, beta_1=1.0,
                      tau_2=767.0, a=0.839),
        "light": dict(tau_rise=141.0, beta_rise=1.21, tau_1=360.0, beta_1=1.65,
                      tau_2=345.0, a=0.795),
    }
    RESPONSES = {
        "heavy": dict(median=0.37, sigma=0.66, floor=0.22),
        "light": dict(median=0.54, sigma=0.70, floor=0.22),
    }

    @classmethod
    def _shape(cls, t_us, peak_shape):
        """Ion arrival rate of one particle at time *t_us* (µs) from its maximum."""
        p = cls.PEAK_SHAPES[peak_shape]
        t = np.abs(t_us)
        rise = np.exp(-(t / p["tau_rise"]) ** p["beta_rise"])
        decay = (p["a"] * np.exp(-(t / p["tau_1"]) ** p["beta_1"])
                 + (1.0 - p["a"]) * np.exp(-t / p["tau_2"]))
        return np.where(t_us < 0, rise, decay)

    @classmethod
    def _arrival_cdf(cls, peak_shape):
        """Fine time grid (µs) and cumulative distribution of particle ion arrival times."""
        fine = np.arange(-3000.0, 9000.0, 1.0)
        cdf = np.cumsum(cls._shape(fine, peak_shape))
        cdf /= cdf[-1]
        return fine, cdf

    @classmethod
    def response(cls, element_type, measured=True, sigma_sir=None):
        """Single-ion pulse parameters: median, sigma, floor and mean pulse.

        Args:
            element_type (str): ``"light"`` or ``"heavy"``.
            measured (bool): True for the measured Vitesse response,
                False for the ideal response with a mean pulse of 1.
            sigma_sir (float | None): Overrides the log-normal sigma.

        Returns:
            dict: ``median``, ``sigma``, ``floor`` and ``mean``.
        """
        r = dict(cls.RESPONSES[element_type])
        if sigma_sir is not None:
            r["sigma"] = float(sigma_sir)
        if not measured:
            r["median"] = float(np.exp(-0.5 * r["sigma"] ** 2))
            r["floor"] = 0.0
        r["mean"] = float(r["median"] * np.exp(0.5 * r["sigma"] ** 2))
        return r

    def expected_profile(self, dwell_us, peak_shape="heavy", n_phases=32):
        """Mean signal of one particle in the dwells around its maximum, maximum = 1.

        Args:
            dwell_us (float): Dwell time in microseconds.
            peak_shape (str): Key of ``PEAK_SHAPES``.
            n_phases (int): Number of arrival phases averaged.

        Returns:
            ndarray: Profile from 4 dwells before to 8 dwells after the maximum.
        """
        fine, cdf = self._arrival_cdf(peak_shape)
        cs = np.r_[0.0, cdf]
        n_lo = int(np.ceil(3000.0 / dwell_us)) + 1
        n_hi = int(np.ceil(9000.0 / dwell_us)) + 1
        out = []
        for phase in (np.arange(n_phases) + 0.5) / n_phases:
            edges = (np.arange(-n_lo, n_hi) + phase) * dwell_us
            idx = np.clip(np.searchsorted(fine, edges), 0, len(fine))
            b = cs[idx[1:]] - cs[idx[:-1]]
            k = int(np.argmax(b))
            seg = np.array([b[k - 4 + j] if 0 <= k - 4 + j < len(b) else 0.0
                            for j in range(13)])
            out.append(seg / seg[4])
        return np.mean(out, axis=0)

    def peak_width_bins(self, dwell_us, peak_shape="heavy"):
        """Number of dwells at or above half of the event maximum, on average."""
        return max(1, int(np.sum(self.expected_profile(dwell_us, peak_shape) >= 0.5)))

    def generate(
        self,
        acq_time_s=60.0,
        dwell_us=204.4,
        lambda_bg=0.1,
        n_particles=None,
        particle_mean_counts=150.0,
        particle_sigma_log=0.5,
        sigma_sir=None,
        seed=42,
        peak_shape="heavy",
        measured_response=True,
        particle_rate=None,
    ):
        """Generate one simulated trace.

        The trace is built one second at a time, each second from its own
        random stream, so a longer acquisition keeps the first seconds
        unchanged and only adds new ones.

        Args:
            acq_time_s (float): Acquisition time in seconds.
            dwell_us (float): Dwell time in microseconds.
            lambda_bg (float): Mean background signal per dwell.
            n_particles (int | None): Number of particle events in the whole
                trace; used when ``particle_rate`` is not given.
            particle_mean_counts (float): Median number of detected ions per particle.
            particle_sigma_log (float): Log-normal sigma of the particle size distribution.
            sigma_sir (float | None): Single-ion sigma; None uses the measured value.
            seed (int): Random seed.
            peak_shape (str): ``"heavy"`` (Sn, Bi) or ``"light"`` (Al, Ti).
            measured_response (bool): Measured Vitesse single-ion response
                (True) or the ideal one with a mean pulse of 1 (False).
            particle_rate (float | None): Mean number of particles per second.

        Returns:
            tuple: times, signal, particle_centres, peak_width, particle_totals.
        """
        resp = self.response(peak_shape, measured_response, sigma_sir)
        mu = np.log(resp["median"])
        if particle_rate is None:
            particle_rate = (n_particles or 0) / max(acq_time_s, 1e-9)
        seed = 0 if seed is None else int(seed)

        dwell_s = dwell_us * 1e-6
        n_points = max(100, round(acq_time_s / dwell_s))
        total_s = n_points * dwell_s
        times = np.arange(n_points, dtype=np.float64) * dwell_s
        signal = np.zeros(n_points, dtype=np.float64)

        ion_rate_s = lambda_bg / resp["mean"] / dwell_s
        fine, cdf = self._arrival_cdf(peak_shape)
        centres, totals = [], []

        for block in range(int(np.ceil(total_s))):
            t0 = float(block)
            bg_rng = np.random.default_rng([seed, block, 1])
            n_bg = int(bg_rng.poisson(ion_rate_s))
            if n_bg:
                t_ion = t0 + bg_rng.random(n_bg)
                pulses = bg_rng.lognormal(mu, resp["sigma"], n_bg)
                idx = (t_ion / dwell_s).astype(np.int64)
                keep = idx < n_points
                signal += np.bincount(idx[keep], weights=pulses[keep], minlength=n_points)

            p_rng = np.random.default_rng([seed, block, 2])
            n_p = int(p_rng.poisson(particle_rate)) if particle_rate > 0 else 0
            if not n_p:
                continue
            peak_s = t0 + p_rng.random(n_p)
            z = p_rng.standard_normal(n_p)
            yields = np.exp(np.log(particle_mean_counts) + particle_sigma_log * z)
            n_ions = p_rng.poisson(yields)
            owner = np.repeat(np.arange(n_p), n_ions)
            arrival_s = peak_s[owner] + np.interp(p_rng.random(owner.size), cdf, fine) * 1e-6
            pulses = p_rng.lognormal(mu, resp["sigma"], owner.size)
            idx = (arrival_s / dwell_s).astype(np.int64)
            keep = (idx >= 0) & (idx < n_points)
            signal += np.bincount(idx[keep], weights=pulses[keep], minlength=n_points)
            inside = peak_s < total_s
            centres.append((peak_s[inside] / dwell_s).astype(int))
            totals.append(np.bincount(owner, weights=pulses, minlength=n_p)[inside])

        if resp["floor"] > 0:
            signal[signal < resp["floor"]] = 0.0

        particle_centres = (np.minimum(np.concatenate(centres), n_points - 1)
                            if centres else np.array([], dtype=int))
        particle_totals = np.concatenate(totals) if totals else np.array([], dtype=float)
        peak_width = self.peak_width_bins(dwell_us, peak_shape)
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

        trace_lbl = QLabel("Signal trace (50 ms shown; drag or zoom to see the whole acquisition)")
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
        self._dwell_spin.setValue(204.4)
        self._dwell_spin.setSuffix(" us")
        self._dwell_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._dwell_spin, 2, 1)

        self._dwell_sl = _slider(10, 10000, 2044)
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
        self._pw_label.setWordWrap(True)
        lay.addWidget(self._pw_label, 5, 0, 1, 2)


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
        self._bg_spin.setValue(0.1)
        self._bg_spin.setToolTip(
            "Mean background signal per dwell, as IsotopeTrack measures it.\n"
            "lambda < 3: sparse signal, many zero bins (typical ToF).\n"
            "lambda > 10: dense dissolved-element background."
        )
        self._bg_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._bg_spin, 0, 1)

        self._bg_sl = _slider(1, 500, 1)
        self._bg_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._bg_spin, v / 10.0))
        self._bg_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._bg_sl, int(v * 10)))
        lay.addWidget(self._bg_sl, 1, 0, 1, 2)

        lay.addWidget(QLabel("Single-ion response:"), 2, 0)
        self._response_combo = QComboBox()
        self._response_combo.addItem("Measured", True)
        self._response_combo.addItem("Ideal", False)
        self._response_combo.setToolTip(
            "Measured: one ion reads 0.4–0.8 on average (log-normal, σ ≈ 0.7)\n"
            "and dwells below 0.22 read zero, as in the A6-10 data.\n"
            "Ideal: one ion reads 1 on average, the model behind the\n"
            "compound Poisson-lognormal threshold.")
        self._response_combo.setMaximumWidth(130)
        self._response_combo.currentIndexChanged.connect(self._schedule)
        lay.addWidget(self._response_combo, 2, 1)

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

        lay.addWidget(QLabel("Element type:"), 4, 0)
        self._shape_combo = QComboBox()
        self._shape_combo.addItem("Heavy (Sn, Bi)", "heavy")
        self._shape_combo.addItem("Light (Al, Ti)", "light")
        self._shape_combo.setToolTip(
            "Peak shape and single-ion response measured on a Nu Vitesse\n"
            "at 204.4 µs dwell. Light elements give short events; heavy\n"
            "elements keep a longer tail.")
        self._shape_combo.setMaximumWidth(130)
        self._shape_combo.currentIndexChanged.connect(self._schedule)
        lay.addWidget(self._shape_combo, 4, 1)

        lay.addWidget(QLabel("Particles per second:"), 0, 0)
        self._npart_spin = QDoubleSpinBox()
        self._npart_spin.setRange(0.0, 500.0)
        self._npart_spin.setDecimals(1)
        self._npart_spin.setSingleStep(1.0)
        self._npart_spin.setValue(5.0)
        self._npart_spin.setToolTip(
            "Mean number of particle events per second.\n"
            "A longer acquisition keeps the same particles and adds new ones.")
        self._npart_spin.valueChanged.connect(self._schedule)
        lay.addWidget(self._npart_spin, 0, 1)

        self._npart_sl = _slider(0, 5000, 50)
        self._npart_sl.valueChanged.connect(
            lambda v: self._sl_to_spin(self._npart_spin, v / 10.0))
        self._npart_spin.valueChanged.connect(
            lambda v: self._spin_to_sl(self._npart_sl, int(round(v * 10))))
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
        self._cpsig_spin.setValue(0.55)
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

        (self._times, self._signal,
         self._particle_idx, self._peak_width,
         self._particle_totals) = self._sim.generate(
            acq_time_s=self._acq_spin.value(),
            dwell_us=self._dwell_spin.value(),
            lambda_bg=self._bg_spin.value(),
            particle_rate=self._npart_spin.value(),
            particle_mean_counts=150.0,
            particle_sigma_log=self._psig_spin.value(),
            sigma_sir=None if self._response_combo.currentData() else self._cpsig_spin.value(),
            seed=42,
            peak_shape=self._shape_combo.currentData(),
            measured_response=bool(self._response_combo.currentData()),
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
            f"Peak width = {pw} dwell(s) at half height "
            f"({self._shape_combo.currentText().split(' ')[0].lower()} element shape)"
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
        """Render the signal trace the way the main window does, with detected particles.

        The view opens on a 50 ms window with the most detected particles in the
        first seconds; drag or zoom to see the rest.

        Args:
            None
        """
        p = self._trace_plot
        p.clear()
        t, sig = self._times, self._signal
        bg, thr = self._background, self._threshold
        dwell_s = self._dwell_spin.value() * 1e-6
        parts = _detect_like_app(sig, dwell_s, bg, thr)
        self._detected = parts
        _plot_like_main(p, t, sig, bg, thr, parts, signal_name="Signal (simulated)")
        p.setTitle(None)
        p.getAxis("bottom").enableAutoSIPrefix(False)

        win = 0.05
        if parts:
            peaks_t = np.array([float(q["peak_time"]) for q in parts])
            early = peaks_t[peaks_t < min(10.0, float(t[-1]))]
            if early.size:
                counts = np.searchsorted(early, early + win * 0.8) - np.arange(early.size)
                start = max(0.0, float(early[int(np.argmax(counts))]) - win * 0.1)
            else:
                start = max(0.0, float(peaks_t[0]) - win * 0.1)
        else:
            start = 0.0
        view = (t >= start) & (t <= start + win)
        top = max(float(sig[view].max()) if view.any() else thr, thr)
        p.setXRange(start, start + win, padding=0.01)
        p.setYRange(0, top * 2.0, padding=0)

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
            brush=pg.mkBrush(30, 144, 255, 150),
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
                       pen=pg.mkPen(color=(46, 204, 113), width=2),
                       name=f"Log-normal fit  sigma={ln_s:.3f}")

                mu_fit = np.log(ln_scale)
                median_fit = np.exp(mu_fit)
                fit_text = pg.TextItem(
                    f"Log-normal fit:\n"
                    f"  median = {median_fit:.1f}\n"
                    f"  sigma  = {ln_s:.3f}",
                    color=(46, 204, 113),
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
            pen=pg.mkPen(color=(128, 128, 128), width=1, style=Qt.DotLine),
            label=f"LOD = {lod:.1f}",
            labelOpts={"color": (128, 128, 128), "position": 0.88,
                       "anchors": [(0, 1), (0, 1)]},
        )
        p.addItem(lod_line)

        thr_line = pg.InfiniteLine(
            pos=thr, angle=90,
            pen=pg.mkPen(color=(220, 20, 60), width=1, style=Qt.DashLine),
            label=f"Threshold = {thr:.1f}",
            labelOpts={"color": (220, 20, 60), "position": 0.96,
                       "anchors": [(0, 1), (0, 1)]},
        )
        p.addItem(thr_line)

        p.setLogMode(y=self._log_chk.isChecked())

        p.setTitle(None)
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
    One simulated particle integrated with each of the three methods of the
    parameters table, using IsotopeTrack's own detection code:

      - Background: the region and the area start at the background λ.
      - Threshold: they start at the detection threshold T.
      - Midpoint: they start at (λ + T) / 2.
    """

    METHODS = ["Background", "Midpoint", "Threshold"]
    DWELL_US = 204.4
    N_DWELLS = 80

    def __init__(self, parent=None):
        """Initialise the peak integration page with its controls, result card and plot.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self._cpln = CompoundPoissonLognormal()

        self._method_combo = QComboBox()
        self._method_combo.addItems(self.METHODS)

        self._bg_spin = QDoubleSpinBox()
        self._bg_spin.setRange(0.05, 20.0)
        self._bg_spin.setDecimals(2)
        self._bg_spin.setSingleStep(0.1)
        self._bg_spin.setValue(2.0)

        self._ions_spin = QSpinBox()
        self._ions_spin.setRange(50, 5000)
        self._ions_spin.setSingleStep(50)
        self._ions_spin.setValue(600)

        self._shape_combo = QComboBox()
        self._shape_combo.addItem("Heavy", "heavy")
        self._shape_combo.addItem("Light", "light")
        self._shape_combo.setToolTip("Heavy: Sn, Bi.  Light: Al, Ti.")

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"),
            _steps_card(
                ["A particle region starts and ends where the signal crosses the "
                 "integration level L.",
                 "The region is kept as a particle when enough of its points are above "
                 "the threshold T.",
                 "Its total is the sum of the signal above L, over every dwell above L.",
                 "L is λ for <b>Background</b> (default), (λ + T) / 2 for <b>Midpoint</b> "
                 "and T for <b>Threshold</b>."],
                ["Total = Σ (x<sub>i</sub> − L)   for every x<sub>i</sub> &gt; L"],
                "Same code as the peak detection of the main window."),
            None,
            _section_label("Simulation"),
            _params_card([
                ("Integration method", self._method_combo, None,
                 "Integration Method of the parameters table."),
                ("Background λ", self._bg_spin, 100, "Mean background per dwell."),
                ("Particle size (ions)", self._ions_spin, 1,
                 "Mean number of detected ions of the particle."),
                ("Element type", self._shape_combo, None,
                 "Peak shape and single-ion response measured on a Nu Vitesse."),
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
        self._rows = []
        for r in range(len(self.METHODS)):
            cells = []
            for c in range(4):
                lbl = QLabel()
                lbl.setObjectName("helpStepText")
                lbl.setTextFormat(Qt.RichText)
                grid.addWidget(lbl, r, c, Qt.AlignRight if c else Qt.AlignLeft)
                cells.append(lbl)
            self._rows.append(cells)
        grid.setColumnStretch(0, 1)
        rl.addLayout(grid)
        right.addWidget(res)
        right.addSpacing(4)
        right.addWidget(_section_label("Signal"))
        self.plot = EnhancedPlotWidget()
        self.plot.setLabel("left", "Counts")
        self.plot.setLabel("bottom", "Time (ms)")
        self.plot.setMinimumHeight(300)
        right.addWidget(_plot_card(self.plot), 1)
        root.addLayout(right, 1)

        self._method_combo.currentTextChanged.connect(self.update_visualization)
        self._bg_spin.valueChanged.connect(self.update_visualization)
        self._ions_spin.valueChanged.connect(self.update_visualization)
        self._shape_combo.currentIndexChanged.connect(self.update_visualization)
        self.update_visualization()

    def _make_event(self, lam, ions, shape):
        """Simulate one particle on a background, with fixed random streams.

        The background and the particle each use their own stream, so changing
        one control does not redraw the noise of the other.

        Args:
            lam (float): Mean background per dwell.
            ions (int): Mean number of detected ions of the particle.
            shape (str): ``"heavy"`` or ``"light"``.

        Returns:
            ndarray: Counts per dwell.
        """
        n, dw = self.N_DWELLS, self.DWELL_US
        r = SPICPToFMSSimulator.response(shape)
        mu = np.log(r["median"])
        sig = np.zeros(n)
        bg_rng = np.random.default_rng([11, 1])
        k = int(bg_rng.poisson(lam / r["mean"] * n))
        if k:
            sig += np.bincount(bg_rng.integers(0, n, k),
                               weights=bg_rng.lognormal(mu, r["sigma"], k), minlength=n)
        p_rng = np.random.default_rng([11, 2])
        fine, cdf = SPICPToFMSSimulator._arrival_cdf(shape)
        k = int(p_rng.poisson(ions))
        t = 25.4 * dw + np.interp(p_rng.random(k), cdf, fine)
        idx = (t / dw).astype(int)
        ok = (idx >= 0) & (idx < n)
        sig += np.bincount(idx[ok], weights=p_rng.lognormal(mu, r["sigma"], k)[ok], minlength=n)
        sig[sig < r["floor"]] = 0.0
        return sig

    def update_visualization(self):
        """Integrate the event with each method and redraw the result card and the plot.

        Args:
            None
        """
        p = theme.palette
        method = self._method_combo.currentText()
        lam = self._bg_spin.value()
        shape = self._shape_combo.currentData()
        sig = self._make_event(lam, self._ions_spin.value(), shape)
        thr = float(self._cpln.get_threshold(lam, alpha=1e-6, sigma=0.55))
        dw_s = self.DWELL_US * 1e-6
        imax = int(np.argmax(sig))

        found = {}
        for m in self.METHODS:
            parts = _detect_like_app(sig, dw_s, lam, thr, integration_method=m)
            main = [q for q in parts if q["left_idx"] <= imax <= q["right_idx"]]
            found[m] = (parts, main[0] if main else None)

        ref = found["Background"][1]
        ref_total = ref["total_counts"] if ref else 0.0
        level = {"Background": lam, "Midpoint": (lam + thr) / 2.0, "Threshold": thr}
        part = found[method][1]
        self._res_head.setText(
            f"{method} integration: {part['total_counts']:,.0f} counts" if part
            else "No particle above the threshold")
        for cells, m in zip(self._rows, self.METHODS):
            q = found[m][1]
            bold = m == method
            name = f"<b>{m}</b>" if bold else m
            cells[0].setText(f"{name}   <span style='color:{p.text_secondary}'>"
                             f"L = {level[m]:.2f}</span>")
            if q:
                n_pts = int(np.count_nonzero(sig[q["left_idx"]:q["right_idx"] + 1] > level[m]))
                tot = q["total_counts"]
                cells[1].setText(f"<b>{tot:,.0f}</b> counts" if bold else f"{tot:,.0f} counts")
                cells[2].setText(f"{n_pts} dwells")
                cells[3].setText(f"{100 * tot / ref_total:.0f}% of Background" if ref_total else "")
            else:
                for c in cells[1:]:
                    c.setText("")

        pl = self.plot
        pl.clear()
        x = np.arange(len(sig)) * self.DWELL_US * 1e-3
        parts = found[method][0]
        L = level[method]
        if part:
            lo, hi = part["left_idx"], part["right_idx"]
            xs = x[lo:hi + 1]
            ys = np.maximum(sig[lo:hi + 1], L)
            pl.addItem(pg.FillBetweenItem(pg.PlotDataItem(xs, ys), pg.PlotDataItem(xs, np.full(len(xs), L)),
                                          brush=pg.mkBrush(30, 144, 255, 60)))
        _plot_like_main(pl, x, sig, lam, thr, parts, signal_name="Signal (simulated)",
                        integration_method=method)
        if method == "Midpoint":
            pl.addItem(pg.PlotCurveItem([x[0], x[-1]], [L, L], name="Midpoint level",
                                        pen=pg.mkPen("#8e44ad", style=Qt.DotLine, width=1.5)))
        pl.setXRange(x[0], x[-1], padding=0.01)
        pl.setYRange(0, max(float(sig.max()), thr) * 1.9, padding=0)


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


def _detect_like_app(signal, dwell_s, lam, thr, integration_method="Background",
                     split_method="1D Watershed", valley_ratio=0.50):
    """Detect particles with IsotopeTrack's own detection code.

    Args:
        signal (ndarray): Counts per dwell.
        dwell_s (float): Dwell time in seconds.
        lam (float): Background level.
        thr (float): Detection threshold.
        integration_method (str): ``"Background"``, ``"Threshold"`` or ``"Midpoint"``.
        split_method (str): Split method of the parameters table.
        valley_ratio (float): Valley Ratio of the parameters table.

    Returns:
        list[dict]: The particle dictionaries the main window uses.
    """
    from processing.peak_detection import PeakDetection
    signal = np.asarray(signal, dtype=np.float64)
    time = np.arange(len(signal)) * dwell_s
    try:
        return PeakDetection().find_particles_safe(
            time, signal, float(lam), float(thr),
            integration_method=integration_method, split_method=split_method,
            min_valley_ratio=valley_ratio)
    except (ValueError, IndexError, ArithmeticError):
        _itk_log.exception("Handled exception in _detect_like_app")
        return []


def _plot_like_main(plot, x, signal, lam, thr, particles=(), signal_name="Signal",
                    integration_method="Background", legend=True):
    """Draw a trace with the same colours and markers as the main window's signal plot.

    Args:
        plot (EnhancedPlotWidget): Target plot (cleared by the caller).
        x (ndarray): Time axis, one value per dwell.
        signal (ndarray): Counts per dwell.
        lam (float): Background level.
        thr (float): Detection threshold.
        particles (list[dict]): Particles from :func:`_detect_like_app`.
        signal_name (str): Legend name of the signal.
        integration_method (str): Sets which points are marked as integrated.
        legend (bool): Show the legend.
    """
    x = np.asarray(x, dtype=float)
    signal = np.asarray(signal, dtype=float)
    lg = getattr(plot.getPlotItem(), "legend", None)
    if lg is not None:
        lg.clear()
        lg.setVisible(bool(legend))
        if legend:
            lg.setOffset((10, 10))
            if hasattr(plot, "_style_legend"):
                plot._style_legend(lg)
    elif legend:
        lg = plot.addLegend(offset=(10, 10))
        if hasattr(plot, "_style_legend"):
            plot._style_legend(lg)
    pen = pg.mkPen(color=(30, 144, 255), width=1)
    pen.setCosmetic(True)
    plot.addItem(pg.PlotCurveItem(x, signal, pen=pen, name=signal_name, antialias=False))
    plot.addItem(pg.PlotCurveItem([x[0], x[-1]], [lam, lam], name="Background Level",
                                  pen=pg.mkPen(color=(128, 128, 128), style=Qt.DashLine, width=1)))
    plot.addItem(pg.PlotCurveItem([x[0], x[-1]], [thr, thr], name="Detection Threshold",
                                  pen=pg.mkPen(color=(220, 20, 60), style=Qt.DashLine, width=1)))
    level = {"Threshold": thr, "Midpoint": (lam + thr) / 2.0}.get(integration_method, lam)
    integ, peaks = [], []
    for part in particles:
        lo, hi = int(part["left_idx"]), int(part["right_idx"]) + 1
        if hi <= lo or lo >= len(signal):
            continue
        seg = np.arange(lo, min(hi, len(signal)))
        integ.extend(seg[signal[seg] > level].tolist())
        peaks.append(lo + int(np.argmax(signal[lo:min(hi, len(signal))])))
    if integ:
        plot.addItem(pg.ScatterPlotItem(x[integ], signal[integ], symbol="o", size=5,
                                        brush=pg.mkBrush(255, 165, 0, 200), pen=pg.mkPen(None),
                                        name="Integrated points"))
    if peaks:
        plot.addItem(pg.ScatterPlotItem(x[peaks], signal[peaks], symbol="o", size=9,
                                        brush=pg.mkBrush(46, 204, 113, 240), pen=pg.mkPen(None),
                                        name="Peak Maximum"))
    return integ, peaks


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
    VIEW_S = 0.05

    def __init__(self, parent=None):
        """Initialise the iterative threshold visualiser with parameter controls and convergence plots.

        Args:
            parent (QWidget | None): Optional parent widget.
        """
        super().__init__(parent)
        self.setMinimumHeight(700)

        self._sim = SPICPToFMSSimulator()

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
        self._sigma_spin.setValue(0.55)

        self._maxiter_spin = QSpinBox()
        self._maxiter_spin.setRange(1, 20)
        self._maxiter_spin.setValue(4)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"),
            _steps_card(
                ["Start with λ = mean of the whole signal (particles included, so it is too high).",
                 "Compute the threshold T from λ, α and σ (compound Poisson-lognormal).",
                 "Re-estimate λ from the points <b>below</b> T only, and compute T again.",
                 "After three thresholds, jump to the Aitken Δ² estimate and continue from it.",
                 "Stop when T changes by 0.001 or less, or after the maximum number of "
                 "iterations (4 in IsotopeTrack)."],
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
                ("σ (threshold model)", self._sigma_spin, 100,
                 "Single-ion σ assumed by the compound Poisson-lognormal threshold.\n"
                 "The simulated signal uses the measured Vitesse response."),
                ("Max iterations", self._maxiter_spin, None, None),
            ]),
        ]))

        right = QVBoxLayout()
        right.setSpacing(6)
        self._result = _lut_info("", border="#2980b9")
        right.addWidget(self._result)
        right.addSpacing(4)
        right.addWidget(_section_label(
            f"Signal and threshold ({self.VIEW_S * 1e3:g} ms shown; drag or zoom to see up to "
            f"{self.WINDOW_S:g} s)"))
        self._trace_plot = EnhancedPlotWidget()
        self._trace_plot.setLabel("left", "Counts")
        self._trace_plot.setLabel("bottom", "Time (ms)")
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
        bottom.addLayout(conv_col, 1)

        table_col = QVBoxLayout()
        table_col.addWidget(_section_label("Iterations"))
        table_card = QFrame()
        table_card.setObjectName("helpPanel")
        tl = QVBoxLayout(table_card)
        tl.setContentsMargins(10, 8, 10, 8)
        self._table = QTableWidget(0, 5)
        self._table.setObjectName("helpTable")
        self._table.setHorizontalHeaderLabels(["k", "Step", "λ", "T", "Points > T"])
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)
        self._table.setFocusPolicy(Qt.NoFocus)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        tl.addWidget(self._table)
        table_col.addWidget(table_card, 1)
        bottom.addLayout(table_col, 1)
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
            dwell_us=204.4,
            lambda_bg=self._bg_spin.value(),
            n_particles=self._npart_spin.value(),
            particle_mean_counts=100.0,
            particle_sigma_log=0.5,
            seed=42,
            peak_shape="heavy",
        )
        dwell_s = 204.4e-6
        self._times = np.arange(len(self._signal)) * dwell_s
        self._run_iteration()

    def _iterate(self):
        """Run IsotopeTrack's own iterative threshold on the current signal.

        Returns:
            tuple: ``(rows, result)`` where rows are ``(k, kind, λ, T, points above T)``
            for every step and result is the dict returned by
            ``PeakDetection.calculate_iterative_threshold``.
        """
        from processing.peak_detection import PeakDetection
        if getattr(self, "_detector", None) is None:
            self._detector = PeakDetection()
        result = self._detector.calculate_iterative_threshold(
            self._signal, "Compound Poisson LogNormal",
            alpha=self._alpha_spin.value(),
            max_iters=self._maxiter_spin.value(),
            sigma=self._sigma_spin.value())
        rows = [(k, kind, lam, thr, int(np.count_nonzero(self._signal >= thr)))
                for k, (lam, thr, kind) in enumerate(result.get("history", []))]
        return rows, result

    def _run_iteration(self):
        """Run the iteration and redraw the result, plots and table."""
        if self._signal.size == 0:
            return
        p = theme.palette
        rows, result = self._iterate()
        if not rows:
            return
        thresholds = [r[3] for r in rows]
        final_lam = float(np.mean(result["background"]))
        final_thr = float(np.mean(result["threshold"]))
        final_above = int(np.count_nonzero(self._signal >= final_thr))
        true_bg = self._bg_spin.value()
        n_iter = int(result.get("iterations", len(rows)))
        used_aitken = any(r[1] == "aitken" for r in rows)
        stopped = n_iter >= self._maxiter_spin.value() and len(thresholds) > 1 and \
            abs(thresholds[-1] - thresholds[-2]) > 1e-3

        last_change = abs(thresholds[-1] - thresholds[-2]) if len(thresholds) > 1 else 0.0
        aitken_note = ", Aitken jump used" if used_aitken else ""
        head = (f"<b>Stopped at the maximum of {n_iter} iterations</b> "
                f"(last change in T: {last_change:.3f}{aitken_note})." if stopped
                else f"<b>Converged after {n_iter} iteration{'s' if n_iter != 1 else ''}</b>"
                     f" (T changed by {last_change:.3f}{aitken_note}).")
        self._result.setText(
            f"{head}  Final λ = {final_lam:.3f} counts · final T = {final_thr:.2f} counts · "
            f"{final_above:,} points above T.<br>"
            f"<span style='color:{p.text_secondary}'>Computed with IsotopeTrack's own detection code. "
            f"The simulation's true λ is {true_bg:.2f}"
            f"{': particle tails below T keep the estimate higher.' if final_lam > true_bg * 1.05 else '.'}"
            f"</span>")

        tp = self._trace_plot
        tp.clear()
        _hide_empty_legend(tp)
        m = self._times < self.WINDOW_S
        t, s = self._times[m] * 1e3, self._signal[m]
        for i, (_, kind, _, thr, _) in enumerate(rows[:-1]):
            color = QColor(p.success if kind == "aitken" else p.warning)
            color.setAlpha(150)
            tp.addItem(pg.InfiniteLine(pos=thr, angle=0, pen=pg.mkPen(color, width=1, style=Qt.DotLine)))
        parts = _detect_like_app(s, 204.4e-6, final_lam, final_thr)
        _plot_like_main(tp, t, s, final_lam, final_thr, parts, signal_name="Signal (simulated ¹²⁰Sn)")

        x_end = self.VIEW_S * 1e3
        start = pg.TextItem(f"T0 = {thresholds[0]:.2f} (start)", color=p.warning, anchor=(1, 1))
        start.setPos(x_end, thresholds[0])
        tp.addItem(start)
        if len(thresholds) > 1:
            final = pg.TextItem(f"final T = {final_thr:.2f}", color=(220, 20, 60), anchor=(1, 0))
            final.setPos(x_end, final_thr)
            tp.addItem(final)
        view = t < x_end
        tp.setXRange(0, x_end, padding=0.01)
        tp.setYRange(0, max(float(s[view].max()) if view.any() else final_thr, final_thr) * 2.4, padding=0)

        cp = self._conv_plot
        cp.clear()
        _hide_empty_legend(cp)
        it = np.arange(len(thresholds))
        cp.plot(it, thresholds, pen=pg.mkPen(p.accent, width=2), symbol="o", symbolSize=8,
                symbolBrush=pg.mkBrush(p.accent), symbolPen=None)
        for i, (_, kind, _, thr, _) in enumerate(rows):
            if kind == "aitken":
                cp.addItem(pg.ScatterPlotItem([i], [thr], symbol="star", size=18,
                                              brush=pg.mkBrush(p.success), pen=None))
                label = pg.TextItem("Aitken jump", color=p.success, anchor=(0, 0))
                label.setPos(i + 0.08, thr)
                cp.addItem(label)
        span = max(thresholds) - min(thresholds)
        pad = span * 0.25 if span > 0 else max(abs(thresholds[0]) * 0.02, 0.1)
        cp.setYRange(min(thresholds) - pad, max(thresholds) + pad, padding=0)
        cp.setXRange(-0.2, max(len(thresholds) - 1, 2) + 0.4, padding=0)

        self._table.setRowCount(len(rows))
        for r, (k, kind, lam, thr, n_above) in enumerate(rows):
            texts = (str(k), "Aitken" if kind == "aitken" else "standard",
                     f"{lam:.4f}", f"{thr:.3f}", f"{n_above:,}")
            for c, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setTextAlignment((Qt.AlignRight if c >= 2 else Qt.AlignCenter) | Qt.AlignVCenter)
                if kind == "aitken":
                    item.setForeground(QColor(p.success))
                self._table.setItem(r, c, item)


# ---------------------------------------------------------------------------
#  Watershed Splitting Visualizer
# ---------------------------------------------------------------------------
_REAL_DOUBLE_EVENTS = (
    dict(label="Sn-120 · small then sharp", sample="A6_25X_1", isotope="Sn-120", lam=0.08,
         signal=(0.0, 0.0, 1.89, 1.94, 1.28, 8.4, 10.55, 27.63, 17.34, 35.67, 24.77, 17.93, 22.41,
                 14.52, 14.71, 5.36, 9.17, 8.33, 6.06, 76.59, 69.04, 29.22, 12.87, 8.15, 4.45, 2.49,
                 2.9, 2.43, 0.56)),
    dict(label="Sn-120 · broad then very large", sample="A6_25X_1", isotope="Sn-120", lam=0.08,
         signal=(0.0, 0.0, 0.0, 0.0, 0.0, 8.48, 69.79, 197.96, 272.9, 277.33, 261.75, 244.35, 200.44,
                 112.82, 83.86, 70.29, 79.33, 777.75, 1638.65, 1202.4, 634.35, 289.69, 164.71, 96.15,
                 69.32, 32.0, 26.52, 16.04, 11.82, 11.79, 4.1, 4.86, 2.47, 2.53, 1.06)),
    dict(label="Fe-56 · deep valley", sample="A6_25X_1", isotope="Fe-56", lam=3.79,
         signal=(2.06, 5.75, 3.56, 3.82, 4.74, 21.79, 235.1, 320.13, 216.08, 122.43, 67.22, 26.29,
                 28.04, 281.55, 1097.17, 1273.26, 1197.31, 1059.11, 699.93, 307.58, 173.65, 94.48,
                 43.89, 28.93, 9.11, 5.94, 5.95, 6.88, 4.2)),
    dict(label="Fe-56 · large then small", sample="A6_25X_1", isotope="Fe-56", lam=3.79,
         signal=(1.27, 4.89, 4.38, 2.88, 9.46, 114.16, 297.35, 236.13, 110.18, 42.28, 29.06, 55.85,
                 33.88, 34.65, 9.91, 10.24, 6.39, 3.51, 9.69)),
    dict(label="Bi-209 · two similar", sample="A9_25X_5", isotope="Bi-209", lam=2.51,
         signal=(0.92, 1.5, 3.09, 3.41, 8.58, 55.52, 101.69, 63.0, 35.59, 25.05, 49.92, 41.65, 20.3,
                 19.47, 12.19, 9.49, 7.44, 6.71, 1.47)),
    dict(label="Sn-120 · bump in the tail", sample="A9_25X_5", isotope="Sn-120", lam=1.967,
         signal=(3.4, 2.85, 0.42, 1.51, 0.96, 15.21, 175.55, 311.6, 160.96, 90.74, 46.64, 28.59, 35.28,
                 48.81, 35.9, 21.81, 7.09, 6.5, 5.13, 2.06, 2.34)),
    dict(label="Bi-209 · long tail", sample="A6_25X_1", isotope="Bi-209", lam=0.158,
         signal=(1.14, 0.46, 0.35, 0.0, 1.44, 11.63, 112.28, 491.07, 727.41, 495.97, 346.28, 293.46,
                 211.47, 191.83, 129.73, 112.36, 91.52, 56.18, 42.28, 35.5, 26.89, 18.95, 20.94, 9.77,
                 14.15, 12.06, 10.88, 7.58, 4.57, 2.46, 4.62, 0.84, 1.16)),
    dict(label="Sn-120 · shallow dip", sample="A10_25X_3", isotope="Sn-120", lam=0.306,
         signal=(0.0, 0.73, 0.0, 0.0, 4.85, 33.97, 37.65, 46.03, 17.55, 20.86, 12.06, 5.53, 3.66, 2.87,
                 2.88, 0.9)),
    dict(label="Al-27 · one particle", sample="A6_25X_1", isotope="Al-27", lam=0.159,
         signal=(0.0, 0.0, 0.0, 0.0, 0.0, 8.37, 110.42, 201.67, 128.09, 55.67, 16.5, 8.43, 7.38, 8.88,
                 6.28, 4.55, 1.46, 0.73, 0.0, 0.0)),
)
"""Real events with two or more maxima, measured on a Nu Vitesse at 204.4 µs dwell
(project A6-10). ``lam`` is the background of that isotope in that sample."""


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
        self._dwell_us = 204.4

        self._example_combo = QComboBox()
        for ev in _REAL_DOUBLE_EVENTS:
            self._example_combo.addItem(ev["label"])
        self._example_info = QLabel()
        self._example_info.setObjectName("helpRowHint")
        self._example_info.setWordWrap(True)

        self._valley_spin = QDoubleSpinBox()
        self._valley_spin.setRange(0.1, 1.0)
        self._valley_spin.setDecimals(2)
        self._valley_spin.setSingleStep(0.05)
        self._valley_spin.setValue(0.5)

        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Auto (Dev new)", "auto")
        self._mode_combo.addItem("1D Watershed", "ratio")

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(24)
        root.addWidget(_left_column([
            _section_label("How it works"),
            _steps_card(
                ["Find the maxima above the threshold in one event, at least 2 dwells apart, "
                 "and the lowest point (valley V) between neighbours.",
                 "<b>1D Watershed</b> splits when V is small compared with the smaller "
                 "maximum P. <b>Auto Watershed (Dev new)</b> splits when the dip P − V is "
                 "more than 3 times the noise expected there (counting noise plus a 5 % "
                 "flicker of bright signals).",
                 "Repeat inside each part, so three or more particles can be separated.",
                 "<b>Auto</b> then fits one peak shape per particle and shares every dwell's "
                 "counts between them, so each particle keeps the signal hidden under its "
                 "neighbour."],
                ["1D Watershed:  V / P  &lt;  valley ratio",
                 "Auto:  z = (P − V) / √(0.75 (P + V) + 0.05² (P² + V²))  &gt;  3",
                 "share<sub>k</sub>(t) = signal(t) · fit<sub>k</sub>(t) / Σ fit(t)"],
                "Beucher & Lantuéjoul, Int. Workshop on Image Processing, Rennes (1979). "
                "1D adaptation: IsotopeTrack."),
            None,
            _section_label("Real event"),
            self._example_card(),
            None,
            _section_label("Splitting setting"),
            _params_card([
                ("Split method", self._mode_combo, None,
                 "Split Method of the parameters table."),
                ("Valley ratio", self._valley_spin, 100,
                 "The Valley Ratio of the parameters table (default 0.50), used by 1D Watershed.\n"
                 "Lower value = more conservative (requires a deeper valley)."),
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

        right.addWidget(_section_label("Measured signal"))
        self._merged_plot = EnhancedPlotWidget()
        self._merged_plot.setLabel("left", "Counts per dwell")
        self._merged_plot.setLabel("bottom", "Time (ms)")
        self._merged_plot.setMinimumHeight(230)
        right.addWidget(_plot_card(self._merged_plot), 1)

        two = QHBoxLayout()
        two.setSpacing(12)
        plots, self._split_cols = [], []
        for title in ("Cut at the valley", "Shared by fitted shapes (Auto)"):
            col_w = QWidget()
            col = QVBoxLayout(col_w)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(6)
            col.addWidget(_section_label(title))
            plot = EnhancedPlotWidget()
            plot.setLabel("left", "Counts per dwell")
            plot.setLabel("bottom", "Time (ms)")
            plot.setMinimumHeight(230)
            col.addWidget(_plot_card(plot), 1)
            two.addWidget(col_w, 1)
            plots.append(plot)
            self._split_cols.append(col_w)
        self._split_plot, self._fit_plot = plots
        right.addLayout(two, 1)
        root.addLayout(right, 1)

        self._mode_combo.setFixedWidth(170)
        self._valley_spin.valueChanged.connect(self._update)
        self._mode_combo.currentIndexChanged.connect(self._update)
        self._example_combo.currentIndexChanged.connect(self._update)

        self._update()

    def _example_card(self):
        """Card with the real-event chooser and a line about where the event comes from."""
        card = QFrame()
        card.setObjectName("helpPanel")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)
        self._example_combo.setMinimumWidth(200)
        lay.addWidget(self._example_combo)
        lay.addWidget(self._example_info)
        return card

    def _update(self):
        """Run the chosen split method on the real event and redraw the result and the plots.

        Both methods call IsotopeTrack's own splitting code; Auto also calls the
        peak-shape sharing used by the detection.

        Args:
            None
        """
        from scipy.signal import find_peaks as _find_peaks
        from processing.peak_detection import (PeakDetection, AUTO_WATERSHED, AUTO_Z_LIMIT,
                                               AUTO_NOISE_FACTOR, auto_valley_z,
                                               share_counts_by_shape)
        p = theme.palette
        ev = _REAL_DOUBLE_EVENTS[max(self._example_combo.currentIndex(), 0)]
        dw = self._dwell_us
        auto = self._mode_combo.currentData() == "auto"
        self._valley_spin.setEnabled(not auto)
        self._split_cols[1].setVisible(auto)
        valley_ratio = self._valley_spin.value()
        sig = np.asarray(ev["signal"], dtype=float)
        bg = float(ev["lam"])
        n = len(sig)
        x = np.arange(n) * dw * 1e-3
        threshold = float(self._cpln.get_threshold(bg, alpha=1e-6, sigma=0.55))
        top = max(float(sig.max()), threshold) * 1.15
        self._example_info.setText(
            f"{ev['isotope']} · sample {ev['sample']} · {n} dwells of {dw:.1f} µs · "
            f"background λ = {bg:g} · threshold = {threshold:.1f} counts")

        mp, sp, fp = self._merged_plot, self._split_plot, self._fit_plot
        for plot in (mp, sp, fp):
            plot.clear()
            _hide_empty_legend(plot)

        method = AUTO_WATERSHED if auto else "1D Watershed"
        found = _detect_like_app(sig, dw * 1e-6, bg, threshold, split_method=method,
                                 valley_ratio=valley_ratio)
        _plot_like_main(mp, x, sig, bg, threshold, found, legend=False)
        for y, text, col, anchor in ((bg, "background", (128, 128, 128), (0, 0)),
                                     (threshold, "threshold", (220, 20, 60), (0, 1))):
            lbl = pg.TextItem(text, color=col, anchor=anchor)
            lbl.setPos(x[0], y)
            mp.addItem(lbl)
        mp.setYRange(0, top, padding=0)
        mp.setXRange(x[0], x[-1], padding=0.02)

        imax = int(np.argmax(sig))
        if sig[imax] <= threshold:
            sp.setYRange(0, top * 1.25, padding=0)
            self._show_result(None, threshold)
            return
        start_idx = end_idx = imax
        while start_idx > 0 and sig[start_idx - 1] > bg:
            start_idx -= 1
        while end_idx < n - 1 and sig[end_idx + 1] > bg:
            end_idx += 1

        if auto:
            parts = PeakDetection._split_auto_watershed_1d(sig, start_idx, end_idx, bg, threshold)

            def passes(L, R, V):
                return auto_valley_z(L, R, V) > AUTO_Z_LIMIT
        else:
            parts = PeakDetection._split_watershed_1d(sig, start_idx, end_idx, bg, threshold,
                                                      min_valley_ratio=valley_ratio)

            def passes(L, R, V):
                return V / min(L, R) < valley_ratio

        region = sig[start_idx:end_idx + 1]
        maxima, _ = _find_peaks(region, height=threshold, distance=2)
        valleys = {}
        keep = [int(maxima[0])] if len(maxima) else []
        for mi in maxima[1:]:
            li, ri = keep[-1], int(mi)
            v_local = li + int(np.argmin(region[li:ri + 1]))
            L, R, V = float(region[li]), float(region[ri]), float(region[v_local])
            ok = passes(L, R, V)
            valleys[start_idx + v_local] = (V / min(L, R), auto_valley_z(L, R, V), ok)
            if ok:
                keep.append(ri)
            elif R > L:
                keep[-1] = ri
        pairs = sorted(valleys.items())
        for v_global, (ratio, z, ok) in pairs:
            color = p.success if ok else "#9b59b6"
            mp.addItem(pg.ScatterPlotItem([x[v_global]], [sig[v_global]], symbol="t", size=13,
                                          brush=pg.mkBrush(color), pen=None))
            vt = pg.TextItem(f"z {z:.1f}" if auto else f"{ratio:.2f}", color=color, anchor=(0.5, 1))
            vt.setPos(x[v_global], sig[v_global] + top * 0.03)
            mp.addItem(vt)

        palette = ("#3498db", "#e74c3c", "#27ae60", "#f39c12", "#8e44ad")
        split = len(parts) > 1
        main_pen = pg.mkPen(color=(30, 144, 255), width=1)
        main_pen.setCosmetic(True)
        for plot in (sp, fp):
            plot.plot(x, sig, pen=main_pen)
            plot.addItem(pg.InfiniteLine(pos=bg, angle=0, pen=pg.mkPen(color=(128, 128, 128), width=1,
                                                                       style=Qt.DashLine)))
            plot.addItem(pg.InfiniteLine(pos=threshold, angle=0, pen=pg.mkPen(color=(220, 20, 60), width=1,
                                                                              style=Qt.DashLine)))
            plot.setYRange(0, top * 1.3, padding=0)
            plot.setXRange(x[0], x[-1], padding=0.02)

        cut_areas = []
        for k, (a_idx, b_idx) in enumerate(parts):
            rgb = QColor(palette[k % len(palette)] if split else p.accent)
            lo = a_idx - 1 if k > 0 else a_idx
            xs, ys = x[lo:b_idx + 1], sig[lo:b_idx + 1]
            sp.addItem(pg.FillBetweenItem(pg.PlotDataItem(xs, ys), pg.PlotDataItem(xs, np.full(len(xs), bg)),
                                          brush=pg.mkBrush(rgb.red(), rgb.green(), rgb.blue(), 90)))
            sp.plot(xs, ys, pen=pg.mkPen(rgb, width=1.5))
            seg = sig[a_idx:b_idx + 1]
            area = float(np.sum(np.where(seg > bg, seg - bg, 0.0)))
            cut_areas.append(area)
            px = float(x[a_idx + int(np.argmax(seg))])
            lbl = pg.TextItem(f"{'Peak ' + str(k + 1) if split else 'One event'}\n{area:,.0f} counts",
                              color=rgb, anchor=(0.5, 0))
            lbl.setPos(px, top * (1.25 if k % 2 == 0 else 1.1))
            sp.addItem(lbl)
            if k > 0:
                sp.addItem(pg.InfiniteLine(pos=x[a_idx - 1], angle=90,
                                           pen=pg.mkPen("#9b59b6", width=1.5, style=Qt.DashLine)))

        shared_areas = []
        if auto and split:
            res = share_counts_by_shape(sig, parts, bg, bg, dw * 1e-6, AUTO_NOISE_FACTOR,
                                        return_curves=True)
            if res is not None:
                shared_areas, curves, shared = res
                lo = parts[0][0]
                xs = x[lo:lo + shared.shape[1]]
                base = np.full(len(xs), bg)
                for k in range(len(shared_areas)):
                    rgb = QColor(palette[k % len(palette)])
                    upper = base + shared[k]
                    fp.addItem(pg.FillBetweenItem(pg.PlotDataItem(xs, upper), pg.PlotDataItem(xs, base),
                                                  brush=pg.mkBrush(rgb.red(), rgb.green(), rgb.blue(), 110)))
                    fp.plot(xs, bg + curves[k], pen=pg.mkPen(rgb, width=1.3, style=Qt.DashLine))
                    base = upper
                    d = 100 * (shared_areas[k] - cut_areas[k]) / cut_areas[k] if cut_areas[k] else 0.0
                    lbl = pg.TextItem(f"Peak {k + 1}\n{shared_areas[k]:,.0f} counts ({d:+.0f}%)",
                                      color=rgb, anchor=(0.5, 0))
                    lbl.setPos(float(xs[int(np.argmax(curves[k]))]), top * (1.25 if k % 2 == 0 else 1.1))
                    fp.addItem(lbl)
        elif auto:
            t = pg.TextItem("One particle: nothing to share", color=p.text_muted, anchor=(0.5, 0))
            t.setPos(float(x[n // 2]), top * 1.2)
            fp.addItem(t)

        if split and shared_areas:
            facts = tuple(f"<span style='color:{p.text_secondary}'>Peak {k + 1}</span>  cut <b>{ca:,.0f}</b>"
                          f"  →  shared <b>{fa:,.0f}</b>"
                          for k, (ca, fa) in enumerate(zip(cut_areas, shared_areas)))[:2]
        elif split:
            facts = tuple(f"<span style='color:{p.text_secondary}'>Peak {k + 1}</span>  <b>{a:,.0f}</b> counts"
                          for k, a in enumerate(cut_areas))[:2]
        else:
            facts = (f"<span style='color:{p.text_secondary}'>Event</span>  <b>{sum(cut_areas):,.0f}</b> counts",)
        facts = facts + ("",) * (2 - len(facts))
        if not pairs:
            checks = (("Only one maximum above the threshold, so there is no valley to test", False),
                      ("", None), ("", None))
        else:
            rows = []
            order = sorted(enumerate(pairs), key=lambda t: (-t[1][1][1]) if auto else t[1][1][0])
            for i, (_, (ratio, z, ok)) in order[:3]:
                if auto:
                    rows.append((f"Valley {i + 1}:  z = {z:.1f}  {'>' if ok else '≤'}  {AUTO_Z_LIMIT:.0f}"
                                 f"  →  {'split' if ok else 'no split'}", ok))
                else:
                    rows.append((f"Valley {i + 1}:  ratio {ratio:.2f}  {'<' if ok else '≥'}  {valley_ratio:.2f}"
                                 f"  →  {'split' if ok else 'no split'}", ok))
            checks = tuple(rows) + (("", None),) * (3 - len(rows))
        self._show_result((split, checks, facts), threshold)
        if split:
            self._res_head.setText(f"Split into {len(parts)} events")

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


def _set_style(dialog, qss):
    """Give *dialog* a style sheet, unless it has the same one already.

    Setting it styles every widget of the window again, which takes longer
    than building them.
    """
    if dialog.styleSheet() != qss:
        dialog.setStyleSheet(qss)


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


        remove_widgets(gl)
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


DETECTION_PAGE_WIDTH = 891
"""Width the widest page of the Detection Methods window needs."""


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
             self._tab_simulator),
            ("Peak Integration", "fa6s.chart-area",
             "Compare how each method sets the integration bounds and the area of an event.",
             self._tab_integration),
            ("Iterative Threshold", "fa6s.arrows-rotate",
             "How the threshold and the background λ are refined together until they converge.",
             self._tab_iterative),
            ("Watershed Splitting", "fa6s.code-branch",
             "Separate the signals of two particles that arrive in the same ion cloud.",
             self._tab_watershed),
            ("Lookup Table", "fa6s.table-cells",
             "Compound Poisson-lognormal detection thresholds for each λ and σ. "
             "Lockwood et al., J. Anal. At. Spectrom. 2025, 40, 2633–2640 · "
             "DOI: 10.1039/d5ja00230c",
             self._tab_lut),
        ])

        self._help_stack.setMinimumWidth(DETECTION_PAGE_WIDTH)
        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        """Reapply the palette-aware QSS whenever the theme changes.

        Args:
            None
        """
        _set_style(self, _help_dialog_qss())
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
        """Build the Peak Integration sub-tab.

        Returns:
            QWidget: Page content.
        """
        self._integration_vis = PeakIntegrationVisualizer()
        self._integration_vis.setMinimumHeight(0)
        return self._integration_vis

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
    like the Settings window. The content of a page is built when the page is
    first shown, so the window opens without waiting for the others.

    Args:
        dialog (QDialog): Window to fill.
        title (str): Heading at the top of the sidebar.
        pages (list[tuple]): ``(label, icon, subtitle, build)`` for each page,
            where ``build`` returns its widget. The label is also the page
            title; write ``&&`` for an ampersand.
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
    to_build = {}

    def _show(index):
        if index in to_build:
            stack.widget(index).layout().addWidget(to_build.pop(index)(), 1)
        stack.setCurrentIndex(index)
        buttons[index].setChecked(True)

    for index, (label, icon, subtitle, build) in enumerate(pages):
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
        to_build[index] = build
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
             self._tab_ionic),
            ("Transport Rate", "fa6s.droplet",
             "How the transport rate η is calculated, with the equations of each method.",
             self._tab_transport),
            ("Detection && SIA", "fa6s.magnifying-glass",
             "Detection thresholds and the single-ion area (SIA) equations.",
             lambda: self._topic_tab("detection")),
            ("Quantification", "fa6s.scale-balanced",
             "From counts to mass, moles, diameter and concentration.",
             lambda: self._topic_tab("quantification")),
            ("Clustering", "fa6s.circle-nodes",
             "How particles are grouped by their composition.",
             lambda: self._topic_tab("clustering")),
        ])

        theme.themeChanged.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self):
        """Reapply the palette-aware QSS whenever the theme changes.

        Args:
            None
        """
        _set_style(self, _help_dialog_qss())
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
        version = QLabel("<h3 style='margin:0; font-size:11px; font-weight:600;'>Version 1.15.0</h3>")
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
        _set_style(self, _help_dialog_qss())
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