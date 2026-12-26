"""Trying many clusterings and comparing each with what is known of the samples."""

from __future__ import annotations

import logging
import time

import numpy as np

from results.cluster import helper as fit_helper
from results.cluster.metrics import CVI_FUNCS, METRIC_REGISTRY
from results.cluster.prep import apply_reduction, dr_params_str
from results.cluster.sweep.fit import (
    SWEEP_SEED,
    Preprocessor,
    metric_undefined,
    run_algorithm,
)
from results.cluster.sweep.known_samples import EXTERNAL_METRICS, build_ground_truth
from results.cluster.sweep.options import (
    build_param_grid,
    count_combinations,
    expand_pre_combos,
    normalize_dr_selections,
    params_str,
)

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.run')


SOM_QUALITY_COLS = ('SOM QE', 'SOM TE')
"""Sweep columns for a SOM row's quantization error and topographic error.

Both are lower-is-better and only exist for SOM rows; other rows show a dash.
TE is a fraction (0–1) of particles whose two closest neurons are not grid
neighbours.
"""


class HelperRunner:
    """Run a sweep's fits, reductions and indices in a helper process.

    Pressing Stop ends the one in progress at once (it raises
    :class:`results.cluster.helper.StopRequested`), and :func:`run_sweep`
    returns everything finished before it. A SOM fit uses the clustering
    window's own SOM there, started from the window's settings; without them,
    or when the helper cannot run, the work happens in the app.

    Args:
        helper (results.cluster.helper.Helper): The helper process.
        stop_event (threading.Event): Set by Stop.
        host_config (dict or None): The clustering window's settings, for SOM.
    """

    def __init__(self, helper, stop_event, host_config=None):
        self.helper = helper
        self.stop_event = stop_event
        self.host_config = host_config

    def _failed(self, exc):
        """Stop using a helper that failed; later work runs in the app."""
        _itk_log.warning("Sweep helper unavailable, running in the app instead: %s", exc)
        if self.helper is not None:
            self.helper.kill()
        self.helper = None

    def fit(self, algo, params, data, som_runner=None, capture=None):
        """Fit one pipeline, as :func:`run_algorithm` would.

        Args:
            capture (dict or None): Receives ``'som_quality'`` for a SOM fit.
        """
        som_here = algo == 'SOM' and (self.host_config is None or som_runner is None)
        if self.helper is not None and not som_here:
            try:
                return self.helper.sweep_fit(algo, params, data, self.stop_event,
                                             cfg=self.host_config if algo == 'SOM' else None,
                                             capture=capture)
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        return run_algorithm(algo, params, data, som_runner=som_runner, capture=capture)

    def reduce(self, method, matrix, params, random_state):
        """Reduce a matrix, as :func:`apply_reduction` would."""
        if self.helper is not None:
            try:
                out, _ = self.helper.reduce(method, matrix, params, self.stop_event,
                                            default_random_state=random_state)
                return out
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        return apply_reduction(method, matrix, params, default_random_state=random_state)

    def score(self, key, data, labels):
        """One validity index on the non-noise particles."""
        if self.helper is not None:
            try:
                return self.helper.metric(key, data, labels, self.stop_event, drop_noise=True)
            except fit_helper.HelperFailed as exc:
                self._failed(exc)
        mask = labels >= 0
        return CVI_FUNCS[key](data[mask], labels[mask])


