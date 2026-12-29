"""Keeping the results with the project, sending them on and exporting them."""

from __future__ import annotations

import logging

import numpy as np
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from results.cluster.methods_text import build_methods_paragraph
from results.cluster.names import cluster_label_short
from results.cluster.output import tree_info
from widget.windows import release_window

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.results')


class ResultsPart:
    """The results: saved with the node, sent to the next node, exported."""

    def _persist_results_to_node(self, sel_k=None, new_fit=False):
        """Store the full clustering state on the workflow node so it is
        saved with the project and restored when the dialog is reopened,
        without re-running the analysis.

        The map and tree sent on with the clusters are read from this run's
        own reduction and hierarchical fit (see
        :mod:`results.cluster.output`), and kept as they are when a later
        bootstrap saves the state again without a new clustering.

        Args:
            sel_k (int): K used for the final clustering; the one before stays when it is not given.
            new_fit (bool): Whether the clusters were just found, so that their tree is read from the fit.
        """
        self._shown_number = sel_k if sel_k is not None else self._shown_number
        if new_fit:
            self._tree_info = tree_info((self.fitter.fitted.get('Hierarchical')
                                         if 'Hierarchical' in (self.final_results or {}) else None),
                                        self.node.config.get('hier_linkage', 'ward'))
        try:
            self.node.saved_cluster_state = {
                'final_results': self.final_results,
                'characterisation': self.characterisation,
                'eval_results': self.eval_results,
                'optimal_k': self.optimal_k,
                'optimal_algo': self.optimal_algo,
                'optimal_per_metric': self.optimal_per_metric,
                'optimal_algo_per_metric': self.optimal_algo_per_metric,
                'selected_metric': self.selected_metric,
                'bootstrap_results': self.bootstrap_results,
                'bootstrap_stability': self.bootstrap_stability,
                'cluster_stability': self.cluster_stability,
                'per_sample_eval': self.per_sample_eval,
                'per_sample_optk': self.per_sample_optk,
                'data_matrix': self.fitter.matrix,
                'raw_matrix': self.fitter.raw,
                'elements_cache': self._elements_cache,
                'elements_filtered': self.fitter.kept_elements,
                'particle_samples': self.fitter.samples,
                'particle_indices': self.fitter.rows,
                'som_obj': self.fitter.som,
                'som_neuron_labels': self.fitter.som_labels,
                'sel_k': self._shown_number,
                'given_names': self.given_names,
                'reduction': getattr(self.fitter, 'reduction', None),
                'tree': getattr(self, '_tree_info', None),
            }
        except Exception:
            _itk_log.exception("Handled exception in _persist_results_to_node")
            return
        self._send_on()

    def _restore_saved_results(self):
        """Restore a previously saved clustering state from the workflow
        node and redraw the result figures, so reopening the dialog or
        loading a project shows the clustering without re-running it.
        """
        st = getattr(self.node, 'saved_cluster_state', None)
        if not st or not st.get('final_results'):
            return
        try:
            self.final_results = st.get('final_results', {})
            self.characterisation = st.get('characterisation', {})
            self.eval_results = st.get('eval_results', {})
            self.optimal_k = st.get('optimal_k')
            self.optimal_algo = st.get('optimal_algo')
            self.optimal_per_metric = st.get('optimal_per_metric', {})
            self.optimal_algo_per_metric = st.get('optimal_algo_per_metric', {})
            self.selected_metric = st.get('selected_metric')
            self.bootstrap_results = st.get('bootstrap_results', {})
            self.bootstrap_stability = st.get('bootstrap_stability', {})
            self.cluster_stability = st.get('cluster_stability', {})
            self.per_sample_eval = st.get('per_sample_eval', {})
            self.per_sample_optk = st.get('per_sample_optk', {})
            self.fitter.matrix = st.get('data_matrix')
            self.fitter.raw = st.get('raw_matrix')
            self._elements_cache = st.get('elements_cache', [])
            self.fitter.kept_elements = st.get('elements_filtered', [])
            self.fitter.samples = st.get('particle_samples')
            self.fitter.rows = st.get('particle_indices')
            self.fitter.som = st.get('som_obj')
            self.fitter.som_labels = st.get('som_neuron_labels')
            self.fitter.reduction = st.get('reduction')
            self._tree_info = st.get('tree')
            self.given_names = {name: {int(cluster): text for cluster, text in names.items()}
                                for name, names in (st.get('given_names') or {}).items()}
            self._shown_number = st.get('sel_k')

            data = self.fitter.matrix
            if data is None:
                return

            if self.eval_results:
                try:
                    self._refresh_eval_plot()
                except Exception:
                    _itk_log.exception("Handled exception in _restore_saved_results")

            self.ov_algo.blockSignals(True)
            self.ov_algo.clear()
            for a in self.characterisation:
                self.ov_algo.addItem(a)
            chosen = self.node.config.get('output_algorithm', '')
            if chosen in self.characterisation:
                self.ov_algo.setCurrentText(chosen)
            elif self.optimal_algo and self.optimal_algo in self.characterisation:
                self.ov_algo.setCurrentText(self.optimal_algo)
            self.ov_algo.blockSignals(False)
            self._draw_overview()
            if self.eval_results:
                self._show_why()

            self.export_btn.setEnabled(True)
            self.methods_btn.setEnabled(True)
            self.stab_btn.setEnabled(True)
            sel_k = st.get('sel_k')
            self.status.setText(
                f"Restored clustering results — K={sel_k}" if sel_k
                else "Restored clustering results")

        except Exception:
            _itk_log.exception("Handled exception in _restore_saved_results")
            self.status.setText("Could not restore saved clustering results")

    def _send_on(self):
        """Record the algorithm shown as the one sent on, and tell connected nodes."""
        algo = self.ov_algo.currentText() if hasattr(self, 'ov_algo') else ''
        if algo:
            self.node.config['output_algorithm'] = algo
        try:
            self.node.output_changed.emit()
        except Exception:
            _itk_log.exception("Handled exception in _send_on")

    def _on_output_unclassified_changed(self, checked):
        """Send the unclassified particles on, or leave them out."""
        self.node.config['output_unclassified'] = bool(checked)
        self._send_on()

    def _on_output_names_changed(self, _index=None):
        """Rename the clusters sent on."""
        self.node.config['output_names'] = self.ov_names.currentData()
        self._send_on()

    def _export_results(self):
        """Export the clustering results to a workbook or a JSON file.

        Excel is the default because the results are table-shaped — the
        characterisation is what goes into a paper, and a workbook opens
        without tooling. JSON stays available for an exact round-trip, since a
        workbook flattens the nesting and rounds for display.
        """

        path, selected = QFileDialog.getSaveFileName(
            self, "Export Results", "clustering_analysis.xlsx",
            "Excel workbook (*.xlsx);;JSON (*.json);;All Files (*)")
        if not path:
            return
        wants_json = path.lower().endswith('.json') or 'JSON' in (selected or '')
        if not wants_json:
            if not path.lower().endswith('.xlsx'):
                path += '.xlsx'
            self._export_results_xlsx(path)
            return
        if not path.lower().endswith('.json'):
            path += '.json'
        self._export_results_json(path)

    def _export_results_xlsx(self, path):
        """Write the results as a multi-sheet Excel workbook.

        Args:
            path (str): Destination ``.xlsx`` path.
        """
        try:
            try:
                from results.cluster.export_workbook import export_workbook
            except ImportError:
                from .export_workbook import export_workbook
            sheets = export_workbook(self, path)
            QMessageBox.information(
                self, "Success",
                "Exported to: %s\n\nSheets: %s" % (path, ', '.join(sheets)))
        except ImportError:
            _itk_log.exception("openpyxl unavailable for the workbook export")
            QMessageBox.critical(
                self, "Error",
                "Excel export needs the openpyxl package.\n"
                "Choose JSON in the file dialog instead.")
        except Exception as e:
            _itk_log.exception("workbook export failed")
            QMessageBox.critical(self, "Error", f"Export failed: {e}")

    def _export_results_json(self, path):
        """Write the results as a single nested JSON document.

        Args:
            path (str): Destination ``.json`` path.
        """
        import json

        try:
            export = {
                'configuration': self.node.config,
                'optimal_k': self.optimal_k,
                'optimal_algorithm': self.optimal_algo,
                'evaluation_results': self.eval_results,
                'cluster_characterisation': {},
            }
            gmm_fr = self.final_results.get('Gaussian Mixture', {})
            if gmm_fr.get('proba') is not None:
                mp = np.asarray(gmm_fr['max_proba'])
                export['gmm_soft_membership'] = {
                    'ambiguous_threshold': self.node.config.get(
                        'gmm_ambiguous_threshold', 0.7),
                    'ambiguous_count': gmm_fr.get('ambiguous'),
                    'mean_max_probability': float(mp.mean()),
                    'max_probability_per_particle': [
                        round(float(v), 4) for v in mp],
                    'membership_probabilities': np.round(
                        np.asarray(gmm_fr['proba']), 4).tolist(),
                }
            if self.cluster_stability:
                cs = self.cluster_stability
                ps = np.asarray(cs.get('particle_stability', []))
                export['assignment_stability'] = {
                    'algorithm': cs.get('algo'),
                    'n_bootstrap': cs.get('n_boot'),
                    'cluster_jaccard': {
                        str(c): round(float(v), 4)
                        for c, v in (cs.get('cluster_jaccard') or {}).items()},
                    'mean_particle_stability': (
                        float(ps.mean()) if ps.size else None),
                    'particle_stability': [
                        round(float(v), 4) for v in ps],
                }
            for algo, clusters in self.characterisation.items():
                export['cluster_characterisation'][algo] = {}
                for cid, cd in clusters.items():
                    entry = {
                        'cluster_label': cluster_label_short(cid),
                        'cluster_type': cd['cluster_type'],
                        'particle_count': cd['particle_count'],
                        'dominant_elements': cd['dominant_elements'],
                    }
                    if cd.get('sample_breakdown'):
                        entry['sample_breakdown'] = cd['sample_breakdown']
                    export['cluster_characterisation'][algo][str(cid)] = entry
            with open(path, 'w') as f:
                json.dump(export, f, indent=2, default=str)
            QMessageBox.information(self, "Success", f"Exported to: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Export failed: {e}")

    def _export_methods(self):
        """Preview and export an auto-generated methods paragraph.

        Builds a publication-ready description of the current preprocessing,
        algorithm and K-selection settings via
        :func:`build_methods_paragraph`, previews it in a dialog, and offers
        to copy it to the clipboard or save it as a text file together with a
        sibling settings JSON for exact reproducibility.
        """
        import json
        import os

        from PySide6.QtWidgets import QPlainTextEdit

        data = self.fitter.matrix
        elements = getattr(self.fitter, 'kept_elements', None) or []
        algo = (self.optimal_algo
                or self.node.config.get('selected_algorithm'))
        text = build_methods_paragraph(
            self.node.config,
            optimal_k=self.optimal_k,
            algorithm=algo,
            n_particles=data.shape[0] if data is not None else None,
            n_elements=len(elements) or None,
            sampled=((self.final_results or {}).get(algo) or {}).get('sampled'),
        )

        dlg = QDialog(self)
        dlg.setWindowTitle("Methods Export")
        dlg.resize(680, 480)
        lay = QVBoxLayout(dlg)
        edit = QPlainTextEdit(text)
        edit.setReadOnly(True)
        lay.addWidget(edit)

        row = QHBoxLayout()
        copy_btn = QPushButton("Copy")
        save_btn = QPushButton("Save…")
        close_btn = QPushButton("Close")
        row.addStretch()
        row.addWidget(copy_btn)
        row.addWidget(save_btn)
        row.addWidget(close_btn)
        lay.addLayout(row)

        def _copy():
            """Copy the methods text to the system clipboard."""
            QApplication.clipboard().setText(edit.toPlainText())
            self.status.setText("Methods paragraph copied to clipboard")

        def _save():
            """Save the methods text and a sibling settings JSON."""
            path, _ = QFileDialog.getSaveFileName(
                dlg, "Save Methods", "clustering_methods.txt",
                "Text (*.txt);;All Files (*)")
            if not path:
                return
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(edit.toPlainText())
                json_path = os.path.splitext(path)[0] + '_settings.json'
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(self.node.config, f, indent=2, default=str)
                QMessageBox.information(
                    dlg, "Success",
                    f"Saved:\n{path}\n{json_path}")
            except Exception as e:
                QMessageBox.critical(dlg, "Error", f"Save failed: {e}")

        copy_btn.clicked.connect(_copy)
        save_btn.clicked.connect(_save)
        close_btn.clicked.connect(dlg.accept)
        dlg.exec()
        release_window(dlg)
