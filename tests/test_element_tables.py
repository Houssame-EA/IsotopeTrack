"""Tables, network links and node amounts match a plain reading of every particle."""

import math
import random

import numpy as np
import pytest
from scipy.stats import pearsonr

from results.figures.network import data as net
from results.figures.network.node import NetworkDiagramNode
from results.figures.network.window import NetworkWindow
from results.figures.base.values import table_of_values

LABELS = [f"{50 + i}X" for i in range(7)]
KEYS = ["elements", "element_mass_fg"]


def _particles(seed):
    r = random.Random(seed)
    odd = [0, 0.0, -2.5, 3, float("nan"), float("inf")]
    return [{k: {e: r.choice(odd + [r.random() * 90] * 6) for e in r.sample(LABELS, r.randint(0, 5))}
             for k in KEYS} for _ in range(r.randint(5, 80))]


def _value(particle, key, label):
    v = particle[key].get(label, 0)
    return v if v > 0 else 0


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("seed", range(20))
def test_table_holds_every_value(seed, key):
    """One row per particle and one column per isotope, bad values as 0."""
    particles = _particles(seed)
    table = table_of_values(particles, key)
    assert sorted(table.columns) == sorted({e for p in particles for e in p[key]})
    for label in table.columns:
        assert table[label].tolist() == [_value(p, key, label) for p in particles]


def test_table_of_nothing_is_none():
    """No particles, or particles without isotopes, give no table."""
    assert table_of_values([], "elements") is None
    assert table_of_values([{"elements": {}}, {}], "elements") is None


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("seed", range(20))
def test_network_links(seed, key):
    """The links are the Pearson r of the particles that hold both isotopes."""
    particles = _particles(seed)
    expected = []
    for i in range(len(LABELS)):
        for j in range(i + 1, len(LABELS)):
            pairs = [(_value(p, key, LABELS[i]), _value(p, key, LABELS[j])) for p in particles]
            pairs = [pair for pair in pairs if min(pair) > 0 and max(pair) < math.inf]
            if len(pairs) >= 5:
                r = pearsonr(*np.array(pairs, dtype=float).T)[0]
                if abs(r) >= 0.1:
                    expected.append((i, j, r))
    links = net.links(particles, LABELS, key, 0.1, 5)
    assert [link[:2] for link in links] == [link[:2] for link in expected]
    assert [link[2] for link in links] == pytest.approx([link[2] for link in expected], abs=1e-12)


@pytest.mark.parametrize("mode", ["Sum", "Mean"])
@pytest.mark.parametrize("seed", range(20))
def test_node_amounts(seed, mode):
    """Sum adds every finite value; Mean averages the finite values above zero."""
    particles = _particles(seed)
    amounts = net.amounts(particles, LABELS + ["99Y"], "elements", mode)
    for label in LABELS + ["99Y"]:
        values = [p["elements"][label] for p in particles if label in p["elements"]]
        values = [v for v in values if math.isfinite(v) and (mode == "Sum" or v > 0)]
        total = 0.0
        for v in values:
            total += v
        assert amounts[label] == (total / len(values) if mode == "Mean" and values else total)


def test_opening_the_network_calculates_once(monkeypatch):
    """Showing the window at its final size does not work the links out again."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    calls = []
    original = NetworkDiagramNode.extract_plot_data
    monkeypatch.setattr(NetworkDiagramNode, "extract_plot_data",
                        lambda self: calls.append(1) or original(self))
    node = NetworkDiagramNode()
    node.process_data({"type": "sample_data", "sample_name": "A", "particle_data": [
        {"elements": {"56Fe": float(i + 1), "63Cu": 2.0 * i + 1}} for i in range(20)]})
    dialog = NetworkWindow(node)
    dialog.show()
    for _ in range(5):
        app.processEvents()
    assert len(calls) == 1
    node.configuration_changed.emit()
    assert len(calls) == 2
    dialog.close()
