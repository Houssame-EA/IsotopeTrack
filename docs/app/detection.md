# `detection.py`

Detecting the particles of a project's samples.

Every isotope of every sample has its own settings, see
:mod:`core.detection.settings`. An isotope whose settings or exclusion regions
are not those of its last detection waits for the next one: :func:`waiting`
finds them and :func:`detect` goes through them. Nothing is read from what the
window shows; the open sample is a sample like the others.

---

## Constants

| Name | Value |
|------|-------|
| `MAX_SAMPLES_AT_ONCE` | `8` |
| `NOT_INCLUDED` | `{'threshold': 0, 'background': 0, 'LOD_counts': 0, 'LOD_M…` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `add_settings` | `(window, sample)` | Give the default settings to the selected isotopes that have none in a sample. |
| `_first_settings` | `(window, others)` | The settings of an isotope that has none yet. It is split like the others of its sample. |
| `choose_alphas` | `(window, sample, isotopes)` | Put the alpha that the automatic method takes in the settings, to show it. |
| `measured` | `(window, sample)` | The selected isotopes that a sample was measured with. |
| `included` | `(window, sample)` | The isotopes of a sample that the user does not leave out. |
| `change_settings` | `(window, sample, isotope, values)` | Change detection settings of an isotope in a sample. |
| `is_own_sigma` | `(window, sigma)` | Whether the sigma of an isotope is another one than that of all isotopes. |
| `use_sigma` | `(window, sigma, keep_own=False)` | Use one sigma for all isotopes of all samples. |
| `_regions` | `(window, sample, isotope)` |  |
| `_hash` | `(window, sample, isotope)` |  |
| `signal_of` | `(window, sample, isotope)` | The signal in which the particles of an isotope are searched. |
| `waiting` | `(window)` | The isotopes that wait for a detection. |
| `mark` | `(window, sample, isotopes)` | Make isotopes wait for a detection although their settings did not change. |
| `detect` | `(window, jobs, progress=lambda done: None)` | Detect isotopes, several samples at a time, and apply the linear-range filter. |
| `_detect` | `(window, jobs, progress)` | Go through the jobs, and keep the peaks of each sample. |
| `_searches` | `(window, sample, isotopes)` | What is needed to find the particles of a sample, read from the window. |
| `_keep` | `(window, sample, isotopes, searches, found)` | Give a sample what was detected in it, in place of its earlier peaks. |
| `build_particles` | `(window, sample)` | Put the peaks of a sample together into particles with their amounts, after its peaks changed. |
| `build_all` | `(window, samples, progress=lambda done: None)` | Put the peaks of samples together into particles, after several changed. |
| `use_coincidence` | `(window, method, percentage, progress=lambda done: None)` | Put peaks together in another way, and do so in all samples. |
| `clear` | `(window, samples)` | Forget what was detected in samples whose signals changed. |
| `drop_isotopes` | `(window, names, progress=lambda done: None)` | Forget what was detected of isotopes that are not selected any more. |
| `update_opened_project` | `(window)` | Bring what an older version saved in a project up to date. |
