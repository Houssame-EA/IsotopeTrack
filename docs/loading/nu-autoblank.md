# `nu_autoblank.py`

What the autoblanker of a Nu Vitesse closed, and when.

The autoblanker protects the detector. When too many ions of a mass arrive, it
closes a window of masses around it, and opens it again after a fixed number of
acquisitions, ``NumUntripAcquisitions`` in the method. The ``.autob`` files of a
run have both as events. The edges of the windows are times of flight; the mass
calibration of the blanker makes m/z of them.

---

## Constants

| Name | Value |
|------|-------|
| `TICK_NS` | `1.25` |

## Classes

### `Closed` *(extends `NamedTuple`)*

A window of masses that was closed for a while.

Attributes:
    cycle (int): Cycle of the run.
    first (int): First point of the cycle that was not measured completely.
    end (int): The point after the last one.
    low (float): Lowest m/z of the window.
    high (float): Highest m/z.

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `edges_to_windows` | `(edges_ns, start_coef, end_coef)` | Blanked m/z windows from a list of blanker edge times. |
| `subtract_windows` | `(windows, remove)` | Parts of ``windows`` not covered by any window in ``remove``. |
| `closed_windows` | `(events, accumulations, start_coef, end_coef, lengths)` | The windows that were closed during a run. |
