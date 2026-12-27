"""The model side of the chat window: choosing, starting, changing and freeing it."""
from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
import time

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QDialog, QMessageBox

from results.ai.effort import effort_of
from results.ai.memory import fit, mlx_model_folder, system_memory
from results.ai.model_menu import short_name
from results.ai.servers import (
    MLX_BASE,
    OLLAMA_BASE,
    fetch_ollama_models,
    fetch_openai_models,
    install_server_shutdown_hooks,
    mlx_server_command,
    pids_listening_on,
    port_of,
    register_launched_server,
    shutdown_launched_servers,
    terminate_pids,
    unload_ollama_model,
)
from results.ai.settings import BackendDialog
from results.ai.streaming import ProbeWorker
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.ai.model_side")


def _settings():
    """QSettings: Where the last model and effort are kept."""
    return QSettings("IsotopeTrack", "IsotopeTrack")


def runs_here(cfg):
    """Whether the chosen model runs on this computer.

    Args:
        cfg (dict): The settings of the model.

    Returns:
        bool: False for a server with another address.
    """
    host = {'mlx': cfg.get('mlx_host') or MLX_BASE, 'custom': cfg.get('custom_base_url') or ''}.get(
        cfg.get('backend'), OLLAMA_BASE).lower()
    return any(name in host for name in ('localhost', '127.0.0.1', '[::1]', '0.0.0.0'))


def _last_line(file):
    """str: The last line that a program wrote to a file, empty when there is none."""
    try:
        file.seek(0)
        lines = file.read().decode('utf-8', 'replace').strip().splitlines()
        return lines[-1].strip()[:300] if lines else ''
    except (AttributeError, OSError, ValueError):
        return ''


def _free_other_model(before, now):
    """Free the memory of the model that was used before. Runs in a thread, because a server can be slow.

    Args:
        before (dict): The settings until now.
        now (dict): The new ones.
    """
    if before.get('backend') == 'ollama' and before.get('model'):
        unload_ollama_model(before['model'])
    elif before.get('backend') == 'mlx' and now.get('backend') != 'mlx':
        shutdown_launched_servers()


