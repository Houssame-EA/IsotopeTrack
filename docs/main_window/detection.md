# `detection.py`

The panel with the detection settings of the open sample and Detect Peaks.

The settings belong to the samples, see :mod:`app.detection`. The table shows
those of the open sample, and what the user changes is stored at once.

---

## Constants

| Name | Value |
|------|-------|
| `ATTENTION_MS` | `1500` |
| `DETECT_TIP` | `'Left-click: detect the isotopes whose settings changed.\…` |

## Classes

### `DetectionPanel` *(extends `FoldableBox`)*

The detection settings of the open sample, and the buttons of the detection.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the panel, still without isotopes. |
| `_group` | `()` | A part of the row above the table, which stays on one line. |
| `_build_search` | `(self)` |  |
| `_build_sigma` | `(self)` |  |
| `_build_single_ion` | `(self, window)` |  |
| `_build_coincidence` | `(self, window)` |  |
| `_build_table` | `(self, window)` |  |
| `_build_buttons` | `(self)` |  |
| `apply_theme` | `(self)` | Use the colours of the current theme. |
| `refresh` | `(self)` | Show the settings of the open sample, after they or its isotopes changed. |
| `_show_rows` | `(self)` | Show the settings as they are stored. |
| `_color_rows` | `(self)` | Mark the isotopes whose peaks are nearly all close to the noise. |
| `_filter_rows` | `(self)` | Show only the isotopes that have the text of the search box in their name. |
| `_setting_edited` | `(self, row, column)` | Keep a setting that the user changed in the table. |
| `show_choices` | `(self)` | Show the sigma, its mode, the coincidence method and the linear-range filter. |
| `use_sigma` | `(self, sigma)` | Use a sigma for the samples, as if the user had typed it. |
| `_sigma_changed` | `(self, sigma)` | Use the sigma of the box, except for isotopes that may have and have their own. |
| `_sigma_mode_changed` | `(self, same_for_all)` | Give all isotopes the same sigma, or let each one have its own. |
| `edit_several` | `(self)` | Let the user change the settings of several isotopes in several samples. |
| `show_all_signals` | `(self)` | Let the user choose signals of several isotopes and samples to look at together. |
| `eventFilter` | `(self, table, event)` | Open the isotope above or below with the arrow keys, and go back to the samples with Shift+Tab. |
| `_show_detect_menu` | `(self, position)` | Show the right-click menu of the Detect Peaks button. |
| `detect_again` | `(self, sample, isotopes=None)` | Detect isotopes of a sample although their settings did not change. |
| `detect` | `(self)` | Detect the isotopes that wait, and show what was found. |
| `update_attention` | `(self)` | Let Detect Peaks blink while an isotope waits for a detection. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_close_to_noise` | `(peaks)` | Whether at least 90 % of 10 or more peaks are hardly above the threshold. |
| `_count` | `(jobs)` | How many isotopes some detection jobs have, over all their samples. |
