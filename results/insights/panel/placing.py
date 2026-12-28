"""Where a new branch of nodes goes on the canvas."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF


def find_source_node(scene) -> object | None:
    """Find the node a newly added plot node should be wired to.

    Picks the configured node carrying the most particles, on the assumption
    that it is the one the user is actually working from.

    Args:
        scene: The canvas scene.

    Returns:
        The chosen workflow node, or ``None`` if nothing on the canvas has
        output data yet.
    """
    best, best_n = None, 0
    for node in scene.workflow_nodes:
        if not getattr(node, "_has_output", False):
            continue
        for d in [
            *(
                [node.get_output_data()]
                if hasattr(node, "get_output_data")
                else []
            ),
            getattr(node, "input_data", None),
        ]:
            if not isinstance(d, dict):
                continue
            cnt = len(d.get("particle_data", []))
            if cnt > best_n:
                best, best_n = node, cnt
    return best


_NODE_SLOT_W = 150
_NODE_SLOT_H = 125


def _item_box(scene, item) -> tuple[float, float, float, float]:
    """The ``(left, top, right, bottom)`` of a node item, by the scene's own rule when it has one."""
    if hasattr(scene, "node_box"):
        return scene.node_box(item)
    pos = item.pos()
    left, top = float(pos.x()), float(pos.y())
    width = float(getattr(item, "width", 0) or _NODE_SLOT_W)
    height = float(getattr(item, "height", 0) or _NODE_SLOT_H)
    return (left, top, left + width, top + height)


def place_branch(scene, nodes, source=None) -> None:
    """Put a freshly added branch on the first free row beside its source.

    The nodes, already on the canvas, are laid left to right in the column
    right of *source*, on the first row nothing else uses, so branches stack
    under each other beside their source and no link crosses another
    branch. The branch is then selected and scrolled into view; the canvas
    Arrange button re-centres the source on all its branches.

    Args:
        scene: The canvas scene.
        nodes: Workflow nodes of the branch, left to right.
        source: Workflow node the branch hangs off, or ``None``.
    """
    from results.canvas.layout import branch_slot
    items = [scene.node_items[n] for n in nodes if n in scene.node_items]
    if not items:
        return
    boxes = [_item_box(scene, it) for n, it in scene.node_items.items() if n not in nodes]
    src_item = scene.node_items.get(source) if source is not None else None
    src_box = _item_box(scene, src_item) if src_item is not None else (
        (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
         min(b[1] for b in boxes)) if boxes else None)
    own = [_item_box(scene, it) for it in items]
    widths = [b[2] - b[0] for b in own]
    height = max(b[3] - b[1] for b in own)
    slots = branch_slot(src_box, widths, height, boxes, max_height=float('inf'))
    for item, (x, y) in zip(items, slots):
        item.setPos(QPointF(x, y))
    if hasattr(scene, "fit_scene_rect"):
        scene.fit_scene_rect()
    try:
        scene.clearSelection()
        for item in items:
            item.setSelected(True)
        view = scene.views()[0]
        lefts = [_item_box(scene, it) for it in items]
        view.ensureVisible(QRectF(min(b[0] for b in lefts), min(b[1] for b in lefts),
                                  max(b[2] for b in lefts) - min(b[0] for b in lefts),
                                  max(b[3] for b in lefts) - min(b[1] for b in lefts)), 60, 60)
    except Exception:
        pass
