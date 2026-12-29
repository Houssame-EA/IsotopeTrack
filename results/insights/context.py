"""The particles of a search as columns, shared by all searches."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field

import numpy as np

from results.detected import detected
from results.insights.columns import Columns
from results.insights.isotope_names import symbol_of
from results.insights.quantities import DATA_KEY_LABELS
from results.insights.replicates import ReplicateGroup, resolve_groups
from results.insights.scope import BATCH_SPLITS, AnalysisScope, raw_pool, resolve_scope
from results.particle_reader import (
    isotope_labels,
    join_particles,
    keep_isotopes,
    particle_values,
    split_particles,
    take_particles,
)

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


FOCUS_CAP = 20
"""Most findings one detector keeps when the search is focused on one element."""


def _build_matrix(
    particles, data_key: str = "elements",
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Build the element matrix in a single sparse pass.

    Only the elements each particle actually carries are visited, rather than
    every element for every particle, which matters because most particles
    carry a small fraction of the elements present across a sample.

    Args:
        particles: The particles, a :class:`core.model.ParticleTable`.
        data_key: Which measurement to read, such as ``"elements"`` for raw
            counts or ``"element_diameter_nm"`` for size.

    Returns:
        A ``(matrix, det_mask)`` pair. Both are keyed by element label and
        every array has length ``len(particles)``. ``matrix[el][i]`` holds the
        concentration of *el* in particle *i*, or ``0.0`` where the element was
        not detected. ``det_mask[el][i]`` records whether the element was
        detected at all, which is what separates a genuine non-detect from a
        measured zero — callers sensitive to censoring should mask on
        ``det_mask`` rather than testing ``> 0``. Elements with no positive
        reading anywhere are omitted entirely.
    """
    n = len(particles)
    if not n:
        return {}, {}
    found = detected(particles, data_key)
    order = np.argsort(found.isotope, kind="stable")
    ends = np.cumsum(np.bincount(found.isotope, minlength=len(found.labels)))[:-1]
    entries = {label: (found.particle[mine], found.value[mine], mine)
               for label, mine in zip(found.labels, np.split(order, ends))} if found.labels else {}
    matrix = Columns(n, dict(sorted(entries.items(), key=lambda item: item[1][2][0])))
    return matrix, matrix.detections()


