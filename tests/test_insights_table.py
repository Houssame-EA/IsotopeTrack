"""Insights and the Figure Builder give the same answer from dictionaries or a table."""

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from core.model import ParticleTable
from results import particle_reader as reader
from results.cluster.output import cluster_output
from results.figure_builder.core.expressions import QUANTITY_PREFIXES
from results.figure_builder.core.expressions import ParticleTable as FigureTable
from results.insights import engine, evidence, figures, panel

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
                    "densities_used": {e: None for e in held},
                    "start_time": start, "end_time": start + 0.001,
                    "original_sample": f"{name}{i % 2}", "source_sample": name})
    return out


@pytest.fixture
def pools():
    """The same three samples, as lists of dictionaries and as tables."""
    engine.invalidate_context_cache()
    lists = {name: _sample(name, seed) for seed, name in enumerate(["A_1", "A_2", "B_1"])}
    yield lists, {name: ParticleTable.from_dicts(p) for name, p in lists.items()}
    engine.invalidate_context_cache()


def _context(pool, nodes=(), **changes):
    import dataclasses
    engine.invalidate_context_cache()
    scene = SimpleNamespace(workflow_nodes=list(nodes), selectedItems=list)
    window = SimpleNamespace(sample_particle_data=pool)
    scope = dataclasses.replace(engine.resolve_scope(scene, window), **changes)
    return engine.build_context_from(scope, *engine.gather_scope_data(scene, window, scope))


@pytest.mark.parametrize("labels", [(), ("48Ti", "54Fe")])
def test_same_findings(pools, labels):
    """Every check reports the same cards, with all elements or only some."""
    a, b = (_context(pool, labels=labels) for pool in pools)
    assert isinstance(b.particles, ParticleTable) and a.n == b.n > 0
    assert list(a.matrix) == list(b.matrix) and a.det_counts == b.det_counts
    assert a.available_data_keys() == b.available_data_keys() == ["elements", "element_mass_fg"]
    found = [[repr(vars(s)) for s in engine.analyse(c, dedupe=False)] for c in (a, b)]
    assert found[0] and found[0] == found[1]


def test_same_figure_numbers(pools):
    """The figure of a finding starts from the same measured numbers."""
    seen = []
    for pool in pools:
        particles = reader.join_particles(pool.values())
        table = evidence.table_from([("A", ("A_1", "A_2")), ("B_1", ("B_1",))], pool)
        context = figures.context_from(particles, ["56Fe", "48Ti"], table=table)
        only = figures.only_group(table, "A")
        seen.append((panel.element_symbols(particles), context.quantities, context.smallest,
                     context.main, context.present, len(only), only.column("total").tolist(),
                     evidence.coincidence(table, "48Ti", "56Fe"),
                     table.column("sample").tolist(), table.column("replicate").tolist()))
    assert seen[0] == seen[1] and seen[0][5] == 500


def test_same_figure_builder_columns(pools):
    """Labels keep their order, and every column has the same values."""
    tables = [FigureTable.from_input({"type": "multiple_sample_data", "sample_names": ["A_1"],
                                      "particle_data": reader.join_particles(pool.values())})
              for pool in pools]
    a, b = tables
    assert a.labels == b.labels and set(a.labels) == set(LABELS)
    names = [f"{q}:{e}" for q in QUANTITY_PREFIXES for e in LABELS]
    for name in names + ["sample", "replicate", "cluster", "class", "time", "total", "n_elements"]:
        assert np.array_equal(a.column(name), b.column(name))


def test_same_clusters_and_batches(pools):
    """A Clustering node and a batch are split into the same samples."""
    seen = []
    for pool in pools:
        particles = reader.join_particles(pool.values())
        data = {"type": "multiple_sample_data", "sample_names": list(pool),
                "particle_data": particles}
        state = {"final_results": {"K-Means": {"labels": np.arange(len(particles)) % 3 - 1}}}
        state["particle_samples"] = reader.particle_values(particles, "source_sample")
        node = SimpleNamespace(config={}, saved_cluster_state=state, input_data=data)
        node.get_output_data = lambda d=data, s=state: cluster_output(d, s, {})
        split = engine._split_batch(particles)
        assert engine._split_batch(particles) is split
        seen.append(([(k, len(v)) for k, v in engine.cluster_pool(node).items()],
                     engine.cluster_count(node), engine.cluster_groups(node),
                     [(k, len(v)) for k, v in split.items()],
                     engine.context_for_stream(data).sample_idx.tolist()))
    assert seen[0] == seen[1] and seen[0][1] == 2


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
             [], [{"elements": {"c": 0.0}, "start_time": None}, {"densities_used": {"a": None}}],
             [{"elements": {"b": 3.0, "a": 4.0}, "densities_used": {"a": 1.0}}]]
    flat = [p for part in parts for p in part]
    joined = ParticleTable.joined([ParticleTable.from_dicts(p) for p in parts])
    assert joined.to_dicts() == flat
    assert joined.only_isotopes(["a", "c", "none"], ["elements"]).to_dicts() == [
        {**flat[0], "elements": {"a": 1.0}}, flat[1], {**flat[3], "elements": {"a": 4.0}}]
    assert reader.join_particles([parts[0], ParticleTable.from_dicts(parts[2])]) == flat[:3]
    assert reader.join_particles([]) == []
