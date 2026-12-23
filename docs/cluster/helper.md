# `helper.py`

Run slow clustering work in a helper process that Stop can end at once.

A fit inside scikit-learn is one long call that a thread cannot interrupt, so
Stop used to wait for the fit in progress. The same fit run in a separate
process can be ended instantly: the process is killed, its memory is freed at
once, and the app carries on exactly as before the run started.

The helper runs the app's own fitting code
(:meth:`results.cluster.dialog.ClusteringDisplayDialog._fit_one` and
:func:`results.cluster.prep.apply_reduction`) with the same settings and data,
so results are the same as fitting in the app. Each fit sends back the labels
and the fitted model, which the ③ Clusters tab reads.

Fits and validity indices of one job usually share the same particle matrix,
so it is sent once and the helper keeps it; later requests refer to it with
``SAME_DATA`` instead of sending it again.

One helper is kept ready in the background, so a run does not wait for a new
process to start; after Stop a fresh one is started straight away. Processes
are started with ``spawn`` (fork is unsafe with Qt on macOS), and the packaged
app supports them through ``multiprocessing.freeze_support()`` in ``Run.py``.

---

## Constants

| Name | Value |
|------|-------|
| `POLL_SECONDS` | `0.05` |
| `READY_TIMEOUT` | `120.0` |
| `SAME_DATA` | `'__same_data__'` |

## Classes

### `StopRequested` *(extends `BaseException`)*

Raised when the user presses Stop.

A ``BaseException`` so the many ``except Exception`` blocks around single
fits let it through: the job stops instead of carrying on with the next
fit or reporting a half-finished result.

### `HelperFailed` *(extends `RuntimeError`)*

The helper process ended or reported an error.

### `Helper`

One helper process and the app's end of its pipe.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `_pack` | `(self, data)` | Send the matrix once; later requests with the same array refer to it. |
| `fit` | `(self, name, k, data, cfg, stop_event=None)` | Fit one algorithm in the helper. |
| `metric` | `(self, key, data, labels, stop_event=None, drop_noise=False)` | Compute one validity index in the helper. |
| `reduce` | `(self, method, matrix, params, stop_event=None, **kw)` | Run t-SNE, UMAP or PCA in the helper. |
| `som` | `(self, k, data, cfg, stop_event=None)` | Train the app's SOM and cluster its neurons in the helper. |
| `sweep_fit` | `(self, algo, params, data, stop_event=None, cfg=None, capture=None)` | Fit one sweep pipeline with :func:`results.cluster.tools.run_algorithm`. |
| `embed` | `(self, xs, projection, n_dims, params, stop_event=None)` | Compute a ③ Clusters display projection with :func:`results.cluster.live._embed`. |
| `alive` | `(self)` | Whether the process is still running. |
| `_receive` | `(self, stop_event, timeout=None)` | Wait for the helper's next message, ending it if Stop is pressed. |
| `call` | `(self, kind, payload, stop_event=None)` | Run one request in the helper and return its result. |
| `kill` | `(self)` | End the process at once. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_child_main` | `(conn)` | Serve fit and reduction requests until the app closes the pipe. |
| `warm` | `()` | Start a helper in the background if none is ready. |
| `acquire` | `()` | Take the ready helper (or start one) and start the next spare. |
| `release` | `(h)` | Give a helper back after a job: keep it as the spare, or end it. |
