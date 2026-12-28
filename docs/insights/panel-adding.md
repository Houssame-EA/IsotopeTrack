# `panel/adding.py`

Adding the plot, the explained figure or the clustering of a finding to the canvas.

---

## Classes

### `AddingPart`

What happens when a finding is added: its selector, its plot or its explained figure on the canvas.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_direct_node` | `(self, s: Suggestion)` | The selector node a card's plot connects straight to, or ``None``. |
| `_add_figure` | `(self, s: Suggestion)` | Add the figure that walks through a finding, panels a to f with a legend. |
| `_add_clustering` | `(self, s: Suggestion)` | Add a Clustering node over a particle-type finding's samples and elements. |
| `_add_suggestion` | `(self, s: Suggestion, node_type: str \| None=None, config: dict \| None=` | Build the branch a suggestion describes and wire it into the canvas. |
| `_build_scoped_selector` | `(self, s: Suggestion, factories: dict, narrow_elements: bool=True)` | Create a sample selector holding only what the finding is about. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `isotope_entries` | `(parent_window, scene, labels) → list[dict]` | Resolve element labels into the isotope records a selector expects. |
