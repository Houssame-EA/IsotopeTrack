"""Signals are kept in memory without their zeros, and nobody notices."""
from __future__ import annotations

import gc
import weakref
import zipfile

import numpy as np
import pytest

from app import isotopes
from app.results import mean_signals
from core.model import (
    SampleStore,
    Signals,
    isotopes_of,
    kept,
    part_of,
    renamed,
    start_of,
)
from core.model.signals import LEAST_POINTS, PackedSignal, packed
from save_export import fast_project_io as projects
from save_export.autosave import AutosaveManager


def counts(points=LEAST_POINTS, mean=0.4, kind=np.float32, seed=1):
    """A signal in which most points are zero."""
    rng = np.random.default_rng(seed)
    factor = 1.37 if np.dtype(kind).kind == "f" else 1
    return (rng.poisson(mean, points) * factor).astype(kind)


@pytest.mark.parametrize("kind", [np.float32, np.float64, np.int32, np.uint16])
@pytest.mark.parametrize("points", [LEAST_POINTS, LEAST_POINTS + 7])
def test_a_signal_comes_back_bit_for_bit(kind, points):
    signal = counts(points, kind=kind)
    if signal.dtype.kind == "f":
        signal[3:9], signal[20] = np.nan, -0.0
    small = packed(signal)
    assert isinstance(small, PackedSignal) and small.nbytes < 0.6 * signal.nbytes and len(small) == points
    assert small.array().dtype == signal.dtype and small.array().tobytes() == signal.tobytes()
    for first in (1, 8, 9, 300, points, points + 5):
        assert small.start(first).tobytes() == signal[:first].tobytes()


def test_an_empty_run_needs_next_to_nothing():
    small = packed(np.zeros(800_000, dtype=np.float32))
    assert small.nbytes == 100_000 and not small.array().any() and not small.start(10).any()


def test_what_has_nothing_to_gain_stays_as_it_is():
    short, full, text = counts(100), counts(mean=50), np.array(["a"] * LEAST_POINTS)
    assert all(packed(one) is one for one in (short, full, text, None, [1, 2]))


def test_a_part_of_a_table_does_not_keep_the_table():
    table = np.column_stack([counts(mean=50), counts(mean=60)])
    column = packed(table[:, 1])
    assert np.array_equal(column, table[:, 1]) and column.base is None


def test_signals_are_used_like_a_dictionary():
    iron, gold = counts(seed=1), counts(seed=2)
    signals = Signals({"56Fe": iron})
    signals["197Au"] = gold
    assert list(signals) == ["56Fe", "197Au"] and len(signals) == 2 and "56Fe" in signals and "1H" not in signals
    assert np.array_equal(signals["56Fe"], iron) and signals.get("1H") is None
    assert all(np.array_equal(a, b) for a, b in zip(signals.values(), (iron, gold)))
    assert np.array_equal(signals.pop("56Fe"), iron) and list(signals) == ["197Au"]
    del signals["197Au"]
    assert not signals and Signals() == {}


def test_all_users_at_the_same_time_share_one_array_that_is_gone_after_them():
    signals = Signals({"56Fe": counts()})
    first, second = signals["56Fe"], signals["56Fe"]
    assert first is second
    seen = weakref.ref(first)
    del first, second
    gc.collect()
    assert seen() is None


def test_a_signal_can_be_given_to_others_without_a_copy():
    signals = Signals({"58Ni": counts(), "197Au": counts(mean=50)})
    other = Signals({"58Fe": kept(signals, "58Ni")})
    other.update(renamed(signals, [("58Ni", 57.935)]))
    assert kept(other, "58Fe") is kept(other, 57.935) is kept(signals, "58Ni") and other.nbytes < signals.nbytes
    assert list(part_of(signals, ["197Au"])) == ["197Au"] and kept(signals, "1H") is None
    plain = {"58Ni": counts()}
    assert renamed(plain, [("58Ni", "58Fe")])["58Fe"] is plain["58Ni"] is kept(plain, "58Ni")
    assert np.array_equal(start_of(plain, "58Ni", 5), start_of(signals, "58Ni", 5))


