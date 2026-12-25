"""Round-trip tests for the project I/O core in save_export/.

Saving a project converts the per-particle data into a compact columnar form
(`to_project`) and loading reconstructs it (`from_project`).
If that pair is not a faithful round-trip, users silently lose or corrupt data
on save/load. We also test the numpy->JSON conversion used when writing
session/summary files.

These functions are pure (no GUI, no disk), so the whole save/load contract can
be verified in memory.
"""
import io
import json
import threading
import zipfile

import numpy as np
import pytest

from core.io.particles import from_project, to_project
from save_export import fast_project_io as fio
from save_export import project_reader
from save_export.ionic_session import convert_numpy_types, NumpyEncoder


def roundtrip(particles):
    """The particles after a save and a load, as dictionaries."""
    return from_project(to_project(particles)).to_dicts()


# --------------------------------------------------------------------------- #
# columnar round-trip
# --------------------------------------------------------------------------- #
class TestParticleRoundTrip:
    def _particle(self):
        return {
            "start_time": 1.5, "end_time": 2.5,
            "left_idx": 10, "right_idx": 20,
            "max_height": 100.0, "total_counts": 500.0,
            "SNR": 5.0, "threshold": 3.0, "background": 1.0,
            "element_count": 2,
            "elements": {"56Fe": 10.0, "107Ag": 5.0},
            "totals": {"mass_fg": 12.0},
        }

    def test_single_particle_is_identical(self):
        p = self._particle()
        assert roundtrip([p]) == [p]

    def test_integer_fields_stay_int(self):
        p = self._particle()
        out = roundtrip([p])[0]
        assert isinstance(out["left_idx"], int)
        assert isinstance(out["right_idx"], int)
        assert isinstance(out["element_count"], int)

    def test_empty_list(self):
        assert roundtrip([]) == []

    def test_multiple_particles_with_different_elements(self):
        p1 = {"elements": {"56Fe": 10.0}, "max_height": 50.0}
        p2 = {"elements": {"107Ag": 5.0}, "max_height": 70.0}
        out = roundtrip([p1, p2])
        assert out[0]["elements"] == {"56Fe": 10.0}
        assert out[1]["elements"] == {"107Ag": 5.0}
        assert out[0]["max_height"] == 50.0 and out[1]["max_height"] == 70.0

    def test_custom_keys_preserved_via_extras(self):
        p = {"elements": {"56Fe": 1.0}, "cluster_id": "A", "flagged": True}
        out = roundtrip([p])[0]
        assert out["cluster_id"] == "A"
        assert out["flagged"] is True

    def test_private_keys_are_dropped(self):
        # Keys starting with '_' are intentionally not persisted.
        p = {"elements": {"56Fe": 1.0}, "_cache": [1, 2, 3]}
        assert "_cache" not in roundtrip([p])[0]


    def test_values_types_and_key_order(self):
        """NaN and negative values stay, 0 is left out, keys keep their order."""
        particles = [
            {"start_time": 0.0, "left_idx": 3, "elements": {"a": -1.0, "c": 2.0},
             "element_mass_fg": {"c": 0.5}, "totals": {"x": 1.0, "y": 0.0}, "source": "S"},
            {"start_time": 2.0, "left_idx": 0, "elements": {}, "element_mass_fg": {},
             "totals": {"x": 0.0, "y": 4.0}, "source": "T"},
            {"start_time": 3.0, "left_idx": 7, "elements": {"b": float("nan"), "a": 0.0},
             "element_mass_fg": {"a": 1.0, "b": 2.0}, "totals": {"x": 5.0, "y": 6.0}, "source": "T"},
        ]
        out = roundtrip(particles)
        assert out[:2] == particles[:2]
        assert list(out[2]["elements"]) == ["b"] and np.isnan(out[2]["elements"]["b"])
        assert list(out[0]) == ["start_time", "left_idx", "elements", "element_mass_fg",
                                "totals", "source"]
        assert type(out[1]["left_idx"]) is int and type(out[1]["start_time"]) is float


class TestReadAllArrays:
    """Raw signals are decompressed several samples at a time."""

    def _archive(self, count):
        buf = io.BytesIO()
        data = {f"S{i}": ({50.0 + i: np.arange(10 * i + 1, dtype=np.float32), 60.0: np.ones(3)},
                          np.arange(4.0) if i % 3 else None) for i in range(count)}
        with zipfile.ZipFile(buf, "w") as zf:
            for name, (signals, times) in data.items():
                fio._write_sample_arrays(zf, f"arrays/{name}.npz", signals, times)
        return zipfile.ZipFile(buf), data

    def test_same_samples_in_order(self):
        zf, data = self._archive(25)
        out = list(project_reader._read_all_arrays(zf, [(n, f"arrays/{n}.npz") for n in data]))
        assert [name for name, *_ in out] == list(data)
        for name, times, signals, measured in out:
            assert list(signals) == list(data[name][0]) and measured == {}
            for mass, signal in signals.items():
                assert signal.dtype == data[name][0][mass].dtype and signal.flags.writeable
                assert np.array_equal(signal, data[name][0][mass])
            assert (times is None) == (data[name][1] is None)

    def test_no_samples(self):
        zf, _ = self._archive(0)
        assert list(project_reader._read_all_arrays(zf, [])) == []

    def test_a_damaged_sample_raises(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("arrays/S.npz", b"not an array file")
        with pytest.raises(ValueError):
            list(project_reader._read_all_arrays(zipfile.ZipFile(buf), [("S", "arrays/S.npz")]))

    def test_stopping_early_leaves_no_thread_behind(self):
        zf, data = self._archive(25)
        before = threading.active_count()
        reader = project_reader._read_all_arrays(zf, [(n, f"arrays/{n}.npz") for n in data])
        next(reader)
        reader.close()
        assert threading.active_count() == before


# --------------------------------------------------------------------------- #
# numpy -> native conversion for JSON
# --------------------------------------------------------------------------- #
class TestConvertNumpyTypes:
    def test_scalars(self):
        assert convert_numpy_types(np.int64(5)) == 5
        assert isinstance(convert_numpy_types(np.int64(5)), int)
        assert convert_numpy_types(np.float64(2.5)) == 2.5
        assert isinstance(convert_numpy_types(np.float64(2.5)), float)
        assert convert_numpy_types(np.bool_(True)) is True

    def test_array_becomes_list(self):
        assert convert_numpy_types(np.array([1, 2, 3])) == [1, 2, 3]

    def test_nested_structures(self):
        obj = {"a": np.int64(1), "b": [np.float64(2.0), {"c": np.array([3, 4])}]}
        assert convert_numpy_types(obj) == {"a": 1, "b": [2.0, {"c": [3, 4]}]}

    def test_plain_python_passthrough(self):
        obj = {"x": 1, "y": "str", "z": [1.0, 2.0]}
        assert convert_numpy_types(obj) == obj

    def test_result_is_json_serializable(self):
        obj = {"a": np.int64(1), "b": np.array([1.5, 2.5])}
        # Should not raise after conversion.
        json.dumps(convert_numpy_types(obj))


class TestNumpyEncoder:
    def test_encoder_handles_numpy(self):
        obj = {"i": np.int64(7), "f": np.float64(1.5), "arr": np.array([1, 2])}
        decoded = json.loads(json.dumps(obj, cls=NumpyEncoder))
        assert decoded == {"i": 7, "f": 1.5, "arr": [1, 2]}
