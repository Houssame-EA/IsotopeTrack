"""① Evaluation summary: K rules, the "Metrics suggest" card, heatmap and charts."""
import types

import numpy as np
import pytest
from matplotlib.figure import Figure

from results.cluster import dialog as D


K = list(range(2, 11))


def _curves():
    sil = [0.48, 0.49, 0.43, 0.44, 0.39, 0.37, 0.36, 0.30, 0.28]
    ch = [2770, 3450, 3650, 4000, 3520, 3150, 2860, 2640, 2490]
    db = [0.97, 0.77, 0.87, 0.82, 1.01, 0.99, 1.06, 1.27, 1.26]
    return sil, ch, db


def _eval_results(algos=('K-Means', 'Hierarchical')):
    sil, ch, db = _curves()
    out = {}
    for i, a in enumerate(algos):
        shift = 0.01 * i
        out[a] = {'k_values': list(K),
                  'silhouette_scores': [v - shift for v in sil],
                  'calinski_harabasz_scores': list(ch),
                  'davies_bouldin_scores': [v + shift for v in db]}
    return out


def test_kneedle_ignores_which_way_is_better():
    k = list(range(2, 13))
    rising = [1 - np.exp(-(x - 2) / 1.5) for x in k]
    assert D._kneedle_k(k, rising) == D._kneedle_k(k, [-v for v in rising])
    assert D._kneedle_k([2, 3], [1, 2]) == 2


def test_usual_rule_follows_the_registry_and_elbow_overrides_it():
    sil, ch, db = _curves()
    assert D._metric_pick_k(K, sil, 'Silhouette') == 3
    assert D._metric_pick_k(K, db, 'Davies-Bouldin') == 3
    assert D._metric_pick_k(K, ch, 'Calinski-Harabasz') == D._kneedle_k(K, ch)
    assert D._metric_pick_k(K, sil, 'Silhouette', k_rule=D.K_RULE_ELBOW) == D._kneedle_k(K, sil)
    assert D._metric_pick_k(K, db, 'Davies-Bouldin', k_rule=D.K_RULE_ELBOW) == D._kneedle_k(K, db)
    assert D._rule_words('Silhouette') == 'highest'
    assert D._rule_words('Davies-Bouldin') == 'lowest'
    assert D._rule_words('Calinski-Harabasz') == 'elbow'
    assert D._rule_words('Silhouette', D.K_RULE_ELBOW) == 'elbow'


def test_vote_uses_the_chosen_rule():
    ev = _eval_results()
    usual, _ = D._vote_optimal_per_metric(ev, D._kneedle_k, D.DEFAULT_METRICS)
    elbow, _ = D._vote_optimal_per_metric(ev, D._kneedle_k, D.DEFAULT_METRICS,
                                          k_rule=D.K_RULE_ELBOW)
    sil, ch, db = _curves()
    assert usual['Silhouette'] == 3 and usual['Davies-Bouldin'] == 3
    assert elbow['Silhouette'] == D._kneedle_k(K, sil)
    assert elbow['Calinski-Harabasz'] == usual['Calinski-Harabasz']


def test_candidate_k_text():
    assert D._k_text([5, 5, 5]) == '5'
    assert D._k_text([4, 5]) == '4 or 5'
    assert D._k_text([2, 3, 5]) == '2, 3 or 5'
    assert D._k_text([3, 4, 8, 9]) == '3–9'
    assert D._k_text([]) == '—'


def test_scaled_better_up_puts_the_best_value_at_one():
    sil, ch, db = _curves()
    s = D._scaled_better_up(db, 'Davies-Bouldin')
    assert s[int(np.argmin(db))] == 1.0 and s[int(np.argmax(db))] == 0.0
    assert np.all(D._scaled_better_up([1, 1, 1], 'Silhouette') == 0.5)
    assert np.isnan(D._scaled_better_up([1, np.nan, 2], 'Silhouette')[1])


def test_compact_number():
    assert D._compact_number(6072) == '6,072'
    assert D._compact_number(15_300_000) == '15.3M'
    assert D._compact_number(42_000) == '42k'
    assert D._compact_number(0.4812) == '0.481'


