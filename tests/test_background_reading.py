"""Items made in a worker thread and handled in the thread of the window."""

import gc
import sys
import threading
import time

import pytest
from nu_run import write_run
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication

from loading.sample_reader import Job, SourceLostError, read_samples, scan_samples
from save_export import fast_project_io, project_reader
from ui.progress import each_in_background, run_in_background
from utils import garbage
from utils.garbage import no_garbage_collection


@pytest.fixture(autouse=True)
def app():
    """The application the event loops need."""
    return QApplication.instance() or QApplication([])


def slow_items(count, wait=20):
    """A maker of numbers that also reports each of them."""
    def make(report):
        for n in range(count):
            report(n)
            QThread.msleep(wait)
            yield n, threading.get_ident()
    return make


def test_items_arrive_in_order_on_the_main_thread():
    """Made in one other thread, handled here, with a step before each item."""
    here = threading.get_ident()
    got, steps, handled = [], [], set()

    def take(item):
        got.append(item)
        handled.add(threading.get_ident())

    assert each_in_background(slow_items(20, 1), take, steps.append)
    assert [n for n, _ in got] == list(range(20)) == steps
    assert handled == {here} and len({t for _, t in got} - {here}) == 1


def test_other_work_runs_side_by_side():
    """A second wait inside the first one does not hold up the items."""
    got, seen = [], []

    def read_something_else():
        seen.append(len(got))
        run_in_background(time.sleep, 0.3)
        seen.append(len(got))

    QTimer.singleShot(50, read_something_else)
    assert each_in_background(slow_items(25), got.append)
    assert len(got) == 25 and seen[1] >= seen[0] + 5


def test_an_item_waits_until_the_one_before_is_handled():
    """Handling one item may itself wait, the next one does not cut in."""
    log = []

    def take(item):
        log.append(("start", item[0]))
        if item[0] == 0:
            run_in_background(time.sleep, 0.2)
        log.append(("end", item[0]))

    assert each_in_background(slow_items(5), take)
    assert log == [(what, n) for n in range(5) for what in ("start", "end")]


@pytest.mark.parametrize("where", ["item", "step"])
def test_stopping_and_errors(where):
    """False stops the rest at once, and an error comes out at the caller."""
    closed = []

    def make(report):
        try:
            for n in range(1000):
                report(n)
                QThread.msleep(5)
                yield n
        finally:
            closed.append(threading.get_ident())

    got = []
    assert not each_in_background(make, lambda n: got.append(n) or n < 3)
    assert got == [0, 1, 2, 3] and closed != [threading.get_ident()]

    def fail(_):
        raise KeyError("stop here")

    with pytest.raises(KeyError):
        each_in_background(make, fail if where == "item" else got.append,
                           fail if where == "step" else None)
    assert len(closed) == 2


def test_an_error_while_reading_comes_after_the_good_items():
    """What was read before the error is not lost."""
    def make(_report):
        yield 1
        yield 2
        raise ValueError("damaged")

    got = []
    with pytest.raises(ValueError, match="damaged"):
        each_in_background(make, got.append)
    assert got == [1, 2]


def test_reading_run_folders(tmp_path):
    """Good, damaged, missing and foreign folders, each with its own answer."""
    good = write_run(tmp_path, "good")
    bad = write_run(tmp_path, "bad")
    (tmp_path / "bad" / "0.integ").write_bytes(b"xx")
    (tmp_path / "foreign").mkdir()
    found = list(scan_samples([good, bad, str(tmp_path / "foreign")], "nu", lambda _: None))
    assert [f["name"] for f in found] == ["good", "bad", None]
    assert len(found[0]["details"]["masses"]) == 4
    assert found[0]["error"] is None and found[0]["spectrum_read"]
    assert found[1]["details"] is None and found[1]["error"] is not None
    assert found[2]["details"] is None and found[2]["error"] is None

    steps = []
    iron = {"56Fe": 55.9349}
    jobs = [Job("good", good, iron), Job("gone", str(tmp_path / "gone"), iron), Job("bad", bad, iron)]
    results = list(read_samples(jobs, steps.append))
    signals, run_info, times, analysed = results[0][1]
    assert list(signals) == ["56Fe"] and signals["56Fe"].size == times.size == 2000
    assert run_info["SampleName"] == "good" and analysed == "2026-12-01T10:00:00Z"
    assert isinstance(results[1][2], SourceLostError) and results[1][1] is None
    assert results[2][2] is not None
    assert steps[0] == (0, 0) and (0, 100) in steps


def test_overlapping_pauses_of_the_garbage_collection():
    """It comes back only when the last block has ended, in any order."""
    assert gc.isenabled()
    first, second = no_garbage_collection(), no_garbage_collection()
    first.__enter__()
    second.__enter__()
    first.__exit__(None, None, None)
    assert not gc.isenabled()
    second.__exit__(None, None, None)
    assert gc.isenabled()


@pytest.mark.parametrize("system", [sys.platform, "darwin", "win32", "other"])
def test_free_memory_is_given_back_where_the_system_can_take_it(system, monkeypatch):
    """It never fails, also when the system does not know how."""
    monkeypatch.setattr(garbage.sys, "platform", system)
    garbage.give_back_memory()


def test_free_memory_is_given_back_after_opening_and_saving(project_window, tmp_path, monkeypatch):
    given = []
    for module in (fast_project_io, project_reader):
        monkeypatch.setattr(module, "give_back_memory", lambda name=module.__name__: given.append(name))
    fast_project_io.save_project_v2(tmp_path / "a.itproj", project_window, include_reserve=False)
    assert fast_project_io.load_project_v2(tmp_path / "a.itproj", project_window)
    assert given == ["save_export.fast_project_io", "save_export.project_reader"]
