"""Charts read from what the Clustering node computed: its map and its tree.

Nothing is fitted here. The map is the reduction the clustering itself ran in
(PCA, t-SNE or UMAP) and the tree is the hierarchical fit's own, both sent on
by the node in ``cluster_source`` (see :mod:`results.cluster.output`).
"""

from __future__ import annotations

import numpy as np

from results.figure_builder.core.axes import style_axes
from results.figure_builder.core.colors import ink
from results.figure_builder.core.expressions import ExpressionError
from results.figure_builder.core.groups import base_mask, resolve_groups
from results.figure_builder.core.legends import add_legend, label_n
from results.figure_builder.core.report import handles

AXIS_NAMES = {"PCA": "PC", "t-SNE": "t-SNE ", "UMAP": "UMAP "}
"""Axis name of each reduction, followed by the axis number."""

OTHER_LINK = "#9ca3af"
"""Colour of the branches that join different clusters."""


def cluster_source(table) -> dict | None:
    """What the Clustering node sent with its clusters, or None when the table is not fed by one."""
    src = getattr(table, "cluster_source", None)
    return src if isinstance(src, dict) else None


def node_map(table) -> dict | None:
    """The clustering's own map, or None.

    Raises:
        ExpressionError: When the table comes from a Clustering node that ran
            without a reduction, which has no map to show.
    """
    src = cluster_source(table)
    if src is None:
        return None
    shown = src.get("map")
    if not shown:
        raise ExpressionError("The Clustering node ran without PCA, t-SNE or UMAP, so it has no "
                              "map. Choose one in its settings and run the clustering again.")
    return shown


def axis_label(method: str, axis: int, variance) -> str:
    """``PC1 (50.5%)``, or ``t-SNE 1`` for a reduction without explained variance."""
    name = f"{AXIS_NAMES.get(method, method + ' ')}{axis + 1}"
    if variance and axis < len(variance) and variance[axis] is not None:
        return f"{name} ({variance[axis] * 100:.1f}%)"
    return name


def draw_cluster_map(fig, ax, panel, table, report, style):
    """The clustering's own map, coloured by the panel's groups, with the PCA loadings as arrows."""
    shown = node_map(table)
    coords = np.asarray(shown["coords"], dtype=float)
    rows = np.asarray(shown["rows"], dtype=int)
    if coords.ndim != 2 or coords.shape[1] < 2 or len(rows) != len(coords):
        raise ExpressionError("The Clustering node's map does not fit its particles")
    if len(rows) and rows.max() >= len(table):
        raise ExpressionError("The Clustering node's map does not fit its particles")
    keep = base_mask(panel, table)[rows]
    method = shown.get("method", "")
    variance = shown.get("variance")
    size = float(panel.get("marker_size") or 16) * 0.7
    alpha = float(panel.get("alpha") or 0.7)
    hover = handles(report, panel).setdefault("points", [])
    for g in resolve_groups(panel, table):
        m = keep & g.mask[rows]
        if not m.any():
            continue
        ax.scatter(coords[m, 0], coords[m, 1], s=size, color=g.color, alpha=alpha, linewidths=0,
                   rasterized=True, zorder=2, label=label_n(g, int(m.sum()), panel))
        hover.append({"x": coords[m, 0], "y": coords[m, 1], "index": rows[m], "group": g.label,
                      "color": g.color})
    loadings, features = shown.get("loadings"), shown.get("features")
    if method == "PCA" and loadings and features and panel.get("pca_loadings", True):
        L = np.asarray(loadings, dtype=float)[:2].T
        scale = _arrow_scale(L, coords[keep, :2] if keep.any() else coords[:, :2])
        box = panel.get("panel_bg") or "white"
        for (lx, ly), name in zip(L, features):
            ax.annotate("", xy=(lx * scale, ly * scale), xytext=(0, 0),
                        arrowprops={"arrowstyle": "-|>", "color": ink("#111827"), "lw": 1.2}, zorder=5)
            t = ax.text(lx * scale * 1.1, ly * scale * 1.1, name, ha="center", va="center",
                        fontsize="small", zorder=6, color=ink("#111827"),
                        bbox={"boxstyle": "round,pad=0.15", "fc": box, "ec": "none", "alpha": 0.75})
            t._fb_cell = True
    if method == "PCA":
        ax.axhline(0, color="#9ca3af", lw=0.7, zorder=1)
        ax.axvline(0, color="#9ca3af", lw=0.7, zorder=1)
    x_name, y_name = axis_label(method, 0, variance), axis_label(method, 1, variance)
    hd = handles(report, panel)
    hd["x_name"], hd["y_name"], hd["table"] = x_name, y_name, table
    report.counts[panel["id"]] = int(keep.sum())
    report.stats.append(f"Map from the Clustering node ({method}, as the clustering ran in it): "
                        f"{int(keep.sum()):,} particles")
    style_axes(ax, panel, table, style)
    if not panel.get("x_label"):
        ax.set_xlabel(x_name)
    if not panel.get("y_label"):
        ax.set_ylabel(y_name)
    add_legend(ax, panel)


