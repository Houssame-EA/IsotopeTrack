"""The particle data the assistant works on, as one pandas table.

A canvas stream is a list of particle dictionaries. Small models make many
mistakes walking those nested dictionaries, so :class:`Dataset` turns the
stream into one row per particle with flat columns such as ``mass_fg_56Fe``,
and gathers what the main window knows about it: the samples, each run's
acquisition time and the calibrated detection limits.

Nothing here touches Qt, so it is cheap to test.
"""
from __future__ import annotations

import logging
import re
import threading
from collections.abc import Sequence

import numpy as np
import pandas as pd

from results.ai.large_table import LARGE, LargeTable, sparse_column
from results.detected import detected
from results.particle_reader import as_dicts, isotope_labels, particle_totals, particle_values
from tools.particle_classifier_relabel import BUCKET_KEY

_itk_log = logging.getLogger("IsotopeTrack.results.ai.data")

QUANTITIES = {
    'counts': 'elements',
    'mass_fg': 'element_mass_fg',
    'moles_fmol': 'element_moles_fmol',
    'diameter_nm': 'element_diameter_nm',
    'particle_mass_fg': 'particle_mass_fg',
    'particle_diameter_nm': 'particle_diameter_nm',
    'mass_pct': 'mass_percentages',
    'mole_pct': 'mole_percentages',
}

BASE_COLUMNS = ('sample', 'run', 't_start', 't_end', 'duration_ms', 'n_elements', 'combo', 'class', 'total_mass_fg',
                'total_moles_fmol', 'total_particle_mass_fg')
"""Columns of the table that are not for one isotope."""

QUANTITY_UNITS = {
    'counts': 'counts', 'mass_fg': 'fg', 'moles_fmol': 'fmol', 'diameter_nm': 'nm',
    'particle_mass_fg': 'fg', 'particle_diameter_nm': 'nm',
    'mass_pct': '%', 'mole_pct': '%',
}

QUANTITY_ALIASES = {
    'count': 'counts', 'signal': 'counts', 'intensity': 'counts', 'cts': 'counts',
    'mass': 'mass_fg', 'fg': 'mass_fg', 'element_mass_fg': 'mass_fg',
    'moles': 'moles_fmol', 'mol': 'moles_fmol', 'fmol': 'moles_fmol',
    'element_moles_fmol': 'moles_fmol',
    'diameter': 'diameter_nm', 'size': 'diameter_nm', 'd': 'diameter_nm',
    'nm': 'diameter_nm', 'element_diameter_nm': 'diameter_nm',
    'mass%': 'mass_pct', 'mass_percent': 'mass_pct', 'mass_percentages': 'mass_pct',
    'mole%': 'mole_pct', 'mole_percent': 'mole_pct', 'mole_percentages': 'mole_pct',
    'compound_mass': 'particle_mass_fg', 'compound_diameter': 'particle_diameter_nm',
}

LIMIT_KEYS = {'counts': 'counts', 'mass_fg': 'mass', 'diameter_nm': 'd'}

LIMIT_QUANTITIES = ('counts', 'mass_fg', 'diameter_nm', 'particle_mass_fg', 'particle_diameter_nm')

_HIDDEN_CONTEXT_KEYS = ('parent_window', 'particle_data', 'acquisition')


def resolve_quantity(name):
    """Map a loosely written quantity name to its canonical form.

    Args:
        name (str): Something like ``"mass"``, ``"size"`` or ``"diameter_nm"``.

    Returns:
        str: One of :data:`QUANTITIES`.

    Raises:
        KeyError: When the name matches no quantity.
    """
    key = str(name or '').strip().lower().replace(' ', '_')
    if key in QUANTITIES:
        return key
    if key in QUANTITY_ALIASES:
        return QUANTITY_ALIASES[key]
    raise KeyError(f"Unknown quantity '{name}'. Use one of: {', '.join(QUANTITIES)}")


def _float(v):
    """Return *v* as a float, or NaN when it is missing or not a number."""
    try:
        out = float(v)
    except (TypeError, ValueError):
        return float('nan')
    return out if out == out else float('nan')


NO_ROWS = np.zeros(0, dtype=np.intp)


def _middle(values, rows):
    """Median of the usable values in some rows.

    Args:
        values (numpy.ndarray | None): A value for every row.
        rows (numpy.ndarray): The rows to look at.

    Returns:
        float: Median of the finite values above zero, 0 when there are none.
    """
    if values is None:
        return 0.0
    found = values[rows]
    found = found[np.isfinite(found) & (found > 0)]
    return float(np.median(found)) if found.size else 0.0


