"""Older projects keep loading the same while the data structures change.

``tests/data/old_project_v2.itproj`` was saved, and
``old_project_v2_expected.pkl`` recorded right after loading it, by the code
from before the per-sample data moved into ``Sample`` objects (see
``tests/data/make_old_project_fixture.py``). These tests load that project
with the current code and check that the main window ends up in the same
state, also after saving it again.
"""
import pickle
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(DATA))

from make_old_project_fixture import snapshot

PROJECT = DATA / "old_project_v2.itproj"
EXPECTED = DATA / "old_project_v2_expected.pkl"

PLAIN_TYPES = (dict, list, tuple, set, frozenset, str, bytes, int, float, bool,
               complex, type(None), np.ndarray, np.generic)


def assert_same(a, b, path="state"):
    """Compare two plain values, arrays included, and name the first difference."""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        assert isinstance(a, np.ndarray) and isinstance(b, np.ndarray), path
        assert a.dtype == b.dtype and a.shape == b.shape, path
        assert np.array_equal(a, b, equal_nan=a.dtype.kind == "f"), path
        return
    if isinstance(a, dict):
        assert isinstance(b, dict), path
        assert list(a) == list(b), f"{path}: keys {list(a)} != {list(b)}"
        for k in a:
            assert_same(a[k], b[k], f"{path}[{k!r}]")
        return
    if isinstance(a, (list, tuple)):
        assert type(a) is type(b) and len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            assert_same(x, y, f"{path}[{i}]")
        return
    assert a == b, f"{path}: {a!r} != {b!r}"


@pytest.fixture
def window():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from mainwindow import MainWindow
    w = MainWindow()
    yield w
    w.unsaved_changes = False
    w.close()


@pytest.fixture(scope="module")
def expected():
    with open(EXPECTED, "rb") as f:
        return pickle.load(f)


def _load(w, path):
    from save_export import fast_project_io as fio
    fio.load_project_v2(path, w)


def test_old_project_loads_to_the_recorded_state(window, expected):
    _load(window, PROJECT)
    assert_same(expected, snapshot(window))


def test_saving_it_again_and_reloading_keeps_the_state(window, expected, tmp_path):
    from PySide6.QtWidgets import QApplication
    from mainwindow import MainWindow
    from save_export import fast_project_io as fio

    _load(window, PROJECT)
    resaved = tmp_path / "resaved.itproj"
    assert fio.save_project_v2(resaved, window, include_reserve=False)
    again = MainWindow()
    try:
        _load(again, resaved)
        assert_same(expected, snapshot(again))
    finally:
        again.unsaved_changes = False
        again.close()
        QApplication.processEvents()


def test_saved_particles_are_compressed(window, tmp_path):
    from save_export import fast_project_io as fio

    _load(window, PROJECT)
    out = tmp_path / "out.itproj"
    assert fio.save_project_v2(out, window, include_reserve=False)
    with zipfile.ZipFile(out) as zf:
        entries = [i for i in zf.infolist() if i.filename.startswith("particles/")]
    assert len(entries) == 2
    assert all(i.compress_type == zipfile.ZIP_DEFLATED for i in entries)
    assert all(i.compress_size < i.file_size for i in entries)


def _non_plain(value, path="metadata", found=None):
    found = [] if found is None else found
    if not isinstance(value, PLAIN_TYPES):
        found.append(f"{path}: {type(value).__name__}")
        return found
    if isinstance(value, dict):
        for k, v in value.items():
            _non_plain(v, f"{path}[{k!r}]", found)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for i, v in enumerate(value):
            _non_plain(v, f"{path}[{i}]", found)
    return found


def test_saved_metadata_holds_only_plain_values(window, tmp_path):
    from save_export import fast_project_io as fio

    _load(window, PROJECT)
    out = tmp_path / "out.itproj"
    assert fio.save_project_v2(out, window, include_reserve=False)
    with zipfile.ZipFile(out) as zf:
        raw = zf.read("metadata.dat")
    try:
        import lz4.frame
        raw = lz4.frame.decompress(raw)
    except Exception:
        import gzip
        raw = gzip.decompress(raw)
    metadata = pickle.loads(raw)
    per_sample = {k: v for k, v in metadata.items() if k in snapshot.__globals__["STATE_ATTRIBUTES"]}
    assert per_sample, "no per-sample entries found in metadata"
    assert _non_plain(per_sample) == []


def test_loaded_old_project_can_be_used_without_errors(window, caplog):
    """Select each sample and detect again, as a user would after opening it.

    Nothing may be logged at ERROR level or above: the app catches many
    errors and only logs them, so the log is where a broken value shows.
    """
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    _load(window, PROJECT)
    window.update_sample_table()
    with caplog.at_level("ERROR"):
        for row in range(window.sample_table.rowCount()):
            window.on_sample_selected(window.sample_table.item(row, 0))
            app.processEvents()
            window.detect_particles()
            app.processEvents()
    problems = [f"{r.name}: {r.getMessage()}" for r in caplog.records if r.levelno >= 40]
    assert problems == []
    assert all(window.sample_particle_data.get(s) for s in window.sample_to_folder_map)
