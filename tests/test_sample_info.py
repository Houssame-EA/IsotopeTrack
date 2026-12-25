"""What is known about a sample stays in the project, with or without its run folder."""

from __future__ import annotations

import json
import os
import pathlib
import pickle
import shutil

import pytest
from nu_run import METHOD, add_settings, write_run
from PySide6.QtWidgets import QApplication, QMessageBox
from test_tofwerk_tuning import write_file

from app import sample_info
from core.io.sample_info import SAVED_FIELDS, from_project, to_project
from core.model.sample import SampleStore
from loading import sample_reader
from loading.nu_method import read_nu_method

FE = {"Fe": [55.9349]}


@pytest.fixture
def new_window(monkeypatch):
    """Makes main windows; a message box fails the test."""
    from ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    windows = []

    def make():
        windows.append(MainWindow())
        return windows[-1]

    yield make
    for window in windows:
        if window.periodic_table_widget is not None:
            window.periodic_table_widget.close()
        window.unsaved_changes = False
        window.close()


@pytest.fixture
def run(tmp_path):
    """A run folder with its method, tuning and blanking."""
    folder = write_run(tmp_path, "S1")
    add_settings(folder)
    return folder


def known(window, name="S1"):
    """Everything the window can tell about a sample."""
    sample = window.samples[name]
    info = sample.info
    return {"masses": sample_info.masses(sample), "blanking": sample_info.blanking(sample),
            "acquisition": sample_info.acquisition(sample), "method": info.method_info or None,
            "tuning": info.tuning or None, "run": info.run_info or None,
            "date": info.analysis_date or None}


def save(window, path):
    """Save the way the Save command does."""
    assert window.project_manager._save_blocking(str(path), None)
    return str(path)


def make_older(path):
    """Take out of a project what older versions did not save."""
    import zipfile

    import lz4.frame
    with zipfile.ZipFile(path) as zf:
        entries = {name: zf.read(name) for name in zf.namelist()}
    metadata = pickle.loads(lz4.frame.decompress(entries["metadata.dat"]))
    del metadata["sample_details"]
    metadata["sample_method_info"] = {}
    entries["metadata.dat"] = lz4.frame.compress(pickle.dumps(metadata))
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)


def test_a_nu_sample_keeps_everything(run, tmp_path, new_window):
    """Import, save, delete the run folder, open: nothing is missing."""
    window = new_window()
    window.import_samples([run])
    before = known(window)
    assert before["method"] == METHOD
    assert before["tuning"]["peripump_speed"] == 48.0
    assert [round(m) for m in before["masses"]] == [48, 56, 107, 197]
    assert [tuple(round(x) for x in w) for w in before["blanking"]["fixed"]] == [(45, 50)]
    assert [tuple(round(x) for x in w) for w in before["blanking"]["auto"]] == [(100, 110, 500)]
    assert before["acquisition"]["dwell_ms"] == pytest.approx(0.05)
    window.handle_isotopes_selected(FE)
    before = known(window)
    project = save(window, tmp_path / "p.itproj")

    shutil.rmtree(run)
    other = new_window()
    assert other.project_manager.load_project(project)
    assert known(other) == before
    other.show_periodic_table()
    table = other.periodic_table_widget
    assert table._blanking_marks("Ti")[0] == "blanked"
    assert table._blanking_marks("Ag")[0] == "auto"
    assert "S1 · m/z 47.9–197.0" in table._sample_label.text()


def test_a_tofwerk_sample_keeps_everything(tmp_path, new_window):
    """The same for a TOFWERK file: masses, notch filter and acquisition."""
    file = write_file(tmp_path / "S1.h5")
    window = new_window()
    window.import_samples([str(file)])
    window.handle_isotopes_selected({"Fe": [55.934]})
    before = known(window)
    assert before["blanking"]["notches"] and before["acquisition"]["duration_s"]
    project = save(window, tmp_path / "p.itproj")
    file.unlink()
    other = new_window()
    assert other.project_manager.load_project(project)
    assert known(other) == before


