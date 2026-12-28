"""The clustering as a paragraph for the methods section of an article."""

from __future__ import annotations

from results.cluster import safe_switch
from results.cluster.best_k import K_RULE_ELBOW, K_RULE_USUAL
from results.cluster.options import DENSITY_BASED_ALGOS, as_flag
from results.cluster.params import SOM_INIT_LINEAR, SOM_SIZE_AUTO, SOM_TRAIN_BATCH
from results.cluster.prep import (
    KEEP_ALL,
    dr_defaults,
    dr_params_str,
    reduction_components,
)


def _algo_params_str(cfg, algo):
    """Return a human-readable parameter summary for one algorithm.

    Args:
        cfg (dict): Node configuration dictionary.
        algo (str): Algorithm display name (e.g. ``'K-Means'``).

    Returns:
        str: Comma-separated ``name = value`` pairs for the parameters the
            selected algorithm actually uses, or an empty string when the
            algorithm has no exposed parameters.
    """
    g = cfg.get
    parts = {
        'K-Means': [
            ('n_init', g('kmeans_n_init', 10)),
            ('max_iter', g('kmeans_max_iter', 300)),
            ('tol', g('kmeans_tol', 0.0001)),
            ('algorithm', g('kmeans_algorithm', 'lloyd')),
        ],
        'Mini-Batch K-Means': [
            ('n_init', g('mbkm_n_init', 3)),
            ('batch_size', g('mbkm_batch_size', 1024)),
            ('max_iter', g('mbkm_max_iter', 100)),
            ('max_no_improvement', g('mbkm_max_no_improvement', 10)),
            ('reassignment_ratio', g('mbkm_reassignment_ratio', 0.01)),
        ],
        'Hierarchical': [
            ('linkage', g('hier_linkage', 'ward')),
            ('metric', g('hier_metric', 'euclidean')),
        ],
        'DBSCAN': [
            ('eps', g('dbscan_eps', 0.5)),
            ('min_samples', g('dbscan_min_samples', 5)),
            ('metric', g('dbscan_metric', 'euclidean')),
            ('algorithm', g('dbscan_algorithm', 'auto')),
            ('leaf_size', g('dbscan_leaf_size', 30)),
        ],
        'HDBSCAN': [
            ('min_cluster_size', g('hdbscan_min_cluster_size', 5)),
            ('min_samples', g('hdbscan_min_samples', 5)),
            ('metric', g('hdbscan_metric', 'euclidean')),
            ('cluster_selection_method',
             g('hdbscan_cluster_selection_method', 'eom')),
            ('cluster_selection_epsilon',
             g('hdbscan_cluster_selection_epsilon', 0.0)),
            ('alpha', g('hdbscan_alpha', 1.0)),
            ('max_cluster_size',
             g('hdbscan_max_cluster_size', 0) or 'none'),
            ('allow_single_cluster',
             as_flag(g('hdbscan_allow_single_cluster'), False)),
        ],
        'OPTICS': [
            ('min_samples', g('optics_min_samples', 5)),
            ('metric', g('optics_metric', 'euclidean')),
            ('cluster_method', g('optics_cluster_method', 'xi')),
            ('xi', g('optics_xi', 0.05)),
            ('max_eps', g('optics_max_eps', 0.0) or 'inf'),
            ('min_cluster_size', g('optics_min_cluster_size', 0) or 'auto'),
            ('predecessor_correction',
             as_flag(g('optics_predecessor_correction'), True)),
        ],
        'Mean Shift': [
            ('bandwidth', 'estimated' if g('meanshift_auto_bw', True)
             else g('meanshift_bandwidth', 1.0)),
            ('min_bin_freq', g('meanshift_min_bin_freq', 1)),
            ('max_iter', g('meanshift_max_iter', 300)),
            ('cluster_all', as_flag(g('meanshift_cluster_all'), True)),
        ],
        'Spectral': [
            ('affinity', g('spectral_affinity', 'rbf')),
            ('n_neighbors', g('spectral_n_neighbors', 10)),
            ('gamma', g('spectral_gamma', 1.0)),
            ('n_init', g('spectral_n_init', 10)),
            ('assign_labels', g('spectral_assign_labels', 'kmeans')),
        ],
        'GMM': [
            ('covariance_type', g('gmm_covariance_type', 'full')),
            ('n_init', g('gmm_n_init', 1)),
            ('init_params', g('gmm_init_params', 'kmeans')),
            ('tol', g('gmm_tol', 0.001)),
            ('reg_covar', g('gmm_reg_covar', 0.000001)),
        ],
        'Birch': [
            ('threshold', g('birch_threshold', 0.5)),
            ('branching_factor', g('birch_branching_factor', 50)),
        ],
        'SOM': [
            ('grid', 'auto (5·√n neurons)'
             if str(g('som_size', SOM_SIZE_AUTO)).startswith('Auto')
             else f"{g('som_rows', 10)} x {g('som_cols', 10)}"),
            ('init', 'linear (PC1 × PC2)'
             if str(g('som_init', SOM_INIT_LINEAR)).startswith('Linear')
             else 'random'),
            *([('training', 'batch'), ('rounds', g('som_rounds', 20)),
               ('sigma', 'map size / 4 to 1')]
              if str(g('som_training', SOM_TRAIN_BATCH)).startswith('Batch')
              else [('training', 'sequential'), ('sigma', g('som_sigma', 1.0)),
                    ('learning_rate', g('som_lr', 0.5)),
                    ('n_iter', g('som_n_iter', 2000))]),
            ('neuron_clustering', g('som_final_algo', 'Hierarchical (Ward)')),
        ],
    }.get(algo, [])
    return ', '.join(f'{k} = {v}' for k, v in parts)