class ParticleDicts(Sequence):
    """The particles as dictionaries, made only when something looks at them.

    Generated code may walk the particles one by one, but it nearly always
    uses the table instead, so the dictionaries are not made in advance.
    """

    def __init__(self, particles):
        """Remember the particles.

        Args:
            particles (ParticleTable): The particles.
        """
        self._particles = particles
        self._made = None

    def _dicts(self):
        """The dictionaries, made on first use."""
        if self._made is None:
            self._made = list(as_dicts(self._particles))
        return self._made

    def __len__(self):
        return len(self._particles)

    def __getitem__(self, index):
        return self._dicts()[index]

    def __iter__(self):
        return iter(self._dicts())


def particle_frame(particles, default_sample='Sample'):
    """Build one row per particle with flat per-element columns.

    Columns:
        ``sample``, ``run`` (the original acquisition when samples were
        pooled), ``t_start``/``t_end`` in s, ``duration_ms``, ``n_elements``,
        ``combo`` (detected elements joined with ``" + "``), totals, an
        optional ``class`` from the Particle Classifier, and one column per
        quantity and element, e.g. ``mass_fg_56Fe``. An element that was not
        detected in a particle is NaN, never zero. Particles without a
        compound correction get ``particle_mass_fg_<el>`` and
        ``particle_diameter_nm_<el>`` equal to the element values, as the
        main window does for a pure element.

    Args:
        particles (ParticleTable): Particles from the canvas.
        default_sample (str): Sample name for particles that carry none.

    Returns:
        pandas.DataFrame: The particle table, elements ordered by how often
        they are detected.
    """
    n = len(particles)

    def objects(values):
        column = np.empty(n, dtype=object)
        column[:] = values
        return column

    samples = [a or b or default_sample for a, b in zip(
        particle_values(particles, 'source_sample'), particle_values(particles, '_source_sample'))]
    base = {
        'sample': objects(samples),
        'run': objects([o or s for o, s in zip(
            particle_values(particles, 'original_sample'), samples)]),
        't_start': np.array([_float(v) for v in particle_values(particles, 'start_time')]),
        't_end': np.array([_float(v) for v in particle_values(particles, 'end_time')]),
        'total_mass_fg': particle_totals(particles, 'total_element_mass_fg', np.nan),
        'total_moles_fmol': particle_totals(particles, 'total_element_moles_fmol', np.nan),
        'total_particle_mass_fg': particle_totals(particles, 'total_particle_mass_fg', np.nan),
    }
    per_q = {}
    detect = {}
    is_large = n * len(isotope_labels(particles)) * len(QUANTITIES) * 8 > LARGE
    for q, field in QUANTITIES.items():
        found = detected(particles, field)
        store = per_q[q] = {}
        order = np.argsort(found.isotope, kind='stable')
        ends = np.cumsum(np.bincount(found.isotope, minlength=len(found.labels)))
        for el, mine in zip(found.labels, np.split(order, ends[:-1])):
            if is_large:
                store[el] = sparse_column(n, found.particle[mine], found.value[mine])
                continue
            store[el] = np.full(n, np.nan)
            store[el][found.particle[mine]] = found.value[mine]
        if q == 'counts':
            detect = found.particles_per_isotope()
            combos, n_el = found.names_per_particle()
    classes = objects(particle_values(particles, BUCKET_KEY))
    order = sorted(detect, key=lambda e: (-detect[e], e))
    cols = dict(base)
    cols['duration_ms'] = (base['t_end'] - base['t_start']) * 1000.0
    cols['n_elements'] = n_el
    cols['combo'] = combos
    if any(classes.tolist()):
        cols['class'] = np.where(pd.isna(classes), 'Unclassified', classes)
    for q in ('mass_fg', 'diameter_nm'):
        element_store, particle_store = per_q[q], per_q[f'particle_{q}']
        for el, arr in element_store.items():
            if el not in particle_store:
                particle_store[el] = arr.copy()
    for q in QUANTITIES:
        store = per_q[q]
        for el in order:
            if el in store:
                cols[f'{q}_{el}'] = store[el]
    df = LargeTable(cols, copy=False) if is_large else pd.DataFrame(cols)
    df.attrs['elements'] = order
    return df


