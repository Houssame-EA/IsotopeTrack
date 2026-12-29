"""The clustering node of the results canvas."""

from __future__ import annotations

import logging

from PySide6.QtCore import Signal

from results.canvas.node import WorkflowNode, deep_copy_config
from results.cluster.best_k import K_RULE_USUAL, REPEATS
from results.cluster.metrics import DEFAULT_METRICS
from results.cluster.output import TWO_MOST_COMMON, USUAL
from results.cluster.params import (
    SOM_INIT_LINEAR,
    SOM_LEGACY,
    SOM_SIZE_AUTO,
    SOM_TRAIN_BATCH,
)
from utils.unit import units

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.node')


class ClusteringPlotNode(WorkflowNode):
    """The particles sorted into clusters, which other nodes can use as samples."""

    output_changed = Signal()
    """Emitted when the clusters sent to connected nodes change."""

    DEFAULT_CONFIG = {
        'data_type_display': 'Counts',
        'scaling': 'CLR',
        'output_algorithm': '',
        'output_names': USUAL,
        'output_unclassified': True,
        'dim_reduction': 'None',
        'dim_reduction_params': {},
        'filter_zeros': True,
        'min_particle_type_count': 5,
        'bootstrap_n': REPEATS,
        'bootstrap_seed': 42,
        'selected_algorithm': 'K-Means',
        'enabled_algorithms': ['K-Means'],
        'kmeans_n_init': 10,
        'kmeans_max_iter': 300,
        'hier_linkage': 'ward',
        'hier_metric': 'euclidean',
        'dbscan_eps': 0.5,
        'dbscan_min_samples': 5,
        'dbscan_metric': 'euclidean',
        'hdbscan_min_cluster_size': 5,
        'hdbscan_min_samples': 5,
        'hdbscan_metric': 'euclidean',
        'spectral_n_neighbors': 10,
        'spectral_affinity': 'rbf',
        'mbkm_n_init': 3,
        'mbkm_batch_size': 1024,
        'mbkm_max_iter': 100,
        'birch_threshold': 0.5,
        'birch_branching_factor': 50,
        'meanshift_auto_bw': True,
        'meanshift_bandwidth': 1.0,
        'meanshift_min_bin_freq': 1,
        'optics_min_samples': 5,
        'optics_metric': 'euclidean',
        'optics_cluster_method': 'xi',
        'gmm_covariance_type': 'full',
        'som_size': SOM_SIZE_AUTO,
        'som_init': SOM_INIT_LINEAR,
        'som_training': SOM_TRAIN_BATCH,
        'som_rounds': 20,
        'som_rows': 10,
        'som_cols': 10,
        'som_sigma': 1.0,
        'som_lr': 0.5,
        'som_n_iter': 2000,
        'som_final_algo': 'Hierarchical (Ward)',
        'y_axis_unit': 'count',
        'min_clusters': 2,
        'max_clusters': 20,
        'auto_select_k': True,
        'enabled_metrics': list(DEFAULT_METRICS),
        'k_rule': K_RULE_USUAL,
        'font_family': 'Times New Roman',
        'font_size': 12,
        'font_bold': False,
        'font_italic': False,
        'font_color': '#000000',
        'label_mode': 'Symbol',
        'overview_view':            'Strips',
        'overview_colormap':        'YlOrRd',
        'overview_show_values':     True,
        'display_min_pct':             1.0,
        'display_max_isotopes':        4,
        'overview_group_by_dominant':  True,
        'overview_selected_elements': [],
        'overview_panel_metric':       'Detections',
        'overview_show_sample_strip':  True,
        'overview_label_mode':         'Symbol',
    }

    def __init__(self, parent_window=None):
        super().__init__("Clustering Analysis", "clustering_plot", has_input=True, has_output=True)
        self.parent_window = parent_window
        self.position = None
        self.config = deep_copy_config(self.DEFAULT_CONFIG)
        self.input_data = None

    def upgrade_restored_config(self):
        """Keep a project saved before Auto map size and Linear start as it was.

        Such a project has no ``som_size`` or ``som_init``; it is given the
        Manual size and Random start it was fitted with, in the node settings
        and in a saved sweep set-up, so its maps come out exactly as before.
        New nodes start from :attr:`DEFAULT_CONFIG`, which picks Auto and
        Linear. A project from before the names could be chosen keeps the two
        most common elements in them, because other nodes may use the names.
        """
        cfg = self.config if isinstance(self.config, dict) else None
        if cfg is not None:
            for key, value in SOM_LEGACY.items():
                cfg.setdefault(key, value)
            cfg.setdefault('output_names', TWO_MOST_COMMON)
        state = getattr(self, '_cluster_test_state', None)
        som = ((state or {}).get('algos') or {}).get('SOM') if isinstance(state, dict) else None
        if isinstance(som, dict) and isinstance(som.get('params'), dict):
            for key, value in SOM_LEGACY.items():
                som['params'].setdefault(key, [value])

    def process_data(self, input_data):
        """Take the particles that reach the node, in the chosen units."""
        if not input_data:
            return
        input_data = units.convert_input(input_data)
        self.input_data = input_data
        self.configuration_changed.emit()

    def get_output_data(self):
        """The particles with each cluster as a sample (see :mod:`results.cluster.output`).

        ``None`` until a clustering has been run on the current input.
        """
        from results.cluster.output import cluster_output
        try:
            return cluster_output(self.input_data, getattr(self, 'saved_cluster_state', None),
                                  self.config)
        except Exception:
            _itk_log.exception("Handled exception in ClusteringPlotNode.get_output_data")
            return None
