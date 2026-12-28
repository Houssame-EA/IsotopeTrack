# `classifier_item.py`

What is drawn of the Particle Classifier.

---

## Classes

### `ParticleClassifierNodeItem` *(extends `NodeItem`)*

Tag icon node item for the Particle Classifier.

Shows a live summary badge mirroring
``ParticleFilterNodeItem.paint``'s badge pattern
(``tools/particle_filter.py``): a definition-count badge when
healthy, a warning badge when any definition currently has a stale
isotope reference or an unresolved contradiction.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, wf, pw=None)` |  |
| `_schedule_downstream_push` | `(self)` | Queue one downstream push for the end of this event-loop turn. |
| `_push_downstream` | `(self)` | Recompute this node's output and hand it to every sink. |
| `itemChange` | `(self, change, value)` | Track scene membership so the node can pull data via its |
| `paint` | `(self, painter, option, widget=None)` |  |
| `configure_node` | `(self)` | Open the classifier configuration dialog (double-click). |
