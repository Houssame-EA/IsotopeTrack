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
    from results.canvas.kinds import NODE_KINDS
    from results.canvas.window import CanvasResultsDialog
    owner = QMainWindow()
    owner.sample_particle_data = {"A": particles(300, 1), "B": particles(200, 2)}
    owner.selected_isotopes = {}
    dlg = CanvasResultsDialog(owner)
    yield app, dlg, owner, NODE_KINDS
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


def test_arrays_are_counted_exactly_by_category():
    import numpy as np

    from core.model import SampleStore
    store = SampleStore()
    store.view("data_by_sample")["S1"] = {"56Fe": np.ones(1_000_000, dtype=np.float32)}
    store.view("time_array_by_sample")["S1"] = np.zeros(1_000_000)
    store.view("session_reserve")["S1"] = {"48Ti": np.ones(500_000, dtype=np.float32)}
    store.view("sample_raw_spectrum")["S1"] = {"spectrum": np.zeros(250_000, dtype=np.float32)}
    sizes = memory_probe.sample_memory(store)["S1"]
    assert 12_000_000 <= sizes["signals"] < 12_010_000
    assert 2_000_000 <= sizes["unselected isotopes"] < 2_010_000
    assert 1_000_000 <= sizes["spectrum"] < 1_010_000


def test_signals_count_with_what_they_need_without_zeros():
    import numpy as np

    from core.model import SampleStore
    store = SampleStore()
    store.view("data_by_sample")["S1"] = {"56Fe": np.zeros(8_000_000, dtype=np.float32)}
    assert 1_000_000 <= memory_probe.sample_memory(store)["S1"]["signals"] < 1_010_000


def test_particle_estimate_is_close_to_a_full_count():
    rng = random.Random(3)
    plist = [{"elements": {lab: rng.random() for lab in LABELS[: 1 + i % 3]},
              "start_time": float(i)} for i in range(5000)]
    estimate = memory_probe.estimate_size(plist)
    full = memory_probe.estimate_size(plist, sample_limit=10**9)
    assert abs(estimate - full) / full < 0.05


def test_tables_are_counted_like_lists(canvas):
    from core.model import ParticleTable, SampleStore
    _, dlg, owner, _ = canvas
    before = memory_probe.canvas_snapshot(owner, dlg)
    owner.sample_particle_data = {k: ParticleTable.from_dicts(v)
                                  for k, v in owner.sample_particle_data.items()}
    assert memory_probe.canvas_snapshot(owner, dlg) == before
    store = SampleStore()
    table = owner.sample_particle_data["A"]
    store.view("sample_particle_data")["A"] = table
    assert memory_probe.sample_memory(store)["A"]["particles"] >= table.nbytes() > 0


def test_shared_objects_are_counted_once():
    import numpy as np
    a = np.zeros(100_000)
    assert memory_probe.estimate_size([a, a]) < 1.1 * memory_probe.estimate_size([a])


def test_report_samples_writes_totals_and_largest(caplog):
    import numpy as np

    from core.model import SampleStore

    class Holder:
        samples = SampleStore()

    h = Holder()
    h.samples.view("data_by_sample")["Big"] = {"56Fe": np.ones(3_000_000, dtype=np.float32)}
    h.samples.view("sample_particle_data")["Small"] = particles(100, 1)
    with caplog.at_level(logging.INFO, logger="IsotopeTrack.tools.memory_probe"):
        first, second = memory_probe.report_samples(h, "test")
    assert "2 samples" in first and "signals 12 MB" in first and "rest of the app" in first
    assert second.startswith("Largest samples: Big 12 MB")
    assert first in caplog.text and second in caplog.text


def test_save_and_load_log_the_sample_memory(tmp_path, caplog):
    from pathlib import Path

    from ui.main_window import MainWindow
    from save_export import fast_project_io as fio
    QApplication.instance() or QApplication([])
    fixture = Path(__file__).resolve().parent / "data" / "old_project_v2.itproj"
    w = MainWindow()
    try:
        with caplog.at_level(logging.INFO, logger="IsotopeTrack.tools.memory_probe"):
            fio.load_project_v2(fixture, w)
            fio.save_project_v2(tmp_path / "x.itproj", w, include_reserve=False)
        lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Sample memory")]
        assert len(lines) == 2
        assert "[project loaded]" in lines[0] and "[project saved]" in lines[1]
        assert "2 samples" in lines[0]
    finally:
        w.unsaved_changes = False
        w.close()


def test_views_count_the_buffer_holding_their_data_once():
    import io

    import numpy as np
    buf = io.BytesIO()
    np.savez_compressed(buf, a=np.zeros(1_000_000, dtype=np.float32))
    buf.seek(0)
    loaded = np.load(buf)["a"]
    assert loaded.base is not None
    assert 4_000_000 <= memory_probe.estimate_size(loaded) < 4_010_000
    raw = bytes(8_000_000)
    v1 = np.frombuffer(raw, dtype=np.float64)
    v2 = v1[:10]
    assert 8_000_000 <= memory_probe.estimate_size([v1, v2]) < 8_010_000


def test_loaded_project_signals_are_counted():
    from pathlib import Path

    from ui.main_window import MainWindow
    from save_export import fast_project_io as fio
    QApplication.instance() or QApplication([])
    w = MainWindow()
    try:
        fio.load_project_v2(Path(__file__).resolve().parent / "data" / "old_project_v2.itproj", w)
        per = memory_probe.sample_memory(w.samples)
        for name, sizes in per.items():
            expected = w.data_by_sample[name].nbytes
            expected += w.time_array_by_sample[name].nbytes
            assert sizes["signals"] >= expected, name
    finally:
        w.unsaved_changes = False
        w.close()
