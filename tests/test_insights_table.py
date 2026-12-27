"""Insights and the Figure Builder read a table."""

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from core.model import ParticleTable
from results import particle_reader as reader
from results.cluster.output import cluster_output
from results.figure_builder.core.expressions import QUANTITY_PREFIXES
from results.figure_builder.core.expressions import ParticleTable as FigureTable
from results.insights import evidence
from results.insights.canvas_nodes import cluster_count, cluster_groups, cluster_pool
from results.insights.context import (
    build_context_from,
    context_for_stream,
    gather_scope_data,
    invalidate_context_cache,
)
from results.insights.figures.between import only_group
from results.insights.figures.context import context_from
from results.insights.panel.describe import element_symbols
from results.insights.scope import _split_batch, resolve_scope
from results.insights.search import analyse

LABELS = ["54Fe", "56Fe", "48Ti", "140Ce"]


def _sample(name, seed, count=250):
    rng = np.random.default_rng(seed)
    out = []
    start = 0.0
    for i in range(count):
        size = rng.lognormal(3, 1)
        kinds = [["54Fe", "56Fe"], ["48Ti"], ["48Ti", "56Fe"], ["140Ce"], []]
        held = kinds[rng.integers(len(kinds))]
        start += rng.exponential(0.2)
        out.append({"elements": {e: float(size * rng.uniform(0.8, 1.2)) for e in held},
                    "element_mass_fg": {e: float(size) for e in held},
                    "start_time": start, "end_time": start + 0.001,
                    "original_sample": f"{name}{i % 2}", "source_sample": name})
    return out


@pytest.fixture
def pools():
    """Three samples, as lists of dictionaries and as tables."""
    invalidate_context_cache()
    lists = {name: _sample(name, seed) for seed, name in enumerate(["A_1", "A_2", "B_1"])}
    yield lists, {name: ParticleTable.from_dicts(p) for name, p in lists.items()}
    invalidate_context_cache()


def _context(pool, nodes=(), **changes):
    import dataclasses
    invalidate_context_cache()
    scene = SimpleNamespace(workflow_nodes=list(nodes), selectedItems=list)
    window = SimpleNamespace(sample_particle_data=pool)
    scope = dataclasses.replace(resolve_scope(scene, window), **changes)
    return build_context_from(scope, *gather_scope_data(scene, window, scope))


@pytest.mark.parametrize("labels", [(), ("48Ti", "54Fe")])
def test_findings_start_from_what_the_particles_hold(pools, labels):
    """With all elements or only some; a particle without any of them is left out."""
    lists, tables = pools
    context = _context(tables, labels=labels)
    held = [{e: v for e, v in p["elements"].items() if e in (labels or LABELS)}
            for ps in lists.values() for p in ps]
    held = [v for v in held if v or not labels]
    assert context.n == len(held) > 0
    assert context.det_counts == {e: sum(e in v for v in held) for e in context.matrix}
    assert set(context.matrix) == set(labels or LABELS)
    for e, column in context.matrix.items():
        assert column.tolist() == [v.get(e, 0) for v in held]
    assert context.available_data_keys() == ["elements", "element_mass_fg"]
    assert analyse(context, dedupe=False)


def test_figure_numbers(pools):
    """The figure of a finding starts from the numbers of its samples."""
    lists, tables = pools
    table = evidence.table_from([("A", ("A_1", "A_2")), ("B_1", ("B_1",))], tables)
    assert table.column("sample").tolist() == ["A"] * 500 + ["B_1"] * 250
    held = [p for name in ("A_1", "A_2") for p in lists[name]]
    only = only_group(table, "A")
    assert only.column("total").tolist() == pytest.approx(
        [sum(p["elements"].values()) for p in held])
    assert table.column("replicate").tolist()[:500] == [p["source_sample"] for p in held]
    particles = reader.join_particles(tables.values())
    assert set(element_symbols(particles)) == {"Fe", "Ti", "Ce"}
    assert context_from(particles, ["56Fe", "48Ti"], table=table).present


def test_figure_builder_columns(pools):
    """Labels come in the order first met, and each column holds the particles' values."""
    lists, tables = pools
    held = [p for ps in lists.values() for p in ps]
    table = FigureTable.from_input({"type": "multiple_sample_data", "sample_names": ["A_1"],
                                    "particle_data": reader.join_particles(tables.values())})
    assert table.labels == list(dict.fromkeys(e for p in held for e in p["elements"]))
    for prefix, (field, *_) in QUANTITY_PREFIXES.items():
        for e in LABELS:
            assert table.column(f"{prefix}:{e}").tolist() == [
                p.get(field, {}).get(e, 0) for p in held]
    assert table.column("sample").tolist() == [p["source_sample"] for p in held]
    assert table.column("replicate").tolist() == [p["original_sample"] for p in held]
    assert table.column("time").tolist() == [p["start_time"] for p in held]
    assert table.column("n_elements").tolist() == [len(p["elements"]) for p in held]


def test_clusters_and_batches(pools):
    """A Clustering node and a batch are split into their samples."""
    for pool in pools[1:]:
        particles = reader.join_particles(pool.values())
        data = {"type": "multiple_sample_data", "sample_names": list(pool),
                "particle_data": particles}
        state = {"final_results": {"K-Means": {"labels": np.arange(len(particles)) % 3 - 1}}}
        state["particle_samples"] = reader.particle_values(particles, "source_sample")
        node = SimpleNamespace(config={}, saved_cluster_state=state, input_data=data)
        node.get_output_data = lambda d=data, s=state: cluster_output(d, s, {})
        split = _split_batch(particles)
        assert _split_batch(particles) is split
        assert {k: len(v) for k, v in split.items()} == dict.fromkeys(pool, 250)
        assert cluster_count(node) == 2
        assert sum(map(len, cluster_pool(node).values())) == 750
        assert cluster_groups(node)
        assert context_for_stream(data).sample_idx.tolist() == \
            np.repeat(range(3), 250).tolist()


def test_combinations_match_counting_each_particle(pools):
    """Each combination is listed once, in the order first met."""
    for pool in pools:
        context = _context(pool)
        combos, which = context.combinations()
        expected = Counter(tuple(sorted(p["elements"])) for ps in pools[0].values() for p in ps)
        assert which.min() == -1 and expected.pop(()) == int((which < 0).sum())
        assert combos == list(expected)
        assert np.bincount(which[which >= 0]).tolist() == list(expected.values())


def test_joining_and_reducing_tables():
    """Tables with different keys join in order, and can keep only some isotopes."""
    parts = [[{"elements": {"a": 1.0, "b": 2.0}, "start_time": 1.0, "totals": {"t": 2.0}}],
             [], [{"elements": {"c": 0.0}, "start_time": None}, {"densities_used": {"a": {}}}],
             [{"elements": {"b": 3.0, "a": 4.0}, "densities_used": {"a": 1.0}}]]
    flat = [p for part in parts for p in part]
    joined = ParticleTable.joined([ParticleTable.from_dicts(p) for p in parts])
    assert joined.to_dicts() == flat
    assert joined.only_isotopes(["a", "c", "none"], ["elements"]).to_dicts() == [
        {**flat[0], "elements": {"a": 1.0}}, flat[1], {**flat[3], "elements": {"a": 4.0}}]
    assert reader.join_particles(
        [parts[0], ParticleTable.from_dicts(parts[2])]).to_dicts() == flat[:3]
    assert len(reader.join_particles([])) == 0