@pytest.mark.parametrize("folder_is_there", [True, False])
def test_a_project_of_an_older_version(run, tmp_path, new_window, folder_is_there):
    """What it does not hold is read from the run folder, and saved from then on.

    Without the folder the measured masses and the windows of the method are
    still known; what was autoblanked and the method are not.
    """
    window = new_window()
    window.import_samples([run])
    window.handle_isotopes_selected(FE)
    everything = known(window)
    project = save(window, tmp_path / "p.itproj")
    make_older(project)
    if not folder_is_there:
        shutil.rmtree(run)

    other = new_window()
    assert other.project_manager.load_project(project)
    project = save(other, tmp_path / "q.itproj")
    if folder_is_there:
        shutil.rmtree(run)
    third = new_window()
    assert third.project_manager.load_project(project)
    now = known(third)
    if folder_is_there:
        assert now == everything
        return
    assert now["method"] is None and now["blanking"]["auto"] is None
    assert now["blanking"]["fixed"] == everything["blanking"]["fixed"]
    assert now["acquisition"] == everything["acquisition"]
    assert [round(m) for m in now["masses"]] == [48, 56, 107, 197]


def test_a_drive_that_is_gone_is_looked_for_once(tmp_path, monkeypatch):
    """Not once per sample, and not again at the next save."""
    samples = SampleStore()
    for n in range(20):
        samples.ensure(f"S{n}").info.source = str(tmp_path / "gone" / f"run {n}")
    samples.ensure("typed").info.source = str(tmp_path / "gone" / "data.csv")
    samples.ensure("nothing")
    looks = []
    real = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda path: looks.append(path) or real(path))
    sample_info.complete_all(samples)
    sample_info.complete_all(samples)
    assert looks == [tmp_path / "gone"]


def test_the_folder_is_read_once(run, monkeypatch):
    """Going from sample to sample does not read the folder again; asking for it does."""
    sample = SampleStore().ensure("S1")
    sample.info.source = run
    os.remove(pathlib.Path(run) / "60s.method")
    reads = []
    real = sample_reader.read_details
    monkeypatch.setattr(sample_info, "read_details",
                        lambda path, fields: reads.append(list(fields)) or real(path, fields))
    sample_info.complete(sample)
    sample_info.complete(sample)
    assert reads == [["masses", "method_info", "tuning", "blanking", "acquisition"]]
    assert not sample.info.method_info
    (pathlib.Path(run) / "60s.method").write_text(json.dumps(METHOD))
    sample_info.complete(sample, again=True)
    assert reads[1:] == [["method_info"]] and sample.info.method_info == METHOD


def test_only_what_is_known_is_saved():
    """An empty field gets no entry, and an entry without its sample is left out."""
    samples = SampleStore()
    samples.ensure("a").info.masses = [1.0, 2.0]
    samples.ensure("b").info.source = "b.csv"
    saved = to_project(samples)
    assert saved == {"a": {"masses": [1.0, 2.0]}}
    assert set(SAVED_FIELDS) == {"masses", "blanking", "acquisition", "setup"}
    others = SampleStore()
    others.ensure("b")
    from_project(others, {**saved, "b": {"acquisition": {"dwell_ms": 1.0}, "later": 3}})
    from_project(others, None)
    assert others.names() == ["b"] and others["b"].info.acquisition == {"dwell_ms": 1.0}


@pytest.mark.parametrize("path, kind", [
    ("/data/13-21-16 2709a_100000x_3", "nu"), ("/data/run.5", "nu"),
    ("/data/a.h5", "tofwerk"), ("/data/A.H5", "tofwerk"),
    ("/data/a.csv", "data"), ("/data/a.xlsx", "data"),
])
def test_the_kind_of_a_sample(path, kind):
    """Told from the path, so that a drive that is gone does not matter."""
    assert sample_reader.source_kind(path) == kind


def test_which_method_file_is_read(run):
    """The one the run was measured with; one that is damaged counts as missing."""
    folder = pathlib.Path(run)
    (folder / "._60s.method").write_bytes(b"\x00\x05")
    assert read_nu_method(run) == METHOD
    (folder / "10s.method").write_text(json.dumps({"VersionNumber": 1}))
    info = json.loads((folder / "run.info").read_text())
    info["MethodFile"] = "C:\\CoDaq Config\\UserData\\60s.method"
    (folder / "run.info").write_text(json.dumps(info))
    assert read_nu_method(run) == METHOD
    (folder / "60s.method").write_text("{")
    assert read_nu_method(run) is None
    assert read_nu_method(folder / "missing") is None
