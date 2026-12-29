"""Everything clustering, in one package.

The computing knows no window, the window computes nothing itself:

``fitter``
    :class:`~results.cluster.fitter.Fitter` — prepares the particles of a
    node, clusters them, scores the clusterings and describes the clusters.
    It stands on ``fits`` (one clustering), ``som`` (the self-organizing map),
    ``metrics`` (the scores), ``best_k`` (the number of clusters they pick),
    ``prep`` (reductions), ``particle_matrix``, ``options`` and ``params``
    (what can be chosen) and ``names`` (names and order of the clusters).
``groups``
    What is said about each group: its elements, where it is, which sample is
    different.
``helper``, ``eta``, ``safe_switch``
    The helper process that makes Stop immediate, the time estimates and the
    memory check.
``evaluation_figure``, ``sample_figures``, ``overview_figure``, ``look``
    The matplotlib figures of the window and their fonts and colours.
``window``
    The clustering window: ``main`` puts the parts together, one file each
    (evaluation, groups with their table and charts, overview, clustering,
    stability, progress, results, figure
    tools), with ``settings``, ``style`` and the background ``workers``.
``sweep``
    "Everything at once": trying many preparations and algorithms, with or
    without known samples.
``live``, ``live_engine``, ``detail``, ``live_qt``
    The ③ Clusters tab. It takes the fit of the window whenever one applies,
    so a clustering is never computed twice.
``node``, ``output``, ``export_workbook``, ``methods_text``
    The node of the canvas, what it sends on, the workbook and the paragraph
    for an article.
``dialog``
    Only the name under which saved projects hold the trained map.
"""
