"""Saving a project again copies the raw signals of unchanged samples.

Each save stores a checksum of every sample's arrays in the manifest. On
the next save, a sample whose arrays still have that checksum is copied
from the open project as it is stored, still compressed; a changed sample
is compressed again. Either way the project loads back the same signals.
"""
import json
import zipfile

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from save_export import fast_project_io as fio


@pytest.fixture
def mw():
    QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
    w = MainWindow()
    w.selected_isotopes = {"Ag": [106.905], "Au": [196.967]}
    rng = np.random.default_rng(1)
    for name in ("S1", "S2"):
        w.data_by_sample[name] = {
            "107Ag": rng.poisson(1.0, 50_000).astype(np.float32),
            "197Au": rng.poisson(0.5, 50_000).astype(np.float32),
        }
        w.time_array_by_sample[name] = np.arange(50_000, dtype=np.float64) * 1e-4
        w.sample_to_folder_map[name] = f"/data/{name}"
    yield w
    w.unsaved_changes = False
    w.close()


def _save(w, path):
    assert fio.save_project_v2(path, w, include_reserve=False)
    w._project_filepath = str(path)


def _info(path, name):
    with zipfile.ZipFile(path) as zf:
        return zf.getinfo(f"arrays/{name}.npz")


def _manifest(path):
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read("manifest.json"))


def test_unchanged_samples_are_copied_and_changed_ones_rewritten(mw, tmp_path, caplog):
    first, second = tmp_path / "a.itproj", tmp_path / "b.itproj"
    _save(mw, first)
    fps = _manifest(first)["array_fingerprints"]
    assert set(fps) == {"S1", "S2"}

    mw.data_by_sample["S2"]["107Ag"] = mw.data_by_sample["S2"]["107Ag"] + 1
    with caplog.at_level("INFO", logger="IsotopeTrack.save_export.fast_project_io"):
        _save(mw, second)
    assert "1 unchanged sample(s) kept as stored, 1 compressed" in caplog.text

    a, b = _info(first, "S1"), _info(second, "S1")
    assert (a.CRC, a.compress_size) == (b.CRC, b.compress_size)
    fps2 = _manifest(second)["array_fingerprints"]
    assert fps2["S1"] == fps["S1"] and fps2["S2"] != fps["S2"]

    expected = {s: {name: v.copy() for name, v in d.items()} for s, d in mw.data_by_sample.items()}
    mw.data_by_sample.clear()
    mw.time_array_by_sample.clear()
    fio.load_project_v2(second, mw)
    for s, signals in expected.items():
        assert list(mw.data_by_sample[s]) == list(signals)
        for name, v in signals.items():
            assert np.array_equal(mw.data_by_sample[s][name], v)


def test_first_save_of_a_new_project_compresses_everything(mw, tmp_path, caplog):
    mw._project_filepath = None
    with caplog.at_level("INFO", logger="IsotopeTrack.save_export.fast_project_io"):
        assert fio.save_project_v2(tmp_path / "new.itproj", mw, include_reserve=False)
    assert "0 unchanged sample(s) kept as stored, 2 compressed" in caplog.text


def test_project_without_checksums_is_rewritten_once(mw, tmp_path, caplog):
    old, new = tmp_path / "old.itproj", tmp_path / "new.itproj"
    _save(mw, old)
    stripped = tmp_path / "stripped.itproj"
    with zipfile.ZipFile(old) as src, zipfile.ZipFile(stripped, "w") as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "manifest.json":
                m = json.loads(data)
                m.pop("array_fingerprints")
                data = json.dumps(m).encode()
            dst.writestr(info, data)
    mw._project_filepath = str(stripped)
    with caplog.at_level("INFO", logger="IsotopeTrack.save_export.fast_project_io"):
        _save(mw, new)
    assert "0 unchanged sample(s) kept as stored, 2 compressed" in caplog.text
    assert set(_manifest(new)["array_fingerprints"]) == {"S1", "S2"}


def test_changing_the_selected_isotopes_changes_the_checksum():
    t = np.arange(10.0)
    one = {1.0: np.ones(10)}
    two = {1.0: np.ones(10), 2.0: np.ones(10)}
    a = fio.fingerprint_sample_arrays(["S"], {"S": one}, {"S": t})["S"]
    b = fio.fingerprint_sample_arrays(["S"], {"S": two}, {"S": t})["S"]
    c = fio.fingerprint_sample_arrays(["S"], {"S": {1.0: np.ones(10, dtype=np.float32)}}, {"S": t})["S"]
    assert len({a, b, c}) == 3
    assert a == fio.fingerprint_sample_arrays(["S"], {"S": {1.0: np.ones(10)}}, {"S": t})["S"]