def _texts(fig):
    return [t.get_text() for ax in fig.axes for t in ax.texts] + \
           [ax.get_title(loc='left') for ax in fig.axes]


def test_all_algorithms_view_draws_card_heatmap_and_one_chart_per_metric():
    ev = _eval_results()
    picks, _ = D._vote_optimal_per_metric(ev, D._kneedle_k, D.DEFAULT_METRICS)
    fig = Figure(figsize=(12, 8))
    cfg = {'enabled_metrics': list(D.DEFAULT_METRICS)}
    D._draw_evaluation(fig, ev, cfg, 3, 'All Algorithms',
                       optimal_per_metric=picks, selected_metric='Silhouette')
    texts = _texts(fig)
    assert any(t.startswith('K = ') for t in texts)
    assert any('② Cluster uses K = 3' in t for t in texts)
    assert any(t.startswith('Every algorithm and metric') for t in texts)
    images = [im for ax in fig.axes for im in ax.images]
    assert len(images) == 2
    assert images[0].get_array().shape == (6, len(K))
    assert all(getattr(im, '_eval_k_values', None) == K for im in images)
    assert any(t.startswith('Silhouette ↑') for t in texts)
    assert any(t.startswith('Davies-B. ↓') for t in texts)


def test_single_algorithm_view_scales_every_metric_on_one_chart():
    ev = _eval_results(('K-Means',))
    fig = Figure(figsize=(12, 8))
    D._draw_evaluation(fig, ev, {'enabled_metrics': list(D.DEFAULT_METRICS)}, 3, 'K-Means',
                       optimal_per_metric={'Silhouette': 3})
    texts = _texts(fig)
    assert any(t == 'Metrics suggest for K-Means' for t in texts)
    assert not [im for ax in fig.axes for im in ax.images]
    chart = next(ax for ax in fig.axes if ax.get_title(loc='left').startswith('K-Means'))
    labels = [l.get_label() for l in chart.get_lines() if not l.get_label().startswith('_')]
    assert labels == list(D.DEFAULT_METRICS)


def test_disagreement_and_bootstrap_hints():
    ev = _eval_results()
    fig = Figure(figsize=(12, 8))
    cfg = {'enabled_metrics': list(D.DEFAULT_METRICS)}
    D._draw_evaluation(fig, ev, cfg, 3, 'All Algorithms',
                       optimal_per_metric={'Silhouette': 3, 'Calinski-Harabasz': 5,
                                           'Davies-Bouldin': 3},
                       selected_metric='Silhouette')
    texts = _texts(fig)
    assert 'K = 3 or 5' in texts
    assert any(t.startswith('They disagree') for t in texts)
    D._draw_evaluation(fig, ev, cfg, 3, 'All Algorithms',
                       optimal_per_metric={'Silhouette': 3, 'Calinski-Harabasz': 5,
                                           'Davies-Bouldin': 3},
                       selected_metric='Silhouette',
                       bootstrap_stability={'Silhouette': {'mode_k': 3, 'mode_frac': 0.82,
                                                           'n': 50}})
    assert 'Bootstrap: K = 3 in 82% of 50 resamples' in _texts(fig)


def test_empty_states():
    fig = Figure()
    D._draw_evaluation(fig, _eval_results(), {'enabled_metrics': []})
    D._draw_evaluation(fig, {}, {'enabled_metrics': list(D.DEFAULT_METRICS)})


def test_methods_text_names_the_rule():
    cfg = {'selected_algorithm': 'K-Means', 'enabled_metrics': list(D.DEFAULT_METRICS)}
    usual = D.build_methods_paragraph(dict(cfg), optimal_k=3, algorithm='K-Means')
    elbow = D.build_methods_paragraph(dict(cfg, k_rule=D.K_RULE_ELBOW), optimal_k=3,
                                      algorithm='K-Means')
    assert 'elbow of its curve for Calinski-Harabasz' in usual
    assert 'Kneedle' in elbow and 'Satopää' in elbow


def test_new_nodes_use_the_usual_rule():
    assert D.ClusteringPlotNode.DEFAULT_CONFIG['k_rule'] == D.K_RULE_USUAL


def _host(cfg=None):
    h = types.SimpleNamespace(node=types.SimpleNamespace(config=cfg or {}))
    h._k_rule = types.MethodType(D.ClusteringDisplayDialog._k_rule, h)
    return h


