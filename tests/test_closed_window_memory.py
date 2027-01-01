"""A closed window lets go of its project, also while another window stays open."""
from __future__ import annotations

import gc
import threading
import weakref

import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QTimer
from PySide6.QtTest import QTest

from results.canvas.kinds import NODE_KINDS


def canvas_with_a_plot(window):
    """Open the results and put a sample with a histogram on the canvas."""
    window.show_results()
    scene = window.canvas_results_dialog.canvas.scene
    sample = NODE_KINDS["sample_selector"](window)
    sample.selected_sample = window.samples.names()[0]
    sample.selected_isotopes = [{"label": "56Fe", "symbol": "Fe", "mass": 55.935, "key": "Fe-55.935"}]
    scene.add_node(sample, QPointF(0, 0))
    plot = NODE_KINDS["histogram_plot"](window)
    scene.add_node(plot, QPointF(300, 0))
    scene.add_link(sample, "output", plot, "input")
    assert plot.input_data["particle_data"]
    return scene


def test_a_closed_window_is_freed_while_another_one_is_open(new_window, monkeypatch):
    """The canvas kept the window and the particles of the closed project until the app was quit."""
    from ui.main_window import MainWindow
    monkeypatch.setattr("ui.results_canvas.maybe_prompt_dilution", lambda window: None)
    closed, stays = MainWindow(), new_window()
    for window in (closed, stays):
        window.project_manager.load_project("tests/data/old_project_v2.itproj")
        window.detect_particles()
        canvas_with_a_plot(window)
        window.unsaved_changes = False
    scene = closed.canvas_results_dialog.canvas.scene
    held = {"window": weakref.ref(closed), "canvas": weakref.ref(scene),
            "node": weakref.ref(scene.workflow_nodes[1]), "drawn node": weakref.ref(next(iter(scene.node_items.values())))}
    closed.close()
    del closed, scene, window
    for _ in range(3):
        QTest.qWait(30)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        gc.collect()
    assert [name for name, ref in held.items() if ref() is not None] == []
    assert stays.canvas_results_dialog.canvas.scene.workflow_nodes[1].input_data["particle_data"]


def test_steps_that_wait_do_not_begin_in_a_closed_window():
    """The search for warnings waits while the app is busy, and its window can be closed meanwhile."""
    from ui.warnings.steps import InSteps
    parent, begun = QObject(), []
    steps = InSteps(parent, lambda: begun.append(True) or iter(()), begun.append, lambda: None)
    shiboken6.delete(parent)
    steps._begin()
    assert begun == []


def test_a_closed_canvas_can_be_taken_away_in_another_thread(new_window, monkeypatch):
    """Python cleaned it up while a calculation ran, and Qt crashed on a timer that was still running."""
    monkeypatch.setattr("ui.results_canvas.maybe_prompt_dilution", lambda window: None)
    window = new_window()
    window.project_manager.load_project("tests/data/old_project_v2.itproj")
    window.detect_particles()
    canvas_with_a_plot(window)
    scene = window.canvas_results_dialog.canvas.scene
    timers = [part for owner in (scene, *scene.node_items.values()) for part in vars(owner).values()
              if isinstance(part, QTimer)]
    for timer in timers:
        timer.start()
    gone = []
    scene.destroyed.connect(lambda: gone.append(threading.current_thread() is threading.main_thread()))
    window.results_canvas.close()
    assert len(timers) > 4 and not any(shiboken6.isValid(timer) and timer.isActive() for timer in timers)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert gone == [True], "Qt deletes the canvas itself, in the main thread"
