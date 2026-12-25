# `worker_pool.py`

Stop joblib's worker processes when the app closes.

---

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `stop_worker_pool` | `()` | Shut down joblib's pool of worker processes, if one was ever started. |