def _arrow_scale(loadings: np.ndarray, points: np.ndarray) -> float:
    """Length that keeps every loading arrow, and its label, inside the points' extent.

    Each arrow is held within the extent of the points on the side it
    points to, so arrows stay inside the map when the points spread further
    one way than the other.
    """
    if not len(points):
        return 1.0
    high = np.maximum(points.max(axis=0), 1e-12)
    low = np.maximum(-points.min(axis=0), 1e-12)
    room = np.where(loadings > 0, high, low)
    with np.errstate(divide="ignore"):
        fits = np.where(np.abs(loadings) > 1e-12, room / np.abs(loadings), np.inf)
    best = float(np.min(fits)) if np.isfinite(fits).any() else 1.0
    return 0.8 * best


def _cluster_colours(panel, table) -> dict:
    """Colour of each cluster, as the panel's groups by cluster give it.

    Clusters split by sample are coloured by their cluster, so every leaf
    of the tree finds its colour.
    """
    groups = resolve_groups(dict(panel, group_by="cluster"), table)
    return {g.key: g.color for g in groups}


def draw_cluster_tree(fig, ax, panel, table, report, style):
    """The dendrogram of the Clustering node's hierarchical fit, its leaves coloured by cluster.

    The top of the tree is drawn as the fit kept it: every leaf is a branch
    of particles carrying its majority cluster, and a branch takes the colour
    of its cluster when both sides belong to it.
    """
    from scipy.cluster.hierarchy import dendrogram

    src = cluster_source(table)
    if src is None:
        raise ExpressionError("Connect a Clustering node to draw its dendrogram")
    tree = src.get("tree")
    if not tree:
        raise ExpressionError("The clusters sent on are not from a hierarchical clustering, "
                              "so there is no dendrogram. Choose Hierarchical in the Clustering node.")
    Z = np.asarray(tree["merges"], dtype=float)
    leaf_names = list(tree.get("leaf_names") or [])
    n = int(tree["n_leaves"])
    if Z.ndim != 2 or Z.shape != (n - 1, 4) or len(leaf_names) != n:
        raise ExpressionError("The Clustering node's tree is incomplete")
    colours = _cluster_colours(panel, table)
    under = list(leaf_names)
    for a, b, _h, _s in Z:
        la, lb = under[int(a)], under[int(b)]
        under.append(la if la == lb else None)
    drawn = Z.copy()
    count = [1] * n
    for a, b, _h, _s in Z:
        count.append(count[int(a)] + count[int(b)])
    drawn[:, 3] = count[n:]
    d = dendrogram(drawn, no_plot=True)
    lw = float(panel.get("line_width") or 1.0)
    for xs, ys, colour_of in zip(d["icoord"], d["dcoord"], _link_order(Z, d, under, n)):
        ax.plot(xs, ys, color=colours.get(colour_of, OTHER_LINK) if colour_of else OTHER_LINK,
                lw=lw, solid_capstyle="butt", zorder=2)
    leaves = d["leaves"]
    xs = 5 + 10 * np.arange(len(leaves))
    floor = -0.03 * max(float(Z[:, 2].max()), 1e-12)
    for x, leaf in zip(xs, leaves):
        ax.plot([x], [floor], marker="s", ms=4, color=colours.get(leaf_names[leaf], OTHER_LINK),
                lw=0, zorder=3)
    k = int(src.get("clusters") or 0)
    heights = np.sort(Z[:, 2])
    if 2 <= k <= len(heights) and panel.get("tree_cut", True):
        cut = (heights[-k + 1] + heights[-k]) / 2
        ax.axhline(cut, color=ink("#111827"), lw=0.8, ls="--", zorder=1)
    for name in src.get("names") or []:
        if name in leaf_names:
            ax.plot([], [], marker="s", lw=0, color=colours.get(name, OTHER_LINK),
                    label=name)
    ax.set_xlim(0, 10 * len(leaves))
    ax.set_xticks([])
    report.counts[panel["id"]] = len(table)
    report.stats.append(f"Dendrogram of the Clustering node ({tree.get('linkage', '')} linkage): "
                        f"top {n} branches of the tree, cut into {k} clusters")
    style_axes(ax, panel, table, style)
    if not panel.get("y_label"):
        ax.set_ylabel(f"Linkage distance ({tree.get('linkage', '')})")
    if not panel.get("x_label"):
        ax.set_xlabel(f"Branches of particles (top {n})")
    add_legend(ax, panel)


def _link_order(Z, d, under, n):
    """Cluster of each link in the order scipy draws them, or None when it joins clusters.

    scipy returns the links sorted by the merge they draw only implicitly, so
    each drawn link is matched to its merge by its height and the positions
    of the two children.
    """
    order = []
    pos = {leaf: 5 + 10 * i for i, leaf in enumerate(d["leaves"])}
    height = {leaf: 0.0 for leaf in range(n)}
    for i, (a, b, h, _s) in enumerate(Z):
        a, b = int(a), int(b)
        pos[n + i] = (pos[a] + pos[b]) / 2
        height[n + i] = h
    by_shape = {}
    for i, (a, b, h, _s) in enumerate(Z):
        a, b = int(a), int(b)
        key = (round(min(pos[a], pos[b]), 6), round(max(pos[a], pos[b]), 6), round(float(h), 9))
        by_shape[key] = n + i
    for xs, ys in zip(d["icoord"], d["dcoord"]):
        key = (round(min(xs[0], xs[3]), 6), round(max(xs[0], xs[3]), 6), round(float(ys[1]), 9))
        node = by_shape.get(key)
        order.append(under[node] if node is not None else None)
    return order