@dataclass
class AnalysisContext:
    """Precomputed data shared by every analysis run against one scope.

    Building this is the expensive part of the panel, so it happens once per
    scope and is reused across insight categories.

    Attributes:
        scope: The scope this context was built for.
        particles: The particles in scope, concatenated sample by sample; a list
            of dictionaries or a table.
        matrix: Element label to concentration array, zero-filled at
            non-detects. Every array is ``n`` long.
        det_mask: Element label to boolean detection array, distinguishing a
            non-detect from a measured zero.
        det_counts: Element label to the number of particles detecting it.
        sample_idx: For each particle, the index of its sample within
            ``scope.sample_names``. This is what lets between-sample analyses
            group particles that carry no ``source_sample`` key of their own.
        unit_matrices: Matrices for measurements other than raw counts, built
            on first use and keyed by data key. Scanning sizes costs nothing
            until something actually asks for them.
        cache: Scratch space detectors use to share derived arrays, such as
            the number of elements per particle.
        label: Which part of the scope this context covers: empty for the
            whole scope, or a replicate group's name for a group subset.
        whole: For a group subset, the context over the whole scope, where
            properties of the instrument rather than of one material, such as
            the signal at which isotope ratios start to saturate, are
            measured on every particle at once.
    """

    scope: AnalysisScope
    particles: object
    matrix: dict[str, np.ndarray]
    det_mask: dict[str, np.ndarray]
    det_counts: dict[str, int]
    sample_idx: np.ndarray
    unit_matrices: dict = field(default_factory=dict)
    cache: dict = field(default_factory=dict)
    label: str = ""
    focus: str = ""
    whole: object = field(default=None, repr=False, compare=False)

    def involves(self, *labels) -> bool:
        """Whether a finding about *labels* concerns the focused element.

        Always true without a focus. Isotope labels are compared by element
        symbol, so every isotope of the focused element counts.
        """
        if not self.focus:
            return True
        return any(symbol_of(label) == self.focus for label in labels)

    def cap(self, n: int) -> int:
        """How many findings a detector may keep: *n*, or many more under a focus."""
        return max(n, FOCUS_CAP) if self.focus else n

    @property
    def n(self) -> int:
        """Return the number of particles in the context."""
        return len(self.particles)

    @property
    def sample_names(self) -> list[str]:
        """Return the scope's sample names as a list."""
        return list(self.scope.sample_names)

    @property
    def is_multi(self) -> bool:
        """Return whether the context spans more than one sample."""
        return self.scope.is_multi

    def elements_by_abundance(self) -> list[str]:
        """Rank every element by how many particles detected it.

        Returns:
            Element labels, most frequently detected first.
        """
        ranked = [el for el, _ in sorted(self.det_counts.items(), key=lambda x: -x[1])]
        if self.focus:
            ranked.sort(key=lambda el: symbol_of(el) != self.focus)
        return ranked

    def frequent_elements(self, min_frac: float = 0.04, min_abs: int = 5) -> list[str]:
        """Select the elements detected often enough to be worth testing.

        Filtering these out early keeps rare elements from producing
        statistics that rest on a handful of particles.

        Args:
            min_frac: Minimum share of particles that must detect the element.
            min_abs: Absolute floor applied when the dataset is small.

        Returns:
            Element labels passing the threshold, most abundant first; under
            a focus the focused element's isotopes come first and are kept
            whenever they have at least *min_abs* detections.
        """
        floor = max(min_abs, self.n * min_frac)
        return [el for el in self.elements_by_abundance()
                if self.det_counts[el] >= floor
                or (self.focus and symbol_of(el) == self.focus and self.det_counts[el] >= min_abs)]

    def matrix_for(self, data_key: str) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """Return the matrix and detection mask for one measurement.

        Anything other than raw counts is built the first time it is asked for
        and kept for the life of the context, so a scan that walks several
        units pays for each only once.

        Args:
            data_key: Measurement to read, e.g. ``"element_diameter_nm"``.

        Returns:
            The ``(matrix, det_mask)`` pair for *data_key*.
        """
        if data_key == "elements":
            return self.matrix, self.det_mask
        cached = self.unit_matrices.get(data_key)
        if cached is None:
            cached = _build_matrix(self.particles, data_key)
            self.unit_matrices[data_key] = cached
        return cached

    def available_data_keys(self, sample_size: int = 400) -> list[str]:
        """List the measurements these particles actually carry.

        Which units exist depends on how far the data was calibrated, so this
        looks rather than assumes. Only the first *sample_size* particles are
        inspected, since a key present at all is almost always present broadly.

        Args:
            sample_size: How many particles to inspect.

        Returns:
            Data keys found, in :data:`~results.insights.quantities.DATA_KEY_LABELS` order.
        """
        first = take_particles(self.particles, np.arange(min(sample_size, self.n)))
        return [k for k in DATA_KEY_LABELS if isotope_labels(first, k)]

    def combinations(self) -> tuple[list[tuple[str, ...]], np.ndarray]:
        """The sets of elements detected together, kept for the life of the context.

        Returns:
            ``(combinations, which)``: every combination in the order first
            met, its elements sorted, and for each particle the position of
            its combination, or -1 where nothing was detected.
        """
        if "combinations" not in self.cache:
            labels = sorted(self.det_mask)
            which = np.full(self.n, -1, dtype=np.int64)
            combos: list[tuple[str, ...]] = []
            if labels:
                present = np.column_stack([self.det_mask[el] for el in labels])
                rows = np.flatnonzero(present.any(axis=1))
                packed = np.ascontiguousarray(np.packbits(present[rows], axis=1))
                _, first, of = np.unique(packed.view(f"V{packed.shape[1]}").ravel(),
                                         return_index=True, return_inverse=True)
                order = np.argsort(first)
                which[rows] = np.argsort(order)[of]
                combos = [tuple(labels[j] for j in np.flatnonzero(present[rows[i]]))
                          for i in first[order]]
            self.cache["combinations"] = combos, which
        return self.cache["combinations"]

    def subset(self, mask: np.ndarray, label: str = "") -> AnalysisContext:
        """Return a context over the particles where *mask* is true.

        Columns are sliced rather than rebuilt from the particle dicts, and
        elements with no detection left in the subset are dropped.

        Args:
            mask: Boolean array of length ``n``.
            label: Name for the subset, such as a replicate group.

        Returns:
            A new context sharing this one's scope.
        """
        return PartContext(self, np.flatnonzero(mask), label)

    def forget(self, everything: bool = False) -> None:
        """Let go of the full columns, once a search is over; they are quickly made again.

        Args:
            everything: Also let go of the measurements other than counts, when no other search follows.
        """
        for mapping in (self.matrix, self.det_mask, *(m for pair in self.unit_matrices.values() for m in pair)):
            if isinstance(mapping, Columns):
                mapping.forget()
        for units in (value for key, value in self.cache.items() if key[0] == "within_units"):
            for part, _group in units:
                if part is not self:
                    part.forget(everything)
        if everything:
            self.unit_matrices.clear()

    def group_mask(self, group: ReplicateGroup) -> np.ndarray:
        """Mark the particles belonging to the samples of *group*."""
        names = self.sample_names
        indices = [names.index(m) for m in group.members if m in names]
        return np.isin(self.sample_idx, indices)

    def particle_mask_for(self, elements) -> np.ndarray:
        """Mark the particles carrying at least one of *elements*.

        This is the rule used when scoping a newly added node: a particle is
        kept if any of the elements of interest was detected in it, rather than
        requiring all of them.

        Args:
            elements: Element labels. Unknown labels contribute nothing.

        Returns:
            Boolean array of length ``n``, true where the particle qualifies.
        """
        out = np.zeros(self.n, dtype=bool)
        for el in elements:
            m = self.det_mask.get(el)
            if m is not None:
                out |= m
        return out


