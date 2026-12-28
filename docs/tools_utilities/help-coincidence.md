# `help_coincidence.py`

The page "Coincidence" of the Detection Methods window.

It shows real events, and what both methods of the app make of them. The
decisions come from the code of the detection, not from this page.

---

## Constants

| Name | Value |
|------|-------|
| `DWELL_MS` | `DWELL_S * 1000.0` |
| `COLORS` | `('#2f8be6', '#f47230', '#00a383')` |
| `RAISED` | `str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')` |
| `STEPS` | `('<b>Overlap</b> puts two peaks in one particle when they…` |
| `EQUATIONS` | `('Overlap:  shared time / time of the shorter peak  ≥  pe…` |
| `NOTE` | `'Some elements always come a little earlier (Pb, Bi) or l…` |

## Classes

### `CoincidenceVisualizer` *(extends `QWidget`)*

Explanation, a choice of real events, and what each method decides.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the page. |
| `_build_result` | `(self)` | The decisions and the signal of the event. |
| `redraw` | `(self, *_)` | Show the chosen event and what the methods make of it. |
| `_show_decisions` | `(self, event, chosen, distance)` | Say how many particles each method makes, and whether that is right. |
| `_draw_signal` | `(self, event, centres)` | Draw the peaks with their integrated part and their centres. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `written` | `(isotope)` | Name of an isotope with a raised mass number, ``"56Fe"`` as ⁵⁶Fe. |
| `overlap_of` | `(event)` | Part of the shorter peak that the first two peaks of an event share. |
| `centres_of` | `(event)` | Centre of each peak of an event, in dwells. |
| `rule_of` | `(event)` | What was learned from the samples of an event, None when nothing was. |
| `allowed_between` | `(rule, one, other)` | The distances at which two isotopes are one particle, in ms. |
| `particles_in` | `(event, method, percentage)` | Number of particles that a method of the app makes of an event. |
| `_say` | `(count)` |  |
