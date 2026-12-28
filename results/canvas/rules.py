"""Which nodes of the results canvas can be linked.

Every node takes in and gives out one kind of data: the list of a Batch
Windows node, or samples with their particles. A Temp Node counts as whatever
is linked to its other side.

A function that looks for a problem gives None when there is none. An empty
text is a problem that the user is not told about.
"""

from results.figures.catalog import FIGURES
from tools.particle_classifier_node import (
    EXCLUDED_DOWNSTREAM_TYPES,
    WIP_EXCLUDED_DOWNSTREAM_TYPES,
    is_allowed_downstream,
    is_allowed_upstream,
)

BATCH, SAMPLES = "batch", "sample"

TEMP, CLASSIFIER = "temp_pass_through", "particle_classifier"

IN_AND_OUT = {
    "batch_sample_selector": (None, BATCH),
    "sample_selector": (BATCH, SAMPLES),
    "multiple_sample_selector": (BATCH, SAMPLES),
    "particle_filter": (SAMPLES, SAMPLES),
    TEMP: (SAMPLES, SAMPLES),
}
"""What a kind of node takes in and gives out. The other kinds take samples, and give them when they have an output."""


def _in_and_out(node):
    """What a node takes in and gives out; None where it has no channel."""
    known = IN_AND_OUT.get(node.node_type)
    return known or (SAMPLES if node._has_input else None, SAMPLES if node._has_output else None)


def classifier_problem(source, sink):
    """Why a Particle Classifier cannot be at one end of a link.

    Args:
        source (WorkflowNode): Where the link begins.
        sink (WorkflowNode): Where it ends.

    Returns:
        str | None: What the user is told, or None for a link that is fine.
    """
    if sink.node_type == CLASSIFIER and not is_allowed_upstream(source.node_type):
        return "Particle Classifier can only accept input from a Particle Filter, Single Sample, or Multiple Sample node."
    if source.node_type != CLASSIFIER or is_allowed_downstream(sink.node_type, FIGURES):
        return None
    if sink.node_type in WIP_EXCLUDED_DOWNSTREAM_TYPES:
        return (f"Particle Classifier → {sink.title or 'This chart type'}: this is still a "
                "work in progress and is temporarily disabled.")
    if sink.node_type in EXCLUDED_DOWNSTREAM_TYPES:
        return "Particle Classifier cannot connect to AI Data Assistant nodes."
    return "Particle Classifier can only connect to Visualization nodes."


def problem_between(source, sink):
    """Why two nodes, neither of them a Temp Node, cannot be linked."""
    problem = classifier_problem(source, sink)
    if problem:
        return problem
    given, taken = _in_and_out(source)[1], _in_and_out(sink)[0]
    return None if given is not None and given == taken else ""


def problem_of(links, source, sink):
    """Why two nodes cannot be linked, where a Temp Node counts as what is linked to its other side.

    Args:
        links (Iterable[WorkflowLink]): The links that are there.
        source (WorkflowNode): Where the link would begin.
        sink (WorkflowNode): Where it would end.
    """
    if source.node_type == TEMP:
        problems = (problem_of(links, node, sink) for node in nodes_before(links, source))
    elif sink.node_type == TEMP:
        problems = (problem_of(links, source, node) for node in nodes_after(links, sink))
    else:
        return problem_between(source, sink)
    return next((problem for problem in problems if problem is not None), None)


def nodes_before(links, temp):
    """The nodes that feed a Temp Node, looking through other ones."""
    return _linked(links, temp, "sink_node", "source_node")


def nodes_after(links, temp):
    """The nodes that a Temp Node feeds, looking through other ones."""
    return _linked(links, temp, "source_node", "sink_node")


def _linked(links, temp, near, far):
    """The nodes at the far end of the links of a Temp Node, and of those behind it."""
    found, waiting, seen = [], [temp], []
    while waiting:
        node = waiting.pop(0)
        if node in seen:
            continue
        seen.append(node)
        for link in links:
            if getattr(link, near) is node:
                other = getattr(link, far)
                (waiting if other.node_type == TEMP else found).append(other)
    return found


def reaches(links, start, target):
    """Whether the data of a node comes to another one, over any number of links.

    A link back to where the data comes from would make a circle, in which every
    node waits for itself.

    Args:
        links (Iterable[WorkflowLink]): The links.
        start (WorkflowNode): Where the data comes from.
        target (WorkflowNode): The other node.
    """
    waiting, seen = [start], []
    while waiting:
        node = waiting.pop()
        if node is target:
            return True
        if node not in seen:
            seen.append(node)
            waiting += [link.sink_node for link in links if link.source_node is node]
    return False
