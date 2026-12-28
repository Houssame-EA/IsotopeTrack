# `model_side.py`

The model side of the chat window: choosing, starting, changing and freeing it.

---

## Classes

### `ModelSide`

The methods of :class:`results.ai.dialog.AIChatDialog` that care for the model.

They use its settings ``_cfg``, those for the next question ``_next_cfg``,
and ``_loading``, which is a dict while a model starts.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_arm_idle_timer` | `(self)` | Start the countdown after which the model's memory is freed. |
| `_on_idle_timeout` | `(self)` | Free the model's memory after the idle time, unless work is still running. |
| `_free_model_memory` | `(self, reason='')` | Unload the model so its memory goes back to other programs. |
| `_mlx_needs_start` | `(self)` | Whether the chosen MLX model is on this computer but its server is not running. |
| `_start_mlx_then` | `(self, action, waiting=None)` | Start the MLX server for the chosen model, then run *action* once it answers. |
| `_not_started` | `(self, why, waiting=None)` | Say why the model did not start, and keep the question. |
| `_poll_loading` | `(self, state=None)` | Wait for the MLX server to answer, then continue with the pending action. |
| `_mark_reloaded` | `(self)` | Turn the status back to connected once a freed model is used again. |
| `_open_settings` | `(self)` | Open the backend settings and apply the chosen model. |
| `_pick_model` | `(self, model)` | Take a model of the small menu. |
| `_pick_effort` | `(self, name)` | Take another effort. |
| `_newest_cfg` | `(self)` | The settings that the next question gets. |
| `_change_cfg` | `(self, cfg)` | Use other settings, from the next question on when the model works. |
| `_show_cfg` | `(self)` | Show the model and the effort beside the question. |
| `_use_cfg` | `(self, cfg)` | Use other settings now, and free the memory of a model that is no longer used. |
| `_tell_model` | `(self)` | Show the model in use at the top, and in a conversation that began already. |
| `_models_found` | `(self, models)` | Take note of how much text the model in use can take. |
| `_start_autodetect` | `(self)` | Probe loopback for a running model server and self-configure, so the |
| `_on_autodetect` | `(self, backend, model, label)` | Apply a detected backend unless the user already picked one. |
| `_on_autodetect_info` | `(self, msg)` | Show a hint from the server probe. |
| `_eject_model` | `(self)` | Free the memory held by the model currently loaded. |
| `_set_unloaded_status` | `(self)` | Show that the model is not in memory. It stays chosen, and loads again with the next question. |
| `_set_connected_status` | `(self, label)` | Turn the header indicator green and show the active backend label. |
| `_ensure_backend_ready` | `(self)` | Detect a local server on demand when nothing is configured yet. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` | QSettings: Where the last model and effort are kept. |
| `runs_here` | `(cfg)` | Whether the chosen model runs on this computer. |
| `_last_line` | `(file)` | str: The last line that a program wrote to a file, empty when there is none. |
| `_free_other_model` | `(before, now)` | Free the memory of the model that was used before. Runs in a thread, because a server can be slow. |
