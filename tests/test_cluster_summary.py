"""The cluster summary equals the numbers worked out one particle at a time."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from results.cluster.dialog import ClusteringDisplayDialog
from results.isotope_values import IsotopeValues

ELEMENTS = [f"{i}X" for i in range(9)] + ["absent"]


def make_particles(count, seed=0):
    """Particles with a few isotopes, some of them 0, negative or outside the list."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(count):
        mine = rng.choice(ELEMENTS[:-1], rng.integers(1, 5), replace=False).tolist()
        values = rng.lognormal(3, 1, len(mine)).tolist()
        d = dict(zip(mine, values), other=7.0)
        if rng.random() < 0.1:
            d[mine[0]] = float(rng.choice([0.0, -3.0]))
        out.append({"elements": d})
    return out


def summary(particles, labels, indices=None, samples=None):
    """Run the summary on its own, without a window."""
    dlg = SimpleNamespace(
        final_results={"K-Means": {"labels": labels}},
        node=SimpleNamespace(config={}, input_data={"particle_data": particles}),
        _particle_indices=indices, _particle_samples=samples,
        _describe_clusters=ClusteringDisplayDialog._describe_clusters,
        _rebuild_display_labels=lambda: None)
    ClusteringDisplayDialog._characterise(dlg, ELEMENTS, None)
    return dlg.characterisation["K-Means"]


def test_numbers_match_the_direct_calculation():
    particles = make_particles(900)
    indices = np.arange(900)[::2]
    rng = np.random.default_rng(1)
    labels = rng.integers(-1, 4, len(indices))
    samples = rng.choice(["b", "a", "c"], len(indices))
    out = summary(particles, labels, indices, samples)
    assert list(out) == [0, 1, 2, 3]
    for cid, cd in out.items():
        chosen = [particles[i]["elements"] for i in indices[labels == cid]]
        means = {}
        for el in ELEMENTS:
            values = [d.get(el, 0) for d in chosen]
            above = [v for v in values if v > 0]
            means[el] = np.mean(values)
            assert cd["element_stats"][el] == {
                "mean": np.mean(above) if above else 0,
                "median": np.median(above) if above else 0,
                "std": np.std(above) if above else 0,
                "count": len(above), "total_particles": len(chosen),
                "frequency": len(above) / len(chosen)}
        total = sum(means.values())
        assert cd["element_pcts"] == {e: m / total * 100 for e, m in means.items()}
        shares = [p for _, p in cd["composition"]]
        assert shares == sorted(shares, reverse=True) and min(shares) > 0
        assert cd["dominant_elements"] == [(e, p / 100) for e, p in cd["composition"][:3]]
        mine = samples[labels == cid].tolist()
        assert cd["particle_count"] == len(mine)
        assert cd["sample_breakdown"] == {
            s: {"count": mine.count(s), "fraction": mine.count(s) / len(mine)}
            for s in sorted(set(mine))}


def test_noise_only_and_missing_samples():
    particles = make_particles(20)
    assert summary(particles, np.full(20, -1)) == {}
    out = summary(particles, np.zeros(20, int))
    assert out[0]["sample_breakdown"] == {} and out[0]["particle_count"] == 20


def test_cluster_without_signal():
    out = summary([{"elements": {}}, {}], np.zeros(2, int))
    assert set(out[0]["element_pcts"].values()) == {0.0}
    assert out[0]["composition"] == [] and out[0]["dominant_elements"] == []


@pytest.mark.parametrize("label", ["1X", "absent"])
def test_isotope_values_column(label):
    particles = make_particles(50)
    values = IsotopeValues((p["elements"] for p in particles), ELEMENTS)
    assert values.count == 50
    assert values.column(label).tolist() == [p["elements"].get(label, 0) for p in particles]
