"""Peaks of several isotopes become particles; two ways of building a table agree."""
import random

import numpy as np
import pytest

from core.detection.particles import particles_from_peaks
from core.model import ParticleTable


def by_hand(peaks, percentage):
    """The grouping as the app did it before the tables, one dictionary per particle."""
    out = []
    for start, end, label, counts in sorted(peaks, key=lambda p: p[0]):
        last = out[-1] if out else None
        joined = False
        if last:
            shared = min(end, last["end_time"]) - max(start, last["start_time"])
            long1, long2 = end - start, last["end_time"] - last["start_time"]
            joined = (shared > 0 and long1 > 0 and long2 > 0
                      and max(shared / long1 * 100, shared / long2 * 100) >= percentage)
        if joined:
            last["end_time"] = max(last["end_time"], end)
            last["elements"][label] = last["elements"].get(label, 0) + counts
        else:
            out.append({"start_time": start, "end_time": end, "elements": {label: counts}})
    return out


@pytest.mark.parametrize("percentage", [0.0, 20.0, 75.0, 100.0])
@pytest.mark.parametrize("seed", range(5))
def test_the_same_particles_as_one_dictionary_each(percentage, seed):
    rng = random.Random(seed)
    peaks = []
    for _ in range(400):
        start = rng.randrange(4000) / 8
        peaks.append((start, start + rng.choice([0, 0.5, 1, 1.5, 3]),
                      rng.choice(["56Fe", "27Al", "48Ti"]), rng.randrange(1, 4000) / 4))
    table = particles_from_peaks(*map(list, zip(*peaks)), percentage)
    expected = by_hand(peaks, percentage)
    assert table.to_dicts() == expected
    assert table.same_as(ParticleTable.from_dicts(expected))


def test_two_peaks_of_one_isotope_are_added_up():
    table = particles_from_peaks([0.0, 0.1], [1.0, 0.9], ["56Fe", "56Fe"], [3.0, 4.0])
    assert table.to_dicts() == [
        {"start_time": 0.0, "end_time": 1.0, "elements": {"56Fe": 7.0}}]


def test_no_peaks():
    table = particles_from_peaks([], [], [], [])
    assert len(table) == 0 and table.matrix("elements", ["56Fe"]).shape == (0, 1)
    assert table.to_dicts() == []


def test_the_order_of_the_input_does_not_change_the_table():
    peaks = [[2.0, 0.0], [3.0, 1.0], ["56Fe", "27Al"], [np.float32(1.5), 2]]
    table = particles_from_peaks(*peaks)
    assert table.labels == ("27Al", "56Fe")
    assert table.scalar("start_time").tolist() == [0.0, 2.0]


def test_keys_of_another_table_are_added():
    held = [{"elements": {"a": 1.0, "b": 2.0}, "start_time": 0.5}, {"elements": {}},
            {"elements": {"c": 3.0}, "start_time": 1.5}]
    more = [{"mass": 4.0, "element_mass_fg": {"b": 5.0, "d": 6.0}, "totals": {"x": 1.0}},
            {"element_mass_fg": {"a": 7.0}}, {"name": "S"}]
    table = ParticleTable.from_dicts(held).with_keys_of(ParticleTable.from_dicts(more))
    assert table.to_dicts() == [{**a, **b} for a, b in zip(held, more)]
    assert table.to_dicts() == ParticleTable.from_dicts(table.to_dicts()).to_dicts()
    with pytest.raises(ValueError):
        table.with_keys_of(ParticleTable.from_dicts(more))


def test_same_as_compares_every_value():
    held = [{"elements": {"a": 1.0, "b": float("nan")}, "densities_used": {"a": {"x": 1.0}},
             "name": "S"}, {"elements": {"a": 2.0}}]
    table = ParticleTable.from_dicts(held)
    assert table.same_as(ParticleTable.from_dicts(held))
    for change in ({"elements": {"a": 1.5, "b": float("nan")}}, {"name": "T"},
                   {"densities_used": {"a": {"x": 2.0}}}, {"start_time": 1.0}):
        assert not table.same_as(ParticleTable.from_dicts([{**held[0], **change}, held[1]]))
