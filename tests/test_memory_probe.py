"""Memory readings after canvas actions count the particles each side holds."""
import logging
import random

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMainWindow

from tools import memory_probe

LABELS = ["56Fe", "48Ti", "27Al"]


def particles(n, seed):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        el = {lab: rng.lognormvariate(4, 1) for lab in LABELS if rng.random() < 0.7} or {"56Fe": 20.0}
        out.append({"elements": el, "element_mass_fg": {k: v / 50 for k, v in el.items()},
                    "start_time": i * 0.001})
    return out


@pytest.fixture
def canvas():
    app = QApplication.instance() or QApplication([])
    from widget.canvas_widgets import CanvasResultsDialog, _NODE_FACTORIES
    owner = QMainWindow()
    owner.sample_particle_data = {"A": particles(300, 1), "B": particles(200, 2)}
    owner.selected_isotopes = {}
    dlg = CanvasResultsDialog(owner)
    yield app, dlg, owner, _NODE_FACTORIES
    dlg.done(0)


def test_process_memory_is_read():
    mem = memory_probe.process_memory_mb()
    assert mem is not None and mem > 1


def test_snapshot_counts_main_particles_and_node_copies(canvas):
    app, dlg, owner, factories = canvas
    sc = dlg.canvas.scene
    multi = factories["multiple_sample_selector"](owner)
    multi.selected_samples = ["A", "B"]
    multi.selected_isotopes = [{"label": lab, "symbol": lab[2:], "mass": float(lab[:2]), "key": lab}
                               for lab in LABELS]
    sc.add_node(multi, QPointF(0, 0))
    plot = factories["histogram_plot"](owner)
    sc.add_node(plot, QPointF(400, 0))
    sc.add_link(multi, "output", plot, "input")
    app.processEvents()
    snap = memory_probe.canvas_snapshot(owner, dlg)
    assert snap["main"] == 500 and snap["derived"] == 500
    assert snap["nodes"] == 2
    assert snap["held"] == len(plot.input_data["particle_data"]) > 0
    assert snap["copies"] == snap["held"]

    sc.delete_node(sc.node_items[plot])
    app.processEvents()
    assert memory_probe.canvas_snapshot(owner, dlg)["held"] == 0


def test_report_line_reaches_the_log(canvas, caplog):
    app, dlg, owner, factories = canvas
    memory_probe.watch_canvas(dlg)
    with caplog.at_level(logging.INFO, logger="IsotopeTrack.tools.memory_probe"):
        line = memory_probe.report("test")
    assert "main window 500 particles" in line and "[test]" in line
    assert line in caplog.text


def test_listener_is_called_and_a_failing_one_does_not_stop_others():
    from tools.logging_utils import UserActionLogger
    ual = UserActionLogger(logging.getLogger("t"))
    seen = []

    def bad(*_):
        raise RuntimeError("boom")

    ual.add_listener(bad)
    ual.add_listener(lambda t, d: seen.append((t, d)))
    ual.add_listener(bad)
    ual.log_action("DATA_OP", "Added node: X")
    assert seen == [("DATA_OP", "Added node: X")]
