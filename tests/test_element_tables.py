"""Tables, network links and node amounts match a plain reading of every particle."""

import math
import random

import numpy as np
import pytest
from scipy.stats import pearsonr

from results import results_network as net
from results.shared_plot_utils import build_element_matrix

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
    table = build_element_matrix(particles, key)
    assert sorted(table.columns) == sorted({e for p in particles for e in p[key]})
    for label in table.columns:
        assert table[label].tolist() == [_value(p, key, label) for p in particles]


def test_table_of_nothing_is_none():
    """No particles, or particles without isotopes, give no table."""
    assert build_element_matrix([], "elements") is None
    assert build_element_matrix([{"elements": {}}, {}], "elements") is None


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
            pairs = [pair for pair in pairs if pair[0] > 0 and pair[1] > 0]
            if len(pairs) >= 5:
                r = pearsonr(*np.array(pairs, dtype=float).T)[0]
                if abs(r) >= 0.1:
                    expected.append((i, j, r))
    assert net._compute_edges(particles, LABELS, key, 0.1, 5) == expected


@pytest.mark.parametrize("mode", ["Sum", "Mean"])
@pytest.mark.parametrize("seed", range(20))
def test_node_amounts(seed, mode):
    """Sum adds every finite value; Mean averages the finite values above zero."""
    particles = _particles(seed)
    amounts = net._compute_node_amounts(particles, LABELS + ["99Y"], "elements", mode)
    for label in LABELS + ["99Y"]:
        values = [p["elements"][label] for p in particles if label in p["elements"]]
        values = [v for v in values if math.isfinite(v) and (mode == "Sum" or v > 0)]
        total = 0.0
        for v in values:
            total += v
        assert amounts[label] == (total / len(values) if mode == "Mean" and values else total)


def test_opening_the_network_calculates_once(monkeypatch):
    """The second drawing, at the final size, reuses the links of the first."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    calls = []
    original = net.NetworkDiagramNode.extract_network_data
    monkeypatch.setattr(net.NetworkDiagramNode, "extract_network_data",
                        lambda self: calls.append(1) or original(self))
    node = net.NetworkDiagramNode()
    node.process_data({"type": "sample_data", "sample_name": "A", "particle_data": [
        {"elements": {"56Fe": float(i + 1), "63Cu": 2.0 * i + 1}} for i in range(20)]})
    dialog = net.NetworkDisplayDialog(node)
    dialog.show()
    for _ in range(5):
        app.processEvents()
    assert len(calls) == 1
    node.configuration_changed.emit()
    assert len(calls) == 2
    dialog.close()