class PartContext(AnalysisContext):
    """Some particles of a context, which reads them there instead of keeping a copy.

    Attributes:
        rows: The positions of its particles in the whole context.
    """

    def __init__(self, source: AnalysisContext, kept: np.ndarray, label: str):
        """Take some particles of a context.

        Args:
            source: The context.
            kept: Positions of the particles in it.
            label: Name for the part, such as a replicate group.
        """
        places = np.full(source.n, -1, dtype=np.int64)
        places[kept] = np.arange(len(kept))
        self.rows = source.rows[kept] if isinstance(source, PartContext) else kept
        matrix = source.matrix.part(places) if len(source.matrix) else source.matrix
        super().__init__(
            scope=source.scope, particles=None, matrix=matrix,
            det_mask=matrix.detections() if len(matrix) else source.det_mask,
            det_counts={isotope: matrix.held(isotope) for isotope in matrix},
            sample_idx=source.sample_idx[kept], label=label, focus=source.focus, whole=source.whole or source)

    @property
    def particles(self):
        """The particles, taken from the whole context when they are asked for."""
        return take_particles(self.whole.particles, self.rows)

    @particles.setter
    def particles(self, _none):
        pass

    @property
    def n(self) -> int:
        """Return the number of particles in the context."""
        return len(self.rows)

    def matrix_for(self, data_key: str):
        """The columns of one measurement, from those of the whole context."""
        if data_key == "elements":
            return self.matrix, self.det_mask
        found = self.unit_matrices.get(data_key)
        if found is None:
            whole, _ = self.whole.matrix_for(data_key)
            if not len(whole):
                return {}, {}
            places = np.full(self.whole.n, -1, dtype=np.int64)
            places[self.rows] = np.arange(len(self.rows))
            matrix = whole.part(places, as_met=True)
            found = self.unit_matrices[data_key] = matrix, matrix.detections()
        return found

    def available_data_keys(self, sample_size: int = 400) -> list[str]:
        """List the measurements these particles carry, see the whole context."""
        first = take_particles(self.whole.particles, self.rows[:sample_size])
        return [k for k in DATA_KEY_LABELS if isotope_labels(first, k)]


_CTX_CACHE: dict[str, AnalysisContext] = {}
_CTX_CACHE_MAX = 3
_CTX_LOCK = threading.Lock()


def gather_scope_data(
    scene, parent_window, scope: AnalysisScope
) -> tuple[object, np.ndarray]:
    """Collect the particles for *scope*.

    Only references to dicts that already exist, or the columns of tables, are
    concatenated, so this is cheap enough to run on the GUI thread. Doing so lets the caller hand plain
    data to a worker and keep the scene off the background thread entirely.

    Args:
        scene: The canvas scene, used to locate the particle pool.
        parent_window: Main window holding the loaded particle data.
        scope: The resolved scope to gather for.

    Returns:
        A ``(particles, sample_idx)`` pair, where *sample_idx* gives each
        particle's index into ``scope.sample_names``.
    """
    pool = raw_pool(scene, parent_window, scope)
    parts = []
    idx_parts: list[np.ndarray] = []
    for i, name in enumerate(scope.sample_names):
        chunk = pool.get(name) or []
        if scope.labels:
            chunk = keep_isotopes(chunk, scope.labels)
        parts.append(chunk)
        idx_parts.append(np.full(len(chunk), i, dtype=np.int32))

    sample_idx = (
        np.concatenate(idx_parts) if idx_parts else np.zeros(0, dtype=np.int32)
    )
    return join_particles(parts), sample_idx


