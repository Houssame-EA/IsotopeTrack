# `te_detection.py`

Detecting the particles that a transport rate is calculated from.

The windows of the number and the mass method detect their samples here. A time
range that is left out on the plot counts for its whole sample: neither its
particles nor its time are used.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `detect_sample` | `(peak_detector, signal, time_array, params, regions=())` | Detect the particles of a sample outside the time ranges that are left out. |
