# `panel/card.py`

The card of one finding.

---

## Constants

| Name | Value |
|------|-------|
| `MOST_TILES` | `5` |
| `SHORT_NAMES` | `{'figure_builder': 'Figure', 'correlation_matrix': 'Matri…` |
| `NARROW_BUTTON` | `40` |

## Classes

### `FindingCard` *(extends `QFrame`)*

One finding in the panel.

The isotopes the finding is about lead the card as periodic-table tiles,
with how strong it is beside them; then the headline, the reasoning, the
samples it covers, the evidence, and the buttons with what it can add.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, s: Suggestion, on_add, samples_text: str='', on_figure=None, pa` | Build a card for one suggestion. |
| `_build` | `(self)` | Lay out the card's contents. |
| `_build_head` | `(self)` | The isotopes the finding is about, or its kind, and how strong it is. |
| `_build_foot` | `(self)` | The buttons: the details, the plot and the explained figure. |
| `_button` | `(self, text, short, name, tip, clicked)` | A small button of the card, with a shorter text for a narrow panel. |
| `resizeEvent` | `(self, event)` | Give the buttons the texts for which there is room. |
| `_fit_buttons` | `(self)` | Shorten the texts of the buttons when the card is too narrow for them. |
| `_build_details` | `(self, explanation) → QWidget` | Build the hidden details section: key numbers, then the explanation. |
| `_toggle_details` | `(self)` | Show or hide the details section. |
| `_confirm` | `(self, button, text)` | Say on a button for a moment that it was done; its width stays. |
| `_figure_clicked` | `(self)` | Add the explained figure, and confirm on the button. |
| `_cluster_clicked` | `(self)` | Add a Clustering node for this particle-type finding. |
| `_clicked` | `(self)` | Add the plot, and confirm on the button. |
