# `typed_texts.py`

The titles and axis labels that the user typed over those of a figure.

A double-click on a title or a label opens its editor. What the user types is
kept in the settings of the figure, for each of its plots, under
``custom_titles`` and ``custom_axis_labels``. The key of a plot does not depend
on how things are called at the moment:

- ``"combined:…"``: a plot with everything, such as ``"combined:single"``,
- ``"sample:NAME"``: the plot of a sample,
- ``"element:ISOTOPE"``: the plot of an isotope.

Version 1.15 keeps the labels of some figures without a key, under
``inline_axis_text``, for a figure with one plot. They are read and written too.

---

## Constants

| Name | Value |
|------|-------|
| `AXES` | `('bottom', 'left')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `combined_key` | `(multi, kind='multi')` | The key of a plot with everything. |
| `sample_key` | `(name)` | The key of the plot of a sample. |
| `element_key` | `(name)` | The key of the plot of an isotope or of a group. |
| `title_of` | `(config, key, default='')` | The title of a plot: the one that the user typed, else *default*. |
| `show_title` | `(plot, config, key, default='')` | Write the title of a plot, and keep the one that the user types over it. |
| `_write_title` | `(plot, config, title)` | Write a title, with room for it; without one, a strip is left for a double-click. |
| `show_axis_labels` | `(plot, config, key, bottom='', left='', units=None, style=None)` | Write the labels of a plot, and keep those that the user types over them. |
| `_typed_labels` | `(config, key)` | The labels that the user typed for a plot, by axis. |
| `_keep_label` | `(config, key, axis, text, unit)` | Keep a label that the user typed; an empty one brings back that of the figure. |
| `_with` | `(labels, axis, label)` | The labels with that of one axis put in, or taken out for None. |
| `_typed` | `(config, kind)` | What the user typed, by plot; an empty dictionary for anything else. |
