# `info_tofwerk.py`

Method Information cards of a TOFWERK sample.

Shows the settings read by :mod:`loading.tofwerk_tuning` with the same cards
as a Nu sample. A row or card is left out when the file does not have it.

---

## Constants

| Name | Value |
|------|-------|
| `PLASMA_GASES` | `(('Plasma', (('RF power', 'ICAP/Plasma Power'),)), ('Gas …` |
| `ION_OPTICS` | `(('', (('Extraction lens 2', 'ICAP/Extraction Lens 2'), (…` |
| `CELL` | `(('Cell gas', (('Cell gas 1', 'ICAP/CCT1 Flow'), ('Cell g…` |
| `FLIGHT` | `(('Pulser', (('TOF pulse', 'TPS2/PULSERA_TOFPULSE'), ('Re…` |
| `VACUUM` | `(('', (('Interface pressure', 'ICAP/Interface Pressure'),…` |
| `STABILITY` | `(('RF power', 'ICAP/Plasma Power'), ('Nebulizer gas', 'IC…` |
| `_SUPERSCRIPT` | `str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')` |

## Classes

### `_Builder`

Adds the cards of one TOFWERK sample to the Method Information window.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, dialog)` |  |
| `build` | `(self)` | Add every card the file has something for. |
| `insert` | `(self, card)` | Show a card, unless it has no rows. |
| `table` | `(self, title, sections)` | Card with one row per reading: setpoint / measured value. |
| `acquisition` | `(self)` | Summary bar and acquisition card. |
| `masses` | `(self)` | Mass range and calibration peaks. |
| `method` | `(self)` | What was chosen or typed in TofPilot. |
| `notch_filter` | `(self)` | Notches of the quadrupole and the isotopes they attenuate. |
| `detector` | `(self)` | Detector voltage and digitizer. |
| `single_ion` | `(self)` | Single-ion signal in use and the age of its measurement. |
| `stability` | `(self)` | Lowest and highest measured value of the main readings. |
| `everything_else` | `(self)` | Readings not shown above, under the names TofPilot gives them. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_tofwerk_run` | `(run_info) → bool` | Whether a sample's run information comes from a TOFWERK file. |
| `value_text` | `(value: float) → str` | One value, with powers of ten for very small ones such as pressures. |
| `range_text` | `(low: float, high: float) → str` | Lowest and highest value with the same number of decimals. |
| `reading_text` | `(entry: dict) → str` | Setpoint and measured value as one text. |
| `notched_elements` | `(masses, notches) → tuple[list[str], list[str]]` | Elements that lose all or some of their isotopes to the notch filter. |
| `build_tofwerk_cards` | `(dialog)` | Fill the Method Information window for a TOFWERK sample. |
