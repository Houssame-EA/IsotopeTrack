# `tofwerk_tuning.py`

Instrument settings saved inside a TOFWERK file.

TofPilot stores what the instrument was doing next to the signals: the
plasma, gas flows and lens voltages of the ICP (``ICAP``), the quadrupole,
time-of-flight and detector voltages (``TPS2``), the digitizer, the method,
and the single-ion calibration in use. Each reading has a setpoint, a value
measured several times per second, or both.

The notch filter is part of the quadrupole settings. Each notch excites the
ions around one m/z so that they are lost before the time-of-flight, which
removes the argon and air ions but also the isotopes next to them.

Qt-free. Files from other TOFWERK instruments may miss some groups; only what
is found is returned.

---

## Constants

| Name | Value |
|------|-------|
| `SOURCE` | `'TOFWERK'` |
| `NOTCH_HALF_WIDTH` | `1.0` |
| `_UNITS` | `{'lmin': 'L/min', 'mlmin': 'mL/min', 'degC': '°C', 'Th': …` |
| `_RANGE` | `re.compile('\\s*\\[-?[\\d.]+;-?[\\d.]+\\]\\s*$')` |
| `_UNIT` | `re.compile('\\s*[(\\[]([^()\\[\\]]*)[)\\]]\\s*$')` |
| `_ROLE` | `re.compile('\\s+(monitor\|target)\\s*$')` |
| `_NOTCH_MASS` | `re.compile('^(.*)REXMASSE(\\d+)$')` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_text` | `(value) → str` | Text of an HDF5 attribute, which may be bytes or a one-item array. |
| `_number` | `(value) → float \| None` | Finite float of an HDF5 attribute, or None. |
| `parse_channel` | `(label: str) → tuple[str, str, bool]` | Split the name of a recorded channel. |
| `_read_channels` | `(h5) → dict` | Setpoint and measured value of every recorded channel. |
| `_notches` | `(readings: dict) → list[float]` | m/z of every notch that is on. |
| `analysis_time` | `(h5) → str \| None` | Start of the acquisition as ISO text. |
| `_read_method` | `(h5) → dict` | What was typed or chosen in TofPilot for this run, without empty fields. |
| `_read_digitizer` | `(h5) → dict` | Digitizer name, range, gain and thresholds. |
| `_read_single_ion` | `(h5, started: str \| None) → dict` | The single-ion signal in use, and when and on how many ions it was measured. |
| `_calibration_peaks` | `(h5) → list[str]` | Names of the peaks used for the mass calibration. |
| `read_tofwerk_tuning` | `(path) → dict \| None` | Read the instrument settings of a TOFWERK file. |
| `is_tofwerk_tuning` | `(tuning) → bool` | Whether a sample's tuning comes from a TOFWERK file. |
| `near_notch` | `(mass: float, notches) → bool` | Whether an isotope loses signal to a notch. |
| `notch_blanking` | `(tuning) → dict \| None` | The notches in the form the periodic table uses for Nu blanking. |
| `notch_masses_text` | `(notches) → str` | Mass numbers attenuated by the notches, such as ``'28–32, 34–35, 38–40'``. |