def test_every_signal_of_a_sample_is_kept_that_way():
    store, signal = SampleStore(), counts()
    for name in ("data_by_sample", "session_reserve", "_isobaric_raw_backup"):
        store.view(name)["A"] = {"56Fe": signal}
        assert isinstance(kept(store.view(name)["A"], "56Fe"), PackedSignal)
    store.view("session_reserve").setdefault("B", {})["56Fe"] = signal
    assert np.array_equal(store["B"].signals.session_reserve["56Fe"], signal)


@pytest.fixture
def window(project_window):
    """A window whose samples have long signals with many zeros."""
    for number, sample in enumerate(project_window.data_by_sample):
        names = list(project_window.data_by_sample[sample])
        project_window.data_by_sample[sample] = {
            name: counts(30_000, 0.2 + 0.1 * i, seed=10 * number + i) for i, name in enumerate(names)}
        project_window.time_array_by_sample[sample] = np.arange(30_000) * 1e-4
    return project_window


def test_a_project_is_the_same_file_as_with_whole_signals(window, tmp_path):
    before = {sample: {name: signal.copy() for name, signal in signals.items()}
              for sample, signals in window.data_by_sample.items()}
    assert projects.save_project_v2(tmp_path / "a.itproj", window, include_reserve=False)
    sample, signals = next(iter(before.items()))
    by_mass = projects.isotope_names.signals_to_project(signals, window.selected_isotopes)
    with zipfile.ZipFile(tmp_path / "a.itproj") as file, file.open(f"arrays/{sample}.npz") as entry:
        stored = np.load(entry)
        assert all(stored[f"mass_{mass:.6f}"].tobytes() == signal.tobytes() for mass, signal in by_mass.items())
    small = projects.isotope_names.signals_to_project(window.data_by_sample[sample], window.selected_isotopes)
    time = {sample: window.time_array_by_sample[sample]}
    assert (projects.fingerprint_sample_arrays([sample], {sample: small}, time)
            == projects.fingerprint_sample_arrays([sample], {sample: by_mass}, time))

    window.data_by_sample.clear()
    assert projects.load_project_v2(tmp_path / "a.itproj", window)
    for sample, signals in before.items():
        assert all(isinstance(kept(window.data_by_sample[sample], name), PackedSignal) for name in signals)
        assert all(window.data_by_sample[sample][name].tobytes() == signal.tobytes()
                   for name, signal in signals.items())


def test_a_second_save_does_not_read_the_signals_again(window, tmp_path, monkeypatch):
    projects.save_project_v2(tmp_path / "a.itproj", window, include_reserve=False)
    window._project_filepath = str(tmp_path / "a.itproj")
    monkeypatch.setattr(PackedSignal, "array", lambda self: pytest.fail("a signal was read"))
    assert projects.save_project_v2(tmp_path / "b.itproj", window, include_reserve=False)


def test_an_unchanged_signal_is_known_again(window, monkeypatch):
    autosave = AutosaveManager.__new__(AutosaveManager)
    autosave.main_window = window
    before, known = autosave._signals_sig(), {}
    means = mean_signals(window, known)
    gc.collect()
    monkeypatch.setattr(PackedSignal, "array", lambda self: pytest.fail("a signal was read"))
    assert autosave._signals_sig() == before and mean_signals(window, known) == means


def test_isotopes_are_taken_out_and_put_back_without_reading_them(window, monkeypatch):
    sample = next(iter(window.data_by_sample))
    chosen = isotopes_of(window.selected_isotopes)[0]
    before = kept(window.data_by_sample[sample], chosen.name)
    monkeypatch.setattr(PackedSignal, "array", lambda self: pytest.fail("a signal was read"))
    monkeypatch.setattr(isotopes.detection, "drop_isotopes", lambda *_: None)
    isotopes.take_out(window, [chosen])
    assert chosen.name not in window.data_by_sample[sample]
    assert kept(window.session_reserve[sample], chosen.name) is before
    isotopes.add_from_memory(window, [chosen])
    assert kept(window.data_by_sample[sample], chosen.name) is before and not window.session_reserve[sample]