def _symbol(label):
    """Return the element symbol of an isotope label such as ``56Fe``."""
    m = re.match(r'^\s*(\d*)\s*([A-Za-z]+)', str(label))
    return m.group(2) if m else str(label)


class Dataset:
    """Everything the assistant knows about the connected particle stream.

    The particle table and the summaries are built once and cached, so every
    question in a conversation reuses them.

    Attributes:
        particles (Sequence[dict]): Raw particle dictionaries.
        kind (str): ``sample_data`` or ``multiple_sample_data``.
        sample_names (list): Samples in canvas order.
        check_values (results.ai.check_values.Values | None): What the check of figures read, once there was one.
    """

    def __init__(self, data_context=None, parent_window=None):
        """Wrap a canvas data context.

        Args:
            data_context (dict): The node's input data.
            parent_window: The main window, used only to read detection limits.
        """
        self.data_context = data_context or {}
        self._stream = self.data_context.get('particle_data') or []
        self.particles = ParticleDicts(self._stream)
        self.kind = self.data_context.get('type', '')
        self._parent_window = parent_window or self.data_context.get('parent_window')
        self._df = None
        self._limits = None
        self._runs = None
        self._acquisition = None
        self._acquisition_done = False
        self._lock = threading.Lock()
        self.check_values = None
        names = list(self.data_context.get('sample_names') or [])
        if not names and self.data_context.get('sample_name'):
            names = [self.data_context.get('sample_name')]
        self._declared_samples = [str(n) for n in names]

    def __len__(self):
        """Return the number of particles."""
        return len(self.particles)

    @property
    def default_sample(self):
        """Name used for particles that do not carry a sample."""
        return str(self.data_context.get('sample_name') or 'Sample')

    @property
    def df(self):
        """The particle table (see :func:`particle_frame`), built on first use."""
        if self._df is None:
            with self._lock:
                if self._df is None:
                    self._df = particle_frame(self._stream, self.default_sample)
        return self._df

    @property
    def usual_columns(self):
        """Columns that every table has, without those that the code of a model added."""
        wanted = [f'{quantity}_{label}' for quantity in QUANTITIES for label in self.elements]
        return {*BASE_COLUMNS, *wanted}

    @property
    def elements(self):
        """Detected isotope labels, most frequent first."""
        return list(self.df.attrs.get('elements', []))

    @property
    def samples(self):
        """Sample names, in canvas order first, then any others found."""
        seen = list(dict.fromkeys(self.df['sample'].tolist())) if len(self) else []
        ordered = [s for s in self._declared_samples if s in seen]
        return ordered + [s for s in seen if s not in ordered]

    def safe_context(self):
        """Return the data context without the main window or the raw particles.

        Generated code sees this copy. Handing it the main window would let it
        reach the whole application.

        Returns:
            dict: Shallow copy holding only plain metadata.
        """
        return {k: v for k, v in self.data_context.items() if k not in _HIDDEN_CONTEXT_KEYS}

    def resolve_element(self, name):
        """Find the isotope label a user or model meant.

        Accepts the exact label (``"56Fe"``), the symbol (``"Fe"``, any case)
        or the label written backwards (``"Fe56"``, ``"Fe-56"``).

        Args:
            name (str): Element name as written.

        Returns:
            str: The matching label.

        Raises:
            KeyError: When nothing matches, listing the labels available.
        """
        labels = self.elements
        text = str(name).strip()
        if text in labels:
            return text
        squashed = re.sub(r'[\s\-_]', '', text)
        flipped = re.match(r'^([A-Za-z]+)(\d+)$', squashed)
        if flipped:
            squashed = flipped.group(2) + flipped.group(1)
        for lab in labels:
            if lab.lower() == squashed.lower():
                return lab
        hits = [lab for lab in labels if _symbol(lab).lower() == squashed.lower()]
        if hits:
            return hits[0]
        raise KeyError(f"No element '{name}' in this data. Available: {', '.join(labels)}")

    def column(self, quantity, element):
        """Return the column name for a quantity of an element.

        Args:
            quantity (str): Quantity name, aliases allowed.
            element (str): Element name, symbol allowed.

        Returns:
            str: Column name such as ``diameter_nm_48Ti``.

        Raises:
            KeyError: When that column does not exist.
        """
        q = resolve_quantity(quantity)
        el = self.resolve_element(element)
        name = f'{q}_{el}'
        if name not in self.df.columns and q.startswith('particle_'):
            name = f"{q[len('particle_'):]}_{el}"
        if name not in self.df.columns:
            raise KeyError(f"No {q} values for {el} in this data")
        return name

    def runs(self):
        """Acquisition span of each run, the base of the coincidence estimates.

        A run's span is taken from its first particle start to its last
        particle end, which is a lower bound of the real acquisition time.

        Returns:
            pandas.DataFrame: One row per run with ``n``, ``t0``, ``t1``,
            ``span_s`` and ``median_duration_ms``.
        """
        if self._runs is None:
            df = self.df
            if not len(df):
                self._runs = pd.DataFrame(columns=['run', 'n', 't0', 't1', 'span_s',
                                                   'median_duration_ms'])
            else:
                g = df.groupby('run', sort=False)
                out = pd.DataFrame({
                    'n': g.size(),
                    't0': g['t_start'].min(),
                    't1': g['t_end'].max(),
                    'median_duration_ms': g['duration_ms'].median(),
                })
                out['span_s'] = (out['t1'] - out['t0']).clip(lower=0)
                self._runs = out.reset_index()
        return self._runs

    def limits(self):
        """Calibrated detection limits, per element, quantity and sample.

        Read through the Figure Builder's limit helper, so they are the same
        numbers the calibration table and the plots show.

        Returns:
            dict: ``{label: {"counts" | "mass_fg" | "diameter_nm": {sample: value}}}``,
            empty when no main window is connected.
        """
        if self._limits is not None:
            return self._limits
        self._limits = {}
        if self._parent_window is None or not len(self):
            return self._limits
        try:
            from results.figure_builder.core.limits import detection_limits
            runs = sorted(set(self.df['run'].tolist()))
            raw = detection_limits(self._parent_window, runs, self.elements) or {}
        except Exception:
            _itk_log.exception("Could not read detection limits")
            raw = {}
        rename = {v: k for k, v in LIMIT_KEYS.items()}
        run_to_sample = self.df.groupby('run')['sample'].first().to_dict()
        for label, per in raw.items():
            entry = {}
            for key, by_run in (per or {}).items():
                q = rename.get(key)
                if not q:
                    continue
                by_sample = {}
                for run, value in by_run.items():
                    sample = run_to_sample.get(run, run)
                    by_sample[sample] = max(by_sample.get(sample, 0.0), float(value))
                entry[q] = by_sample
            if entry:
                self._limits[label] = entry
        self._add_particle_limits(self._limits)
        return self._limits

    @property
    def acquisition(self):
        """Raw signals and per-sample results, or ``None`` when there are none.

        Returns:
            results.ai.acquisition.Acquisition | None: The source, from the
            data context or the main window.
        """
        if not self._acquisition_done:
            from results.ai.acquisition import from_dataset
            mapping = {}
            if len(self):
                mapping = self.df.groupby('run', sort=False)['sample'].first().to_dict()
            try:
                self._acquisition = from_dataset(self.data_context, self._parent_window, mapping)
            except Exception:
                _itk_log.exception("Could not read the raw signals")
                self._acquisition = None
            self._acquisition_done = True
        return self._acquisition

    def quality(self):
        """What the checks of the app found about the signals.

        Returns:
            pandas.DataFrame: See :data:`results.ai.acquisition.QUALITY_COLUMNS`; empty when nothing was checked.
        """
        from results.ai.acquisition import quality_frame
        given = self.data_context.get('quality')
        if given is not None:
            return quality_frame(given)
        if self.acquisition is None:
            return quality_frame([])
        try:
            return self.acquisition.quality()
        except Exception:
            _itk_log.exception("Could not read what the checks found")
            return quality_frame([])

    def set_limits(self, limits):
        """Replace the detection limits, mainly for tests and the benchmark.

        Args:
            limits (dict): Same shape as :meth:`limits` returns.
        """
        self._limits = {k: dict(v) for k, v in (limits or {}).items()}
        self._add_particle_limits(self._limits)

    def _add_particle_limits(self, limits):
        """Add the compound-corrected limits next to the element ones.

        A compound scales every particle's element mass by the same factor,
        ``particle_mass = element_mass / mass_fraction``, and its diameter
        follows ``d = k * m^(1/3)`` for one density. Both factors are read
        from the particles of each sample, so the limit lands on the same
        scale as ``particle_mass_fg_<el>`` and ``particle_diameter_nm_<el>``.

        Args:
            limits (dict): Limits to complete in place.
        """
        if not len(self):
            return
        df = self.df
        rows_of = None
        for el, entry in limits.items():
            masses = entry.get('mass_fg') or {}
            if not masses or 'particle_mass_fg' in entry:
                continue
            m_col, pm_col, pd_col = f'mass_fg_{el}', f'particle_mass_fg_{el}', f'particle_diameter_nm_{el}'
            if m_col not in df.columns:
                continue
            if rows_of is None:
                rows_of = df[['sample']].groupby('sample', sort=False).indices
            ratios, factors = self._compound_factors(m_col, pm_col, pd_col)
            p_mass, p_diam = {}, {}
            for sample, lod in masses.items():
                rows = rows_of.get(sample, NO_ROWS)
                ratio = _middle(ratios, rows) or 1.0
                p_mass[sample] = float(lod) * ratio
                factor = _middle(factors, rows)
                if factor:
                    p_diam[sample] = factor * float(np.cbrt(p_mass[sample]))
                    continue
                d = (entry.get('diameter_nm') or {}).get(sample)
                if d and abs(ratio - 1.0) < 1e-9:
                    p_diam[sample] = float(d)
            entry['particle_mass_fg'] = p_mass
            if p_diam:
                entry['particle_diameter_nm'] = p_diam

    def _compound_factors(self, m_col, pm_col, pd_col):
        """What links the element mass of every particle to its compound mass and diameter.

        Args:
            m_col (str): Column of the element mass.
            pm_col (str): Column of the compound mass.
            pd_col (str): Column of the compound diameter.

        Returns:
            tuple: Compound mass by element mass, and diameter by the cube root
            of the compound mass, as arrays; ``None`` without these columns.
        """
        df = self.df
        if pm_col not in df.columns:
            return None, None
        with np.errstate(divide='ignore', invalid='ignore'):
            mass = df[pm_col].to_numpy(dtype=float)
            ratios = mass / df[m_col].to_numpy(dtype=float)
            factors = df[pd_col].to_numpy(dtype=float) / np.cbrt(mass) if pd_col in df.columns else None
        return ratios, factors

    def lod(self, element, quantity='mass_fg', sample=None):
        """Detection limit of one element.

        Args:
            element (str): Element name.
            quantity (str): ``counts``, ``mass_fg`` or ``diameter_nm``.
            sample (str): A sample, or ``None`` for the highest limit of all
                samples, the level above which every sample detects it.

        Returns:
            float | None: The limit, or ``None`` when it is not known.
        """
        q = resolve_quantity(quantity)
        el = self.resolve_element(element)
        per = (self.limits().get(el) or {}).get(q) or {}
        if not per:
            return None
        if sample is not None:
            v = per.get(sample)
            return float(v) if v else None
        return float(max(per.values()))

    def concentrations_available(self):
        """Whether particle number concentrations can be computed."""
        return bool(self.per_ml_factor())

    def per_ml_factor(self):
        """Particles-per-mL factor of each sample, from the concentration metadata.

        Returns:
            dict: ``{sample: dilution / volume_ml}``, empty when unavailable.
        """
        meta = self.data_context.get('concentration_meta')
        out = {}
        if not isinstance(meta, dict):
            return out
        for sample, entry in meta.items():
            if not isinstance(entry, dict):
                continue
            vol = _float(entry.get('volume_ml'))
            dil = _float(entry.get('dilution_factor', 1.0))
            if vol > 0 and dil == dil:
                out[str(sample)] = dil / vol
        missing = [sample for sample in self.samples if sample not in out] if out else []
        if missing and len(meta) == 1:
            out.update(self._factors_of_parts(missing, _float(next(iter(meta.values())).get('dilution_factor', 1.0))))
        return out

    def _factors_of_parts(self, samples, together):
        """Particles-per-mL factor of samples that a node put together, from the main window.

        Args:
            samples (list[str]): The samples.
            together (float): Dilution that the node has for all of them.

        Returns:
            dict[str, float]: Those whose volume is known.
        """
        volume, dilution = (getattr(self._parent_window, name, None) for name in ('effective_volume_ml', 'get_sample_dilution'))
        if volume is None or dilution is None:
            return {}
        found = {}
        for sample in samples:
            try:
                size, own = _float(volume(sample)), _float(dilution(sample))
            except Exception:
                _itk_log.exception("The volume of %s could not be read", sample)
                continue
            if size > 0 and own == own:
                found[sample] = size, own
        same = len({own for _, own in found.values()}) == 1
        return {sample: (together if same and together == together else own) / size for sample, (size, own) in found.items()}