def build_context_from(
    scope: AnalysisScope, particles, sample_idx: np.ndarray
) -> AnalysisContext:
    """Build an :class:`AnalysisContext`, reusing a cached one when possible.

    Contexts are cached by scope fingerprint, so switching between insight
    categories reuses the matrix instead of rebuilding it. The cache holds a
    few entries and evicts the oldest.

    Safe to call from a worker thread: it touches no Qt objects and guards the
    cache with a lock.

    Args:
        scope: The scope the particles were gathered for.
        particles: The particles from :func:`gather_scope_data`.
        sample_idx: Per-particle sample index from :func:`gather_scope_data`.

    Returns:
        The context for *scope*, freshly built or from cache.
    """
    with _CTX_LOCK:
        cached = _CTX_CACHE.get(scope.key)
    if cached is not None:
        _itk_log.debug(f"[Insights] context cache hit ({scope.key})")
        return cached

    matrix, det_mask = _build_matrix(particles)
    ctx = AnalysisContext(
        scope=scope,
        particles=particles,
        matrix=matrix,
        det_mask=det_mask,
        det_counts={el: matrix.held(el) for el in matrix},
        sample_idx=sample_idx,
    )

    _itk_log.debug(
        f"[Insights] built context: {ctx.n:,} particles, {len(matrix)} elements, "
        f"{len(scope.sample_names)} sample(s) from {scope.origin}"
    )

    with _CTX_LOCK:
        if len(_CTX_CACHE) >= _CTX_CACHE_MAX:
            _CTX_CACHE.pop(next(iter(_CTX_CACHE)))
        _CTX_CACHE[scope.key] = ctx
    return ctx


def build_context(scene, parent_window, scope: AnalysisScope | None = None) -> AnalysisContext:
    """Resolve, gather and build a context in one call.

    A convenience wrapper for callers with no reason to keep the stages apart,
    such as tests. The panel calls the stages separately so that only the
    matrix build happens off the GUI thread.

    Args:
        scene: The canvas scene.
        parent_window: Main window holding the loaded particle data.
        scope: Scope to use. Resolved from the scene when omitted.

    Returns:
        The analysis context for the resolved scope.
    """
    if scope is None:
        scope = resolve_scope(scene, parent_window)
    particles, sample_idx = gather_scope_data(scene, parent_window, scope)
    return build_context_from(scope, particles, sample_idx)


def invalidate_context_cache() -> None:
    """Drop every cached context and batch split.

    Scope fingerprints already cover sample and particle-count changes, so this
    is needed when the underlying values change without the counts moving, and
    when the canvas or the project is cleared: the caches hold the particles
    they were built from, which would otherwise outlive the data they describe.
    """
    with _CTX_LOCK:
        _CTX_CACHE.clear()
    BATCH_SPLITS.clear()


def focused(ctx: AnalysisContext, symbol: str) -> AnalysisContext:
    """The same context, searching only around the element *symbol*.

    Columns and derived caches are shared, since they do not depend on the
    focus; only which findings the detectors look for changes.
    """
    import dataclasses
    return dataclasses.replace(ctx, focus=symbol_of(symbol))


def context_for_stream(data: dict | None) -> AnalysisContext | None:
    """Build an analysis context from a canvas data stream.

    Used by nodes that receive particles over a link, such as the AI
    assistant, rather than reading the loaded pool. Particles are grouped by
    their ``source_sample``, and replicate groups are guessed from the sample
    names.

    Args:
        data: A ``sample_data`` or ``multiple_sample_data`` stream.

    Returns:
        The context, or ``None`` when the stream holds too few particles.
    """
    if not isinstance(data, dict):
        return None
    particles = data.get("particle_data") or []
    if len(particles) < 5:
        return None
    fallback = data.get("sample_name") or "Sample"
    by_sample = split_particles(
        particles, [n or fallback for n in particle_values(particles, "source_sample")])
    listed = list(data.get("sample_names") or [])
    names = [n for n in listed if n in by_sample] + [n for n in by_sample if n not in listed]
    flat = join_particles([by_sample[name] for name in names])
    scope = AnalysisScope(
        tuple(names), "stream", tuple(len(by_sample[n]) for n in names),
        tuple(id(by_sample[n]) for n in names), tuple(resolve_groups(names)),
    )
    matrix, det_mask = _build_matrix(flat)
    return AnalysisContext(
        scope=scope, particles=flat, matrix=matrix, det_mask=det_mask,
        det_counts={el: matrix.held(el) for el in matrix},
        sample_idx=np.repeat(np.arange(len(names), dtype=np.int32),
                             [len(by_sample[name]) for name in names]),
    )
