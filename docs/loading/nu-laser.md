# `nu_laser.py`

Laser ablation runs of the Nu Vitesse: the lines that the laser drew, and the time of every shot.

---

## Constants

| Name | Value |
|------|-------|
| `INFO` | `'laser.info'` |
| `TRANSIT` | `'TriggerCorrections.dat'` |
| `PULSE` | `np.dtype([('cycle', '<u4'), ('segment', '<u4'), ('acquisi…` |
| `PAUSE` | `1.6` |
| `TWICE` | `0.5` |
| `DEEP` | `3` |
| `NEAR` | `0.1` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `laser_folders` | `(path)` | The folders with the lines of an image in a run folder. |
| `why_no_lines` | `(path)` | Why a folder has no laser line. |
| `read_lines` | `(folder)` | The lines and spots of an image that were measured. A run that was stopped before the first shot has none. |
| `_has_shots` | `(run)` | Whether the laser shot during a run. |
| `_line` | `(line, run, about, folder_name)` | A line from the plan of the laser; None when nothing was planned or shot. |
| `read_transit` | `(folder)` | The time from a shot to its signal that Codaq keeps with the lines, there called Transit 1. |
| `read_cell_gas` | `(folder)` | The flows of the gases in the reaction cell of a measurement. |
| `shot_times` | `(path, run_info, part=0, together=())` | When the laser shot, without the shots before the line. |
| `_once` | `(times)` | The shots without those that the trigger told twice. |
| `read_line` | `(line)` | The signals of a line. |