def build_methods_paragraph(cfg, optimal_k=None, algorithm=None,
                            n_particles=None, n_elements=None, sampled=None):
    """Generate a publication-ready methods paragraph from the node settings.

    Describes the full pipeline — data type, particle filtering, compositional
    scaling, dimensionality reduction, clustering algorithm with its parameters
    and the K-selection procedure — in plain prose with a reference list, so the
    exact analysis can be pasted into a manuscript's methods section.

    Args:
        cfg (dict): Node configuration dictionary.
        optimal_k (int or None): Selected number of clusters, when available.
        algorithm (str or None): Algorithm actually used; falls back to the
            configured ``selected_algorithm``.
        n_particles (int or None): Number of particles in the analysed matrix.
        n_elements (int or None): Number of element channels in the matrix.
        sampled (dict or None): The memory-guard entry when the algorithm ran
            on a sample (see :mod:`results.cluster.safe_switch`).

    Returns:
        str: Methods paragraph followed by a ``References:`` list.
    """
    g = cfg.get
    algo = algorithm or g('selected_algorithm', 'K-Means')
    refs = []

    size = ''
    if n_particles is not None and n_elements is not None:
        size = f' ({n_particles} particles x {n_elements} element channels)'
    lines = [
        f"Single-particle multi-element data{size} were clustered on the "
        f"'{g('data_type_display', 'Counts')}' data type."
    ]
    if g('filter_zeros', True):
        lines.append("Particles with no signal in any selected element "
                     "channel were removed.")
    min_count = g('min_particle_type_count', 0)
    if min_count and min_count > 1:
        lines.append(f"Particle types (unique element combinations) occurring "
                     f"fewer than {min_count} times were removed.")

    scaling = g('scaling', 'None')
    if scaling == 'CLR':
        lines.append("Compositions were transformed with the centred "
                     "log-ratio (CLR; Aitchison, 1986), flooring zeros at "
                     "1e-10 before taking logarithms.")
        refs.append("Aitchison, J. (1986). The Statistical Analysis of "
                    "Compositional Data. Chapman & Hall.")
    elif scaling == 'ILR':
        lines.append("Compositions were transformed with the isometric "
                     "log-ratio (ILR; Egozcue et al., 2003), flooring zeros "
                     "at 1e-10 before taking logarithms.")
        refs.append("Egozcue, J. J., Pawlowsky-Glahn, V., Mateu-Figueras, G. "
                    "& Barcelo-Vidal, C. (2003). Isometric logratio "
                    "transformations for compositional data analysis. "
                    "Mathematical Geology, 35(3), 279-300.")
    elif scaling == 'Robust Z-score':
        lines.append("Each element channel was scaled with a robust z-score "
                     "(median centring, 1.4826 x MAD; Rousseeuw & Croux, "
                     "1993).")
        refs.append("Rousseeuw, P. J. & Croux, C. (1993). Alternatives to "
                    "the median absolute deviation. Journal of the American "
                    "Statistical Association, 88(424), 1273-1283.")
    else:
        lines.append("No feature scaling was applied.")

    dr = g('dim_reduction', 'None')
    nc = reduction_components(dr, n_elements) if n_elements else None
    nc_txt = f"{nc}" if nc else "the full set of"
    dr_params = g('dim_reduction_params') or {}
    dr_txt = dr_params_str(dr, {**dr_defaults(dr), **dr_params})
    settings = f" ({dr_txt})" if dr_txt else ""
    kept_all = str(dr_params.get('n_components', KEEP_ALL)) == KEEP_ALL
    if dr == 'PCA' and kept_all:
        lines.append("The scaled matrix was rotated onto its full set of "
                     "principal components (PCA). Retaining every component "
                     "makes the transform an orthonormal rotation, so "
                     "inter-particle distances — and therefore the clustering "
                     "— are identical to those of the scaled element matrix, "
                     "while the figures can be drawn against the leading "
                     f"components{settings}.")
    elif dr == 'PCA':
        lines.append("The scaled matrix was projected onto a reduced set of "
                     "principal components (PCA)"
                     f"{settings}. Discarding components changes "
                     "inter-particle distances, so the clustering is not "
                     "equivalent to clustering the scaled element matrix.")
    elif dr == 't-SNE':
        lines.append(f"The scaled matrix was embedded into {nc_txt} "
                     f"dimensions with t-SNE (van der Maaten & Hinton, 2008)"
                     f"{settings}.")
        refs.append("van der Maaten, L. & Hinton, G. (2008). Visualizing "
                    "data using t-SNE. Journal of Machine Learning Research, "
                    "9, 2579-2605.")
    elif dr == 'UMAP':
        lines.append(f"The scaled matrix was embedded into {nc_txt} dimensions "
                     f"with UMAP (McInnes et al., 2018){settings}.")
        refs.append("McInnes, L., Healy, J. & Melville, J. (2018). UMAP: "
                    "Uniform Manifold Approximation and Projection for "
                    "dimension reduction. arXiv:1802.03426.")

    params = _algo_params_str(cfg, algo)
    k_txt = f" with k = {optimal_k}" if optimal_k else ""
    if params:
        lines.append(f"Particles were clustered with {algo}{k_txt} "
                     f"({params}).")
    else:
        lines.append(f"Particles were clustered with {algo}{k_txt}.")
    if sampled:
        lines.append(safe_switch.methods_sentence(sampled))

    if algo not in DENSITY_BASED_ALGOS:
        metrics = g('enabled_metrics') or []
        metric_txt = (', '.join(metrics) if metrics
                      else 'the enabled internal validity indices')
        if g('k_rule', K_RULE_USUAL) == K_RULE_ELBOW:
            rule_txt = ("each index proposed the k at the elbow of its curve "
                        "(Kneedle; Satopää et al., 2011)")
            refs.append("Satopää, V., Albrecht, J., Irwin, D. & Raghavan, B. "
                        "(2011). Finding a \"Kneedle\" in a haystack: detecting "
                        "knee points in system behavior. 31st International "
                        "Conference on Distributed Computing Systems Workshops, "
                        "166-171.")
        else:
            rule_txt = ("each index proposed the k at its best value, or at the "
                        "elbow of its curve for Calinski-Harabasz")
        lines.append(f"The number of clusters was evaluated over "
                     f"k = {g('min_clusters', 2)}-{g('max_clusters', 10)} "
                     f"using {metric_txt}; {rule_txt}, and the k proposed most "
                     f"often across algorithms was kept for each index.")
        bs_n = g('bootstrap_n', 0)
        if bs_n:
            lines.append(f"Stability of the selected k was assessed with "
                         f"{bs_n} bootstrap resamples "
                         f"(seed = {g('bootstrap_seed', 42)}).")

    if algo == 'SOM':
        lines.append("The self-organising map was trained with the "
                     "application's built-in implementation and its neurons "
                     "were subsequently grouped as configured.")
        refs.append("Kohonen, T. (1990). The self-organizing map. "
                    "Proceedings of the IEEE, 78(9), 1464-1480.")
    else:
        lines.append("Clustering algorithms were run with scikit-learn "
                     "(Pedregosa et al., 2011).")
        refs.append("Pedregosa, F. et al. (2011). Scikit-learn: Machine "
                    "learning in Python. Journal of Machine Learning "
                    "Research, 12, 2825-2830.")

    text = ' '.join(lines)
    if refs:
        text += '\n\nReferences:\n' + '\n'.join(f'- {r}' for r in refs)
    return text