def test_old_projects_and_unknown_rules_fall_back_to_the_usual_rule():
    assert _host()._k_rule() == D.K_RULE_USUAL
    assert _host({'k_rule': 'nonsense'})._k_rule() == D.K_RULE_USUAL
    assert _host({'k_rule': D.K_RULE_ELBOW})._k_rule() == D.K_RULE_ELBOW


@pytest.fixture
def window(monkeypatch):
    import gc
    import shiboken6
    from PySide6.QtWidgets import QApplication
    from results.cluster import eta
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(eta, "_save", lambda: None)
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(D.QMessageBox, name, lambda *a, **k: None)
    rng = np.random.default_rng(0)
    groups = [{"Fe": 50, "Si": 20, "Al": 10, "Ti": 5}, {"Fe": 20, "Si": 50, "Al": 10, "Ti": 5},
              {"Fe": 10, "Si": 10, "Al": 50, "Ti": 10}, {"Fe": 30, "Si": 30, "Al": 10, "Ti": 5},
              {"Fe": 10, "Si": 10, "Al": 10, "Ti": 50}]
    parts = [{"elements": {k: float(v * rng.lognormal(0, 0.35)) for k, v in g.items()},
              "source_sample": "S1"} for g in groups for _ in range(120)]
    node = D.ClusteringPlotNode(None)
    node.config.update({"dim_reduction": "None", "enabled_algorithms": ["K-Means", "Hierarchical"],
                        "min_clusters": 2, "max_clusters": 9})
    node.input_data = {"type": "sample_data", "particle_data": parts, "sample_names": ["S1"],
                       "selected_isotopes": [{"label": e} for e in ("Al", "Si", "Ti", "Fe")]}
    d = D.ClusteringDisplayDialog(node, None)
    d.show()
    d._run_evaluation()
    for _ in range(600):
        app.processEvents()
        w = d._eval_worker
        if w is None or w.isFinished():
            break
        w.wait(25)
    for _ in range(10):
        app.processEvents()
    yield app, d
    d._bar_timer.stop()
    d.close()
    shiboken6.delete(d)
    gc.collect()


def test_pick_k_by_repicks_every_metric_and_the_k_in_use(window):
    app, d = window
    assert d.eval_results and d.k_rule_combo.currentText() == D.K_RULE_USUAL
    d.k_rule_combo.setCurrentText(D.K_RULE_ELBOW)
    app.processEvents()
    assert d.node.config['k_rule'] == D.K_RULE_ELBOW
    want, _ = D._vote_optimal_per_metric(d.eval_results, D._kneedle_k,
                                         D.DEFAULT_METRICS, k_rule=D.K_RULE_ELBOW)
    assert d.optimal_per_metric == want
    assert d.k_combo.currentText() == str(d.optimal_per_metric[d.selected_metric])


def test_clicking_a_heatmap_column_sets_k(window):
    app, d = window
    image = next(im for ax in d.eval_fig.axes for im in ax.images)
    ks = image._eval_k_values
    event = types.SimpleNamespace(artist=image, mouseevent=types.SimpleNamespace(xdata=3.2))
    d._on_eval_pick(event)
    assert d.k_combo.currentText() == str(ks[3])
    assert d._k_in_use() == ks[3]
    d._refresh_eval_plot()
    assert f"② Cluster uses K = {ks[3]}" in " ".join(_texts(d.eval_fig))


def _per_sample():
    ev = {'A': _eval_results(), 'B': _eval_results(('K-Means',))}
    optk = {'A': {'Silhouette': 3, 'Calinski-Harabasz': 5, 'Davies-Bouldin': 3},
            'B': {'Silhouette': 4, 'Calinski-Harabasz': 4, 'Davies-Bouldin': 4}}
    return ev, optk