class ModelSide:
    """The methods of :class:`results.ai.dialog.AIChatDialog` that care for the model.

    They use its settings ``_cfg``, those for the next question ``_next_cfg``,
    and ``_loading``, which is a dict while a model starts.
    """

    def _arm_idle_timer(self):
        """Start the countdown after which the model's memory is freed."""
        minutes = int(self._cfg.get('idle_unload_min', 10) or 0)
        if minutes > 0 and self._cfg.get('model') and self._cfg.get('backend') in ('ollama', 'mlx'):
            self._idle_timer.start(minutes * 60_000)

    def _on_idle_timeout(self):
        """Free the model's memory after the idle time, unless work is still running."""
        if self._working:
            self._arm_idle_timer()
            return
        minutes = int(self._cfg.get('idle_unload_min', 10) or 0)
        self._free_model_memory(f"after {minutes} minutes without questions")

    def _free_model_memory(self, reason=''):
        """Unload the model so its memory goes back to other programs.

        Ollama unloads at once and loads the model again on the next request.
        An MLX server is stopped only when this app started it; it is started
        again automatically on the next question.

        Args:
            reason (str): Shown in the status line, e.g. "after 10 minutes without questions".

        Returns:
            bool: True when memory was freed.
        """
        self._idle_timer.stop()
        backend, model = self._cfg.get('backend'), self._cfg.get('model', '')
        freed = False
        try:
            if backend == 'ollama' and model:
                freed = unload_ollama_model(model, OLLAMA_BASE)
            elif backend == 'mlx':
                freed = shutdown_launched_servers() > 0
        except Exception:
            _itk_log.exception("Could not free the model's memory")
        if freed:
            self._unloaded = True
            _itk_log.info("Freed the memory of %s %s", backend, reason)
            try:
                self._set_dot('text_tertiary')
                self._status.setText(f"{model.split('/')[-1]} · unloaded {reason}".strip()
                                     + " — reloads on your next question")
            except RuntimeError:
                pass
        return freed

    def _mlx_needs_start(self):
        """Whether the chosen MLX model is on this computer but its server is not running.

        Returns:
            bool: True when the server should be started before asking.
        """
        if self._cfg.get('backend') != 'mlx':
            return False
        model = self._cfg.get('model', '')
        if not model or not mlx_model_folder(model):
            return False
        host = self._cfg.get('mlx_host') or MLX_BASE
        return not fetch_openai_models(host, timeout=1.5)[1]

    def _start_mlx_then(self, action, waiting=None):
        """Start the MLX server for the chosen model, then run *action* once it answers.

        Args:
            action (callable): What to do when the model is loaded, e.g. send the question.
            waiting (Waiting | None): The question that needs it; it is put back when the model does not start.
        """
        model = self._cfg.get('model', '')
        host = self._cfg.get('mlx_host') or MLX_BASE
        cmd = mlx_server_command(model, port_of(host))
        if not cmd:
            self._not_started("mlx_lm is not installed — run: pip install mlx-lm", waiting)
            return
        try:
            told = tempfile.TemporaryFile()
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=told)
            register_launched_server(proc)
            install_server_shutdown_hooks()
        except Exception as e:
            _itk_log.exception("Could not start the MLX server")
            self._not_started(f"Could not start the model: {e}", waiting)
            return
        self._user_stopped = False
        self._busy(f"Loading {short_name(model)}…")
        self._loading = {'deadline': time.monotonic() + 300, 'action': action, 'host': host,
                         'proc': proc, 'told': told, 'waiting': waiting}
        QTimer.singleShot(1500, lambda state=self._loading: self._poll_loading(state))

    def _not_started(self, why, waiting=None):
        """Say why the model did not start, and keep the question."""
        self._loading = None
        self._show_error(why)
        if waiting is not None:
            self._put_back(waiting)
        self._queue.hold()
        self._idle()

    def _poll_loading(self, state=None):
        """Wait for the MLX server to answer, then continue with the pending action.

        Args:
            state (dict | None): The start that is waited for; the present one when None.
        """
        state = state or self._loading
        if state is None or self._loading is not state or self._user_stopped:
            return
        proc = state.get('proc')
        if proc is not None and proc.poll() is not None:
            self._not_started("The model server stopped while it was loading: "
                              + (_last_line(state.get('told')) or f"exit code {proc.returncode}")
                              + ". Check that the model fits in memory.", state.get('waiting'))
            return
        if fetch_openai_models(state['host'], timeout=1.5)[1]:
            self._loading = None
            self._unloaded = False
            self._set_dot('success_dot')
            self._status.setText(f"MLX: {short_name(self._cfg.get('model', ''))}")
            state['action']()
            return
        if time.monotonic() > state['deadline']:
            self._not_started("The model did not load in time. Check that it fits in memory, "
                              "or start it from the Model settings.", state.get('waiting'))
            return
        QTimer.singleShot(1500, lambda: self._poll_loading(state))

    def _mark_reloaded(self):
        """Turn the status back to connected once a freed model is used again."""
        if getattr(self, '_unloaded', False):
            self._unloaded = False
            backend, model = self._cfg.get('backend', ''), self._cfg.get('model', '')
            self._set_dot('success_dot')
            self._status.setText(f"{'Ollama' if backend == 'ollama' else 'MLX'}: {model.split('/')[-1]}")

    def _open_settings(self):
        """Open the backend settings and apply the chosen model."""
        d = BackendDialog(self._cfg, self)
        result = d.exec()
        chosen = d.get_config() if result == QDialog.Accepted else None
        release_window(d)
        if chosen is not None:
            self._change_cfg(chosen)

    def _pick_model(self, model):
        """Take a model of the small menu.

        Args:
            model (dict): One of :func:`results.ai.model_menu.find_models`.
        """
        cfg = {**self._newest_cfg, 'backend': model['backend'], 'model': model['model'], 'model_ctx': model['context']}
        if (cfg['backend'], cfg['model']) == (self._newest_cfg.get('backend'), self._newest_cfg.get('model')):
            return
        total, available = system_memory()
        verdict = fit(model['bytes'], total, available)
        if verdict['level'] == 'too_big' and QMessageBox.question(
                self, "Model may not fit", verdict['text'] + "\n\nUse it anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._change_cfg(cfg)

    def _pick_effort(self, name):
        """Take another effort.

        Args:
            name (str): One of :data:`results.ai.effort.EFFORTS`.
        """
        self._change_cfg({**self._newest_cfg, 'effort': name})

    @property
    def _newest_cfg(self):
        """The settings that the next question gets."""
        return self._next_cfg or self._cfg

    def _change_cfg(self, cfg):
        """Use other settings, from the next question on when the model works.

        Args:
            cfg (dict): All settings.
        """
        if self._working:
            self._next_cfg = cfg
            self._show_cfg()
        else:
            self._use_cfg(cfg)

    def _show_cfg(self):
        """Show the model and the effort beside the question."""
        self._model_pick.show_cfg(self._cfg, self._next_cfg)
        self._effort_pick.show_cfg(self._newest_cfg)

    def _use_cfg(self, cfg):
        """Use other settings now, and free the memory of a model that is no longer used.

        Args:
            cfg (dict): All settings.
        """
        before, self._cfg = self._cfg, cfg
        self._sys_cache.clear()
        self._autoconfigured = True
        store = _settings()
        store.setValue("ai/effort", effort_of(cfg).name)
        if cfg.get('backend') in ('ollama', 'mlx') and cfg.get('model'):
            store.setValue("ai/last_model", [cfg['backend'], cfg['model']])
        other = (before.get('backend'), before.get('model')) != (cfg.get('backend'), cfg.get('model'))
        if other:
            self._unloaded = False
            threading.Thread(target=_free_other_model, args=(before, cfg), daemon=True).start()
            self._tell_model()
        self._update_sug(self.current_data)

    def _tell_model(self):
        """Show the model in use at the top, and in a conversation that began already."""
        backend, model = self._cfg.get('backend'), self._cfg.get('model') or self._cfg.get('custom_model')
        if (backend == 'custom' and self._cfg.get('custom_base_url')) or (backend in ('ollama', 'mlx') and model):
            title = {'ollama': "Ollama", 'mlx': "MLX", 'custom': "Custom API"}[backend]
            self._set_connected_status(f"{title}: {short_name(model) or self._cfg.get('custom_base_url')}")
            self._tell(f"Now answering: **{short_name(model) or title}**")
        else:
            self._set_dot('error_dot')
            self._status.setText("Not connected")

    def _models_found(self, models):
        """Take note of how much text the model in use can take."""
        for model in models:
            if (model['backend'], model['model']) == (self._cfg.get('backend'), self._cfg.get('model')) and model['context']:
                self._cfg['model_ctx'] = model['context']

    def _start_autodetect(self):
        """Probe loopback for a running model server and self-configure, so the
        user can start chatting without opening settings."""
        if self._probe is not None and self._probe.isRunning():
            return
        self._finder.look(self._cfg.get('mlx_host', MLX_BASE))
        try:
            last = _settings().value("ai/last_model") or ('', '')
            self._probe = ProbeWorker(self._cfg.get('mlx_host', MLX_BASE), preferred=last)
            self._probe.ready.connect(self._on_autodetect)
            self._probe.info.connect(self._on_autodetect_info)
            self._probe.start()
        except Exception:
            _itk_log.exception("Handled exception in _start_autodetect")

    def _on_autodetect(self, backend, model, label):
        """Apply a detected backend unless the user already picked one."""
        if self._autoconfigured or self._cfg.get('model'):
            return
        self._autoconfigured = True
        self._cfg['backend'] = backend
        self._cfg['model'] = model
        _itk_log.info("Auto-detected model server: %s", label)
        self._set_connected_status(label)
        self._update_sug(self.current_data)

    def _on_autodetect_info(self, msg):
        """Show a hint from the server probe.

        Args:
            msg (str): The hint.
        """
        if not self._autoconfigured:
            self._status.setText(msg)

    def _eject_model(self):
        """Free the memory held by the model currently loaded.

        Ollama is asked to evict the model. For MLX the server itself holds the
        weights, so a server this app started is stopped outright, and one the
        user started is only stopped after they confirm.
        """
        if self._working:
            self._do_stop()
        backend = self._cfg.get('backend', '')
        model = self._cfg.get('model', '')
        if backend == 'ollama':
            if unload_ollama_model(model):
                self._add_ai(f"✓ Ejected `{model}` — Ollama released its memory.")
            else:
                self._add_ai("⚠ Could not eject the model — is Ollama still running?")
            return

        if backend != 'mlx':
            self._add_ai("ℹ Nothing to eject — a remote API holds no local memory.")
            return

        if shutdown_launched_servers():
            self._add_ai("✓ Ejected — the MLX server this app started was stopped. It starts again with your next question.")
            self._set_unloaded_status()
            return

        host = self._cfg.get('mlx_host', MLX_BASE)
        pids = pids_listening_on(port_of(host))
        if not pids:
            self._add_ai("ℹ No MLX server found on " + host)
            return
        answer = QMessageBox.question(
            self, "Eject model",
            f"An MLX server this app did not start is running on {host} "
            f"(pid {', '.join(str(p) for p in pids)}).\n\n"
            "Stop it and free its memory?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        terminate_pids(pids)
        self._add_ai("✓ Ejected — the MLX server was stopped and its memory freed.")
        self._set_unloaded_status()

    def _set_unloaded_status(self):
        """Show that the model is not in memory. It stays chosen, and loads again with the next question."""
        self._unloaded = True
        self._set_dot('text_tertiary')
        self._status.setText(f"{short_name(self._cfg.get('model', ''))} · unloaded")

    def _set_connected_status(self, label):
        """Turn the header indicator green and show the active backend label.

        Args:
            label (str): Human-readable backend description, e.g. ``Ollama · x``.
        """
        try:
            self._set_dot('success_dot')
            self._status.setText(label)
        except Exception:
            _itk_log.exception("Handled exception in _set_connected_status")

    def _ensure_backend_ready(self):
        """Detect a local server on demand when nothing is configured yet.

        Called before sending so a server the user started after opening the
        assistant is picked up instead of bouncing them into settings.

        Returns:
            bool: True when a usable backend is configured.
        """
        backend = self._cfg.get('backend', '')
        if backend == 'mlx' and self._cfg.get('model'):
            return True
        if backend == 'custom' and self._cfg.get('custom_base_url'):
            return True
        if backend == 'ollama' and self._cfg.get('model'):
            return True

        models, _, _ = fetch_ollama_models(timeout=3)
        if models:
            self._cfg['backend'] = 'ollama'
            self._cfg['model'] = models[0]
            self._autoconfigured = True
            self._set_connected_status(f"Ollama: {models[0]}")
            self._update_sug(self.current_data)
            return True

        host = self._cfg.get('mlx_host', MLX_BASE)
        ids, reachable, _ = fetch_openai_models(host, timeout=3)
        if reachable:
            self._cfg['backend'] = 'mlx'
            self._cfg['model'] = ids[0] if ids else ''
            self._autoconfigured = True
            label = ids[0].split('/')[-1] if ids else 'loaded model'
            self._set_connected_status(f"MLX: {label}")
            self._update_sug(self.current_data)
            return True
        return False
