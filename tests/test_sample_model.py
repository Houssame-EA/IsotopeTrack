"""The Sample model and the views standing in for the old per-sample dictionaries."""
import copy
import pickle
import random
import re
from pathlib import Path

import numpy as np
import pytest

from core.model import (
    LEGACY_FIELDS,
    UNSET,
    Sample,
    SampleFlagView,
    SampleStore,
    SampleView,
)
from core.model.sample import is_flag_field

ROOT = Path(__file__).resolve().parents[1]


def test_every_old_attribute_is_still_used():
    """One that no code uses any more can leave ``LEGACY_FIELDS``."""
    files = [ROOT / "mainwindow.py"]
    for folder in ("app", "ui", "save_export", "widget", "calibration_methods", "results"):
        files += (ROOT / folder).rglob("*.py")
    src = "\n".join(f.read_text(encoding="utf-8") for f in files)
    unused = [n for n in LEGACY_FIELDS if not re.search(rf"\b{re.escape(n)}\b", src)]
    assert unused == []


def test_each_field_is_used_by_exactly_one_old_attribute():
    targets = list(LEGACY_FIELDS.values())
    assert len(targets) == len(set(targets)) == 30


def test_views_are_dicts_or_sets_by_field_kind():
    store = SampleStore()
    for legacy, (part, name) in LEGACY_FIELDS.items():
        view = store.view(legacy)
        expected = SampleFlagView if is_flag_field(part, name) else SampleView
        assert isinstance(view, expected), legacy


def test_unset_field_means_absent_and_none_is_a_value():
    store = SampleStore()
    dates = store.view("sample_analysis_dates")
    store.view("sample_dilutions")["S1"] = 10.0
    assert "S1" in store
    assert "S1" not in dates and dates.get("S1") is None
    with pytest.raises(KeyError):
        dates["S1"]
    dates["S1"] = None
    assert "S1" in dates and dates["S1"] is None


def test_storing_unset_is_refused():
    with pytest.raises(ValueError):
        SampleStore().view("sample_dilutions")["S1"] = UNSET


def test_one_sample_holds_all_its_fields():
    store = SampleStore()
    signal = np.arange(5.0)
    store.view("data_by_sample")["S1"] = {"56Fe": signal}
    store.view("sample_run_info")["S1"] = {"NumAccumulations1": 10}
    store.view("sample_particle_data")["S1"] = [{"elements": {"56Fe": 3.0}}]
    s = store["S1"]
    assert s.signals.channels["56Fe"] is signal
    assert s.info.run_info == {"NumAccumulations1": 10}
    assert s.particles.particles[0]["elements"] == {"56Fe": 3.0}


def test_nested_changes_go_to_the_sample():
    store = SampleStore()
    data = store.view("data_by_sample")
    data["S1"] = {}
    data["S1"]["108Pd"] = np.ones(3)
    assert "108Pd" in store["S1"].signals.channels
    data.setdefault("S2", {})["56Fe"] = np.zeros(2)
    assert "56Fe" in store["S2"].signals.channels


def test_order_is_the_order_samples_were_first_seen():
    store = SampleStore()
    store.view("sample_dilutions")["B"] = 1.0
    store.view("sample_run_info")["A"] = {}
    store.view("sample_run_info")["B"] = {}
    assert store.names() == ["B", "A"]
    assert list(store.view("sample_run_info")) == ["B", "A"]


def test_remove_drops_every_field_of_a_sample():
    store = SampleStore()
    for legacy in LEGACY_FIELDS:
        view = store.view(legacy)
        if isinstance(view, SampleFlagView):
            view.add("S1")
        else:
            view["S1"] = {"x": 1}
        if isinstance(view, SampleFlagView):
            view.add("S2")
    store.remove("S1")
    for legacy in LEGACY_FIELDS:
        assert "S1" not in store.view(legacy), legacy
    assert "S2" in store


def test_a_sample_with_nothing_left_disappears():
    store = SampleStore()
    store.view("sample_dilutions")["S1"] = 2.0
    store.view("needs_initial_detection").add("S1")
    del store.view("sample_dilutions")["S1"]
    assert "S1" in store
    store.view("needs_initial_detection").discard("S1")
    assert "S1" not in store


