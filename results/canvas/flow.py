"""How the particles go from node to node over the links of the results canvas."""

import logging
from contextlib import contextmanager

from results.canvas.figure_windows import free_figures
from results.canvas.rules import TEMP

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.flow")

BATCH_DATA = ("batch_samples", "batch_particle_data", "batch_sample_data", "batch_available_isotopes",
              "batch_concentration_meta", "batch_mean_signal")
"""What a sample node got from a Batch Windows node."""

READ_BY_INSIGHTS = ("batch_particle_data", "saved_cluster_state", "_insights_pool")
"""What Insights looks through."""


def send_over(link):
    """Send the data of a node over one link."""
    try:
        data = link.get_data()
        if hasattr(link.sink_node, "process_data"):
            link.sink_node.process_data(data)
    except Exception:
        _itk_log.exception("The data of %s could not be sent to %s", link.source_node.title, link.sink_node.title)


def send_all(nodes, links):
    """Send the data of every node over all its links, once, beginning with the nodes that have no input.

    Args:
        nodes (Iterable[WorkflowNode]): The nodes.
        links (Iterable[WorkflowLink]): The links between them.
    """
    links = list(links)
    with _worked_out_once(nodes):
        for node in _from_the_sources(nodes, links):
            for link in links:
                if link.source_node is node:
                    send_over(link)


def _from_the_sources(nodes, links):
    """The nodes, each after those that feed it. Nodes in a circle, which should not be there, come last."""
    left, ordered = list(nodes), []
    while left:
        free = [node for node in left if not any(link.sink_node is node and link.source_node in left for link in links)]
        ordered += free or left
        left = [node for node in left if node not in ordered]
    return ordered


@contextmanager
def _worked_out_once(nodes):
    """Let every node work out its data once, however many nodes ask for it.

    Filters and Temp Nodes ask the nodes before them each time they are asked.
    In a chain that branches this would double the work with every node.
    """
    found = {}

    def once(node, work_out):
        def data():
            if node not in found:
                found[node] = None
                try:
                    found[node] = work_out()
                except Exception:
                    _itk_log.exception("%s has no data to send", node.title)
            return found[node]

        return data

    changed = [node for node in nodes if hasattr(node, "get_output_data")]
    usual = {node: vars(node).get("get_output_data") for node in changed}
    for node in changed:
        node.get_output_data = once(node, node.get_output_data)
    try:
        yield
    finally:
        for node in changed:
            if usual[node] is None:
                del node.get_output_data
            else:
                node.get_output_data = usual[node]


# ── Letting go of data ─────────────────────────────────────────────────


def forget_input(node, links):
    """Let a node that nothing feeds any more forget its particles, and those that a Temp Node feeds.

    Args:
        node (WorkflowNode): The node.
        links (Iterable[WorkflowLink]): The links.
    """
    if any(link.sink_node is node for link in links):
        return
    _forget(node, links)


def _forget(node, links):
    if getattr(node, "input_data", None) is not None:
        node.input_data = None
        node.configuration_changed.emit()
    if node.node_type == TEMP:
        for link in list(links):
            if link.source_node is node:
                _forget(link.sink_node, links)


def let_go(node):
    """Let go of all data and figure windows of a node that is taken from the canvas.

    The undo history keeps the node with its settings. Its data is sent to it
    again when it comes back, but a clustering has to be run again.

    Args:
        node (WorkflowNode): The node.
    """
    was_read = any(getattr(node, name, None) is not None for name in READ_BY_INSIGHTS)
    free_figures(node)
    for name in ("input_data", *BATCH_DATA, *READ_BY_INSIGHTS):
        if getattr(node, name, None) is not None:
            setattr(node, name, None)
    if was_read:
        forget_findings()


def forget_findings():
    """Let the Insights look through the particles again the next time."""
    try:
        from results.insights.context import invalidate_context_cache
        invalidate_context_cache()
    except Exception:
        _itk_log.exception("The Insights could not let go of their particles")


# ── Changed samples ────────────────────────────────────────────────────


def refresh_sources(scene, changed=None, progress=None):
    """Work out again the sample and Batch Windows nodes that use changed samples.

    A sample node does it in the background and then sends its data on. A Batch
    Windows node reads the open windows, so it does not; the sample nodes
    that it feeds follow in the background.

    Args:
        scene (CanvasScene): The canvas.
        changed (set | None): The changed samples, or None for all.
        progress (callable | None): Called as ``progress(remaining, total)``
            whenever a node is done.
    """
    links, items = scene.workflow_links, scene.node_items
    feeding = {link.source_node for link in links}
    from_batch = {link.sink_node for link in links if link.source_node.node_type == "batch_sample_selector"}
    first = [item for node, item in items.items()
             if node in feeding and node not in from_batch and _uses(item, changed)]
    after = {item: [items[link.sink_node] for link in links
                    if link.source_node is item.workflow_node and link.sink_node in feeding
                    and hasattr(items.get(link.sink_node), "samples_used")]
             for item in first if item.workflow_node.node_type == "batch_sample_selector"}
    total = remaining = len(first) + sum(map(len, after.values()))

    def done(item):
        nonlocal remaining
        remaining -= 1
        for follower in after.pop(item, []):
            in_background(follower)
        if progress:
            progress(remaining, total)

    def in_background(item):
        item._after_calc = done
        item._run_calculation_async()

    if progress:
        progress(total, total)
    for item in first:
        if item in after:
            item._trigger()
            done(item)
        else:
            in_background(item)


def _uses(item, changed):
    """Whether the node of an item uses one of the changed samples; one that cannot tell counts as if it did."""
    if not hasattr(item, "samples_used"):
        return False
    used = item.samples_used()
    return used is None or bool(used) and (changed is None or bool(used & changed))