def run_sweep(particle_data, elements, components, *,
              data_types, scalings, dim_reductions=None, dr_selections=None,
              algo_selections, internal_metrics, external_metrics,
              other_flags=None, filter_zeros=True,
              truth_presence_threshold=0.0,
              min_type_count=1, min_clusters=2, max_clusters=30,
              som_runner=None, progress_cb=None, cancel_event=None, runner=None):
    """Run the full pipeline grid and score every result against ground truth.

    Args:
        particle_data (list[dict]): Particle records.
        elements (list[str]): Active element columns.
        components (list[tuple]): Parsed component definitions.
        data_types / scalings (list[str]): Axis selections.
        dim_reductions (list[str] or None): Reduction names to run at their
            default parameters. Kept for callers written before reductions were
            parameterised.
        dr_selections (dict or None): ``{reduction: {param: [values]}}``. Each
            reduction contributes one preprocessing pipeline per parameter
            combination, so a five-value perplexity list means five separate
            t-SNE embeddings per (data type, scaling) pair.

            Composition targets on ``components`` are written as mass %, so
            stage-two ground-truth matching reads from the element-mass matrix,
            falling back to counts (signal %) when the dataset carries no mass
            calibration.
        algo_selections (dict): ``{algo: {param: [values]}}``.
        internal_metrics (list[str]): Internal index names to compute.
        external_metrics (list[str]): External (truth) index names to compute.
        other_flags (np.ndarray or None): Optional coincidence/outlier mask over
            the original particle rows.
        filter_zeros (bool): Drop all-zero rows.
        truth_presence_threshold (float): Fraction (0–1) of a particle's total
            signal an element must carry to count as present when matching a
            particle to its named component. See :func:`build_ground_truth`.
        min_type_count (int): Minimum particles sharing an elemental combination
            for that combination to be kept (1 disables it). Mirrors the host's
            "Min. particles per type" filter.
        min_clusters / max_clusters (int): Accept only partitions whose cluster
            count falls in this inclusive range.
        som_runner (callable or None): Optional SOM hook.
        progress_cb (callable or None): ``f(done, total, message)``.
        cancel_event (threading.Event or None): Set to abort early.
        runner (HelperRunner or None): Runs the fits, reductions and indices
            in a helper process so Stop ends the one in progress at once;
            None runs them here, between which Stop is checked.

    Returns:
        dict: ``{'results', 'truth', 'completed', 'total', 'cancelled',
            'failures', 'attempts', 'n_particles', 'n_features', 'seed'}`` and
            an optional ``'error'`` string. ``'failures'`` lists every
            configuration that produced no usable partition, each carrying a
            ``'reason'`` and the ``'params_str'`` identifying which fit it was,
            so a failure can be matched back to the grid cell it came from
            rather than only counted; ``'attempts'`` maps each algorithm to the
            number of fits attempted, so silent wipe-outs are recoverable via
            :func:`summarize_sweep_failures`.

            ``'n_particles'``, ``'n_features'`` and ``'seed'`` describe the run
            rather than any single fit, and exist so an exported sweep can be
            interpreted without the session that produced it. Dataset size is
            needed because a score compared across files is otherwise
            confounded: when the number of particles changes from one sweep to
            the next, a trend read as "harder with more classes" may equally be
            "harder with more points", and nothing in the per-fit rows
            distinguishes the two. The seed is recorded because every
            stochastic estimator here is constructed with a fixed
            ``random_state``, which makes the sweep reproducible — a fact that
            is invisible in the exported parameter strings and therefore worth
            stating explicitly.
    """
    pre = Preprocessor(particle_data, elements, filter_zeros=filter_zeros,
                       min_type_count=min_type_count)
    pre.runner = runner
    if pre.n_rows < 2:
        return {'results': [], 'truth': {}, 'completed': 0, 'total': 0,
                'cancelled': False, 'failures': [], 'attempts': {},
                'error': 'Insufficient data after filtering.'}

    kept_other = None
    if other_flags is not None:
        of = np.asarray(other_flags, dtype=bool)
        if len(of) == len(pre.keep_mask):
            kept_other = of[pre.keep_mask]
    try:
        comp_mat = pre.raw_matrix('Element Mass (fg)')
    except Exception:
        _itk_log.exception("Handled exception building composition matrix")
        comp_mat = None
    truth = build_ground_truth(pre.counts_matrix(), elements, components,
                               other_flags=kept_other,
                               presence_threshold=truth_presence_threshold,
                               composition_matrix=comp_mat)
    truth_labels = truth['labels']

    dr_map = normalize_dr_selections(dim_reductions, dr_selections)
    pre_combos = expand_pre_combos(data_types, scalings, dr_map)
    total = count_combinations(pre_combos, algo_selections)
    done = 0
    results = []
    failures = []
    attempts = {a: 0 for a in algo_selections}
    cancelled = False

    for (dt, sc, dr, dr_params) in pre_combos:
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        drstr = dr_params_str(dr, dr_params)
        tag = f"{dt} / {sc} / {dr}" + (f" [{drstr}]" if drstr else "")
        if progress_cb and dr != 'None':
            progress_cb(done, total, f"Reducing · {tag}")
        try:
            data = pre.matrix(dt, sc, dr, dr_params)
        except fit_helper.StopRequested:
            cancelled = True
            break
        except Exception:
            _itk_log.exception("Handled exception in run_sweep")
            for a, s in algo_selections.items():
                n_grid = len(build_param_grid(a, s))
                done += n_grid
                attempts[a] += n_grid
                for gp in build_param_grid(a, s):
                    failures.append({'algorithm': a, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': params_str(a, gp),
                                     'reason': 'error'})
            if progress_cb:
                progress_cb(done, total,
                            f"{tag} — reduction failed, skipped")
            continue

        for algo, sel in algo_selections.items():
            for params in build_param_grid(algo, sel):
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    break
                if metric_undefined(algo, params, data):
                    done += 1
                    attempts[algo] += 1
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': params_str(algo, params),
                                     'reason': 'metric_undefined'})
                    if progress_cb:
                        pstr = params_str(algo, params)
                        progress_cb(done, total,
                                    f"{algo} · {tag}"
                                    " — skipped (metric undefined)"
                                    + (f" · params: {pstr}" if pstr else ""))
                    continue
                t0 = time.perf_counter()
                captured = {}
                try:
                    if runner is not None:
                        labels = runner.fit(algo, params, data, som_runner=som_runner,
                                            capture=captured)
                    else:
                        labels = run_algorithm(algo, params, data, som_runner=som_runner,
                                               capture=captured)
                except fit_helper.StopRequested:
                    cancelled = True
                    break
                elapsed = time.perf_counter() - t0
                done += 1
                attempts[algo] += 1
                if progress_cb:
                    pstr = params_str(algo, params)
                    progress_cb(done, total,
                                f"{algo} · {tag}"
                                + (f" · params: {pstr}" if pstr else ""))
                if labels is None:
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': params_str(algo, params),
                                     'reason': 'no_labels'})
                    continue
                labels = np.asarray(labels)
                valid = labels[labels >= 0]
                n_clusters = int(len(np.unique(valid)))
                n_noise = int(np.sum(labels < 0))
                sizes = sorted((int(c) for c in np.unique(valid,
                                                          return_counts=True)[1]),
                               reverse=True)
                if n_clusters < min_clusters or n_clusters > max_clusters:
                    failures.append({'algorithm': algo, 'data_type': dt,
                                     'scaling': sc, 'dim_reduction': dr,
                                     'dr_params_str': drstr,
                                     'params_str': params_str(algo, params),
                                     'reason': 'out_of_range'})
                    continue

                row = {
                    'algorithm': algo,
                    'data_type': dt,
                    'scaling': sc,
                    'dim_reduction': dr,
                    'dr_params': dict(dr_params),
                    'dr_params_str': drstr,
                    'params': dict(params),
                    'params_str': params_str(algo, params),
                    'n_clusters': n_clusters,
                    'n_noise': n_noise,
                    'cluster_sizes': '|'.join(str(c) for c in sizes),
                    'largest_cluster_frac': (round(sizes[0] / len(labels), 4)
                                             if sizes else 0.0),
                    'runtime_s': round(elapsed, 4),
                }
                quality = captured.get('som_quality') if algo == 'SOM' else None
                if quality:
                    row['SOM QE'] = float(quality.get('qe', float('nan')))
                    row['SOM TE'] = float(quality.get('te', float('nan')))
                for m in external_metrics:
                    try:
                        row[m] = EXTERNAL_METRICS[m]['func'](truth_labels, labels)
                    except Exception:
                        _itk_log.exception("Handled exception in run_sweep")
                        row[m] = float('nan')
                for m in internal_metrics:
                    spec = METRIC_REGISTRY.get(m)
                    if not spec:
                        row[m] = float('nan')
                        continue
                    try:
                        mask = labels >= 0
                        if len(np.unique(labels[mask])) < 2:
                            row[m] = float('nan')
                        elif runner is not None:
                            row[m] = runner.score(spec['key'], data, labels)
                        else:
                            row[m] = CVI_FUNCS[spec['key']](data[mask], labels[mask])
                    except fit_helper.StopRequested:
                        cancelled = True
                        break
                    except Exception:
                        _itk_log.exception("Handled exception in run_sweep")
                        row[m] = float('nan')
                if cancelled:
                    break
                results.append(row)
            if cancelled:
                break
        if cancelled:
            break

    return {'results': results, 'truth': truth, 'completed': done,
            'total': total, 'cancelled': cancelled,
            'failures': failures, 'attempts': attempts,
            'n_particles': int(len(truth_labels)),
            'n_features': int(len(elements)),
            'truth_counts_str': '|'.join(
                f'{nm}:{truth["counts"][nm]}' for nm in truth['names']),
            'seed': SWEEP_SEED}
