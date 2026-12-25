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

from make_old_project_fixture import STATE_ATTRIBUTES, snapshot

PROJECT = DATA / "old_project_v2.itproj"
EXPECTED = DATA / "old_project_v2_expected.pkl"

NAMES = {"Au-196.9666": "197Au", "Fe-55.9349": "56Fe", "Ti-47.9479": "48Ti",
         ("Au", 196.966569): "197Au", ("Fe", 55.934942): "56Fe", ("Ti", 47.947947): "48Ti",
         196.966569: "197Au", 55.934942: "56Fe", 47.947947: "48Ti"}
"""Name of each isotope in the old project -> its name in the app."""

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
    from ui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.unsaved_changes = False
    w.close()


def _by_name(value):
    """The recorded state, with the isotopes under the name they have in the app now."""
    if isinstance(value, dict):
        return {NAMES.get(key, key): NAMES.get(held, held) if key == "element_key" else _by_name(held)
                for key, held in value.items()}
    if isinstance(value, list):
        return [_by_name(held) for held in value]
    return value


class _Recorded(pickle.Unpickler):
    """Reads the recorded state, written with Python 3.13, with an older Python too."""

    def find_class(self, module, name):
        return super().find_class("pathlib" if module == "pathlib._local" else module, name)


@pytest.fixture(scope="module")
def expected():
    """What the app still keeps of the recorded state."""
    with open(EXPECTED, "rb") as f:
        recorded = _Recorded(f).load()
    return _by_name({name: recorded[name] for name in STATE_ATTRIBUTES})


def _load(w, path):
    from save_export import fast_project_io as fio
    fio.load_project_v2(path, w)


def test_old_project_loads_to_the_recorded_state(window, expected):
    _load(window, PROJECT)
    assert_same(expected, snapshot(window))


def test_saving_it_again_and_reloading_keeps_the_state(window, expected, tmp_path):
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow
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


def _metadata(path):
    """The metadata of a project file, as it is written."""
    with zipfile.ZipFile(path) as zf:
        raw = zf.read("metadata.dat")
    try:
        import lz4.frame
        return pickle.loads(lz4.frame.decompress(raw))
    except Exception:
        import gzip
        return pickle.loads(gzip.decompress(raw))


def test_older_versions_find_their_names_in_a_new_project(window, tmp_path):
    """What the app keeps by isotope is written exactly as the old version wrote it."""
    from core.io.isotopes import BY_ISOTOPE, BY_SAMPLE, PEAKS_BY_SAMPLE
    from save_export import fast_project_io as fio

    _load(window, PROJECT)
    out = tmp_path / "out.itproj"
    assert fio.save_project_v2(out, window, include_reserve=False)
    old, new = _metadata(PROJECT), _metadata(out)
    for entry in (*BY_ISOTOPE, *BY_SAMPLE, *PEAKS_BY_SAMPLE, "calibration_results",
                  "_exclusion_regions_by_sample", "_display_label_to_element"):
        assert entry in new
        if entry in old:
            assert_same(old[entry], new[entry], entry)
    assert set(old["sample_parameters"]["Au_60nm_rep1"]) == set(list(NAMES)[:3])
    assert set(old["sample_detected_peaks"]["Au_60nm_rep1"]) == set(list(NAMES)[3:6])
    arrays = _arrays(PROJECT)
    assert sum(path.endswith("/__mass_keys__") for path in arrays) == 2
    assert_same(arrays, _arrays(out))


def _arrays(path):
    """Every array of the samples in a project file."""
    found = {}
    with zipfile.ZipFile(path) as zf:
        for entry in sorted(name for name in zf.namelist() if name.startswith("arrays/")):
            with zf.open(entry) as part:
                found.update({f"{entry}/{name}": array for name, array in np.load(part).items()})
    return found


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
    metadata = _metadata(out)
    per_sample = {k: v for k, v in metadata.items() if k in STATE_ATTRIBUTES}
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
    window.sample_table.refresh()
    with caplog.at_level("ERROR"):
        for row in range(window.sample_table.rowCount()):
            window.on_sample_selected(window.sample_table.item(row, 0))
            app.processEvents()
            window.detect_particles()
            app.processEvents()
    problems = [f"{r.name}: {r.getMessage()}" for r in caplog.records if r.levelno >= 40]
    assert problems == []
    assert all(window.sample_particle_data.get(s) for s in window.sample_to_folder_map)