def test_a_false_value_is_still_a_value():
    store = SampleStore()
    store.view("sample_status")["S1"] = False
    assert "S1" in store and store.view("sample_status")["S1"] is False


def test_copy_pickle_and_deepcopy_give_plain_dicts_and_sets():
    store = SampleStore()
    store.view("sample_dilutions")["S1"] = 10.0
    store.view("needs_initial_detection").add("S1")
    dil = store.view("sample_dilutions")
    flags = store.view("needs_initial_detection")
    for out in (dil.copy(), copy.copy(dil), copy.deepcopy(dil), pickle.loads(pickle.dumps(dil))):
        assert type(out) is dict and out == {"S1": 10.0}
    for out in (flags.copy(), copy.copy(flags), copy.deepcopy(flags), pickle.loads(pickle.dumps(flags))):
        assert type(out) is set and out == {"S1"}
    nested = pickle.loads(pickle.dumps({"sample_dilutions": dil}))
    assert type(nested["sample_dilutions"]) is dict


def test_replace_acts_like_assigning_a_new_dict_or_set():
    store = SampleStore()
    dil = store.view("sample_dilutions")
    dil["A"] = 1.0
    dil["B"] = 2.0
    dil.replace({"B": 5.0, "C": 3.0})
    assert dict(dil) == {"B": 5.0, "C": 3.0}
    assert "A" not in store
    flags = store.view("needs_initial_detection")
    flags.replace({"B", "D"})
    assert set(flags) == {"B", "D"}
    flags.replace(None)
    assert set(flags) == set()


def test_views_compare_equal_to_dicts_and_sets():
    store = SampleStore()
    store.view("sample_dilutions")["S1"] = 1.0
    store.view("needs_initial_detection").add("S1")
    assert store.view("sample_dilutions") == {"S1": 1.0}
    assert store.view("needs_initial_detection") == {"S1"}


@pytest.mark.parametrize("seed", range(5))
def test_a_view_behaves_like_a_dict(seed):
    rng = random.Random(seed)
    store = SampleStore()
    view = store.view("sample_dilutions")
    ref = {}
    keys = [f"S{i}" for i in range(6)]
    for _ in range(2000):
        op = rng.choice(["set", "del", "get", "pop", "setdefault", "update", "contains", "iter"])
        k = rng.choice(keys)
        v = rng.choice([0.0, 1.5, None, False, "x"])
        if op == "set":
            view[k] = v
            ref[k] = v
        elif op == "del":
            if k in ref:
                del view[k]
                del ref[k]
            else:
                with pytest.raises(KeyError):
                    del view[k]
        elif op == "get":
            assert view.get(k, "d") == ref.get(k, "d")
        elif op == "pop":
            assert view.pop(k, "d") == ref.pop(k, "d")
        elif op == "setdefault":
            assert view.setdefault(k, v) == ref.setdefault(k, v)
        elif op == "update":
            other = {rng.choice(keys): v}
            view.update(other)
            ref.update(other)
        elif op == "contains":
            assert (k in view) == (k in ref)
        else:
            assert sorted(view) == sorted(ref)
            assert len(view) == len(ref)
        assert dict(view) == ref


@pytest.mark.parametrize("seed", range(3))
def test_a_flag_view_behaves_like_a_set(seed):
    rng = random.Random(seed)
    store = SampleStore()
    view = store.view("needs_initial_detection")
    ref = set()
    keys = [f"S{i}" for i in range(6)]
    for _ in range(1000):
        op = rng.choice(["add", "discard", "remove", "contains", "update"])
        k = rng.choice(keys)
        if op == "add":
            view.add(k)
            ref.add(k)
        elif op == "discard":
            view.discard(k)
            ref.discard(k)
        elif op == "remove":
            if k in ref:
                view.remove(k)
                ref.remove(k)
            else:
                with pytest.raises(KeyError):
                    view.remove(k)
        elif op == "update":
            more = {rng.choice(keys), rng.choice(keys)}
            view.update(more)
            ref.update(more)
        else:
            assert (k in view) == (k in ref)
        assert set(view) == ref and len(view) == len(ref)


def test_new_sample_starts_empty():
    s = Sample("S1")
    assert s.is_empty()
    s.detection.needs_initial_detection = True
    assert not s.is_empty()