def test_per_sample_view_compares_each_sample_with_the_pooled_k():
    ev, optk = _per_sample()
    fig = Figure(figsize=(12, 8))
    pooled = {'Silhouette': 3, 'Calinski-Harabasz': 5, 'Davies-Bouldin': 3}
    D._draw_evaluation_per_sample(fig, ev, {'enabled_metrics': list(D.DEFAULT_METRICS)},
                                  per_sample_optk=optk, used_k=3, pooled_picks=pooled)
    texts = _texts(fig)
    assert '② Cluster uses the pooled K' in texts and 'K = 3' in texts
    assert 'K = 3 or 5' in texts and 'K = 4' in texts
    assert '1 of 2 samples include K = 3' in texts
    table = next(im for ax in fig.axes for im in ax.images)
    assert table._eval_k_grid.tolist() == [[3, 5, 3], [3, 5, 3], [4, 4, 4]]
    assert table.get_array().tolist() == [[1, 0, 1], [1, 0, 1], [0, 0, 0]]
    names = [c.get_text() for ax in fig.axes for c in ax.texts if c.get_text() in ('A', 'B')]
    assert sorted(names) == ['A', 'A', 'B', 'B']


def test_per_sample_empty_states():
    fig = Figure()
    D._draw_evaluation_per_sample(fig, {}, {'enabled_metrics': list(D.DEFAULT_METRICS)})
    D._draw_evaluation_per_sample(fig, {'A': _eval_results()}, {'enabled_metrics': []})


def test_clicking_a_per_sample_table_cell_sets_k(window):
    app, d = window
    grid = np.array([[3.0, 5.0], [4.0, np.nan]])
    image = types.SimpleNamespace(_eval_k_grid=grid)
    d._on_eval_pick(types.SimpleNamespace(
        artist=image, mouseevent=types.SimpleNamespace(xdata=0.9, ydata=0.1)))
    assert d.k_combo.currentText() == '5'
    d._on_eval_pick(types.SimpleNamespace(
        artist=image, mouseevent=types.SimpleNamespace(xdata=1.0, ydata=1.0)))
    assert d.k_combo.currentText() == '5'


def test_card_groups_many_metrics_by_k():
    ev = _eval_results(('K-Means',))
    sil, ch, db = _curves()
    ev['K-Means']['pbm_scores'] = list(sil)
    ev['K-Means']['c_index_scores'] = list(db)
    metrics = ['Silhouette', 'Calinski-Harabasz', 'Davies-Bouldin', 'PBM', 'C-index']
    fig = Figure(figsize=(12, 8))
    D._draw_evaluation(fig, ev, {'enabled_metrics': metrics}, 3, 'K-Means')
    card = fig.axes[0]
    texts = [t.get_text() for t in card.texts]
    assert 'Sil, DB, PBM, C-idx' in texts
    assert 'CH' in texts
    assert not any('· highest' in t for t in texts)


def test_figure_text_falls_back_for_symbols_the_chosen_font_lacks():
    fp, _ = D._font_scale({'font_family': 'Liberation Serif'}, 'label')
    assert fp.get_family()[-1] == 'DejaVu Sans'


def test_toolbar_chips_shorten_when_many_metrics_are_on(window):
    app, d = window
    from PySide6.QtWidgets import QPushButton
    d.optimal_per_metric = {m: 3 for m in D.METRIC_REGISTRY}
    d.selected_metric = 'Silhouette'
    d._update_metric_picks_ui()
    texts = [d.metric_picks_layout.itemAt(i).widget().text()
             for i in range(d.metric_picks_layout.count())
             if isinstance(d.metric_picks_layout.itemAt(i).widget(), QPushButton)]
    assert texts[:3] == ['Sil 3', 'CH 3', 'DB 3']
    d.optimal_per_metric = {'Silhouette': 3, 'Davies-Bouldin': 4}
    d._update_metric_picks_ui()
    app.processEvents()
    texts = [d.metric_picks_layout.itemAt(i).widget().text()
             for i in range(d.metric_picks_layout.count())
             if isinstance(d.metric_picks_layout.itemAt(i).widget(), QPushButton)]
    assert 'Silhouette: K=3' in texts


def test_tall_evaluations_scroll_instead_of_squeezing(window):
    app, d = window
    d.node.config['enabled_metrics'] = list(D.METRIC_REGISTRY)
    assert d._eval_min_height(per_sample=True) == 360 + 130 * len(D.METRIC_REGISTRY)
    d._refresh_eval_plot()
    assert d.eval_canvas.minimumHeight() == d._eval_min_height(per_sample=False)
