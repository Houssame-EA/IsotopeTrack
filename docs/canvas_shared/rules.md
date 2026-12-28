# `rules.py`

Which nodes of the results canvas can be linked.

Every node takes in and gives out one kind of data: the list of a Batch
Windows node, or samples with their particles. A Temp Node counts as whatever
is linked to its other side.

A function that looks for a problem gives None when there is none. An empty
text is a problem that the user is not told about.

---

## Constants

| Name | Value |
|------|-------|
| `IN_AND_OUT` | `{'batch_sample_selector': (None, BATCH), 'sample_selector…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_in_and_out` | `(node)` | What a node takes in and gives out; None where it has no channel. |
| `classifier_problem` | `(source, sink)` | Why a Particle Classifier cannot be at one end of a link. |
| `problem_between` | `(source, sink)` | Why two nodes, neither of them a Temp Node, cannot be linked. |
| `problem_of` | `(links, source, sink)` | Why two nodes cannot be linked, where a Temp Node counts as what is linked to its other side. |
| `nodes_before` | `(links, temp)` | The nodes that feed a Temp Node, looking through other ones. |
| `nodes_after` | `(links, temp)` | The nodes that a Temp Node feeds, looking through other ones. |
| `_linked` | `(links, temp, near, far)` | The nodes at the far end of the links of a Temp Node, and of those behind it. |
| `reaches` | `(links, start, target)` | Whether the data of a node comes to another one, over any number of links. |
