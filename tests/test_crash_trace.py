"""A crash of the whole process leaves a file that says where it happened."""

import subprocess
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)


def _run(body, folder):
    code = ("import faulthandler, pathlib\n"
            "from utils import crash_trace\n"
            f"crash_trace.start(pathlib.Path({str(folder)!r}))\n"
            "def opening_a_figure():\n"
            f"    {body}\n"
            "opening_a_figure()\n")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, timeout=60)


def test_a_crash_is_written_down(tmp_path):
    assert _run("faulthandler._sigsegv()", tmp_path).returncode != 0
    [path] = tmp_path.glob("isotope_track_crash_*.txt")
    text = path.read_text(encoding="utf-8")
    assert text.startswith("IsotopeTrack ")
    assert "GB memory (" in text
    assert "opening_a_figure" in text


def test_a_normal_close_leaves_nothing(tmp_path):
    done = _run("crash_trace.stop()", tmp_path)
    assert done.returncode == 0, done.stderr
    assert not list(tmp_path.iterdir())


def test_an_app_ended_from_outside_leaves_only_the_header(tmp_path):
    _run("import os; os._exit(1)", tmp_path)
    [path] = tmp_path.glob("isotope_track_crash_*.txt")
    assert path.read_text(encoding="utf-8").rstrip().endswith("ran out of memory.")


def test_a_folder_that_cannot_be_written_is_no_problem(tmp_path):
    assert _run("pass", tmp_path / "missing").returncode == 0


def test_old_files_are_removed(tmp_path):
    for i in range(30):
        (tmp_path / f"isotope_track_crash_{i:02d}.txt").write_text("old")
    _run("crash_trace.stop()", tmp_path)
    assert len(list(tmp_path.iterdir())) == 20
