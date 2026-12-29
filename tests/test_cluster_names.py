"""The elements that a cluster is named after."""
from __future__ import annotations

import numpy as np

from results.cluster.fitter import describe_clusters
from results.cluster.names import (
    isotopes_in_name,
    short_name,
    usual_isotopes,
    write_cluster_names,
)
from results.cluster.node import ClusteringPlotNode
from results.cluster.output import NUMBER, TWO_MOST_COMMON, USUAL, cluster_names
from results.particle_reader import isotope_values

SN, BI, FE = "120Sn", "209Bi", "56Fe"


def tin_with_one_large_bismuth():
    """A cluster of Sn in which one particle has a lot of Bi, and a cluster of Sn with Bi in every particle."""
    pure = [{"elements": {SN: 100.0}} for _ in range(40)] + [{"elements": {SN: 100.0, BI: 5000.0}}]
    both = [{"elements": {SN: 100.0, BI: 60.0}} for _ in range(20)]
    return pure + both, np.array([0] * len(pure) + [1] * len(both))


def described(particles, labels):
    isotopes = [FE, SN, BI]
    return describe_clusters(labels, isotope_values(particles, "elements", isotopes), isotopes, None, None)


def test_one_large_particle_does_not_name_the_cluster():
    particles, labels = tin_with_one_large_bismuth()
    found = described(particles, labels)
    assert found[0]["composition"][0][0] == BI
    assert isotopes_in_name(found[0]) == [SN] and isotopes_in_name(found[1]) == [SN, BI]
    write_cluster_names({"K-Means": found}, {})
    assert [found[i]["cluster_type_short"] for i in (0, 1)] == ["Sn", "Sn+Bi"]


def test_names_sent_on_are_those_of_the_window():
    particles, labels = tin_with_one_large_bismuth()
    rows, found = np.arange(len(particles)), described(particles, labels)
    names = cluster_names(particles, rows, labels, USUAL, found)
    assert names == {0: "Cluster 1 (Sn)", 1: "Cluster 2 (Sn + Bi)"}
    assert cluster_names(particles, rows, labels, USUAL)[0] == "Cluster 1 (Sn)"
    assert cluster_names(particles, rows, labels, NUMBER) == {0: "Cluster 1", 1: "Cluster 2"}
    assert cluster_names(particles, rows, labels, USUAL, found, {1: "Solder"})[1] == "Cluster 2 (Solder)"


def test_a_project_from_before_keeps_its_names():
    particles, labels = tin_with_one_large_bismuth()
    assert cluster_names(particles, np.arange(len(particles)), labels, TWO_MOST_COMMON)[0] == "Cluster 1 (Sn, Bi)"
    node = ClusteringPlotNode()
    assert node.config["output_names"] == USUAL
    node.config = {"scaling": "CLR"}
    node.upgrade_restored_config()
    assert node.config["output_names"] == TWO_MOST_COMMON


def test_usual_isotopes():
    assert usual_isotopes({}) == [] and usual_isotopes({FE: 0.0}) == []
    assert usual_isotopes({FE: 0.3, SN: 0.4}) == [SN]
    assert usual_isotopes({"54Fe": 0.6, FE: 1.0, SN: 0.5}) == [FE, SN]
    assert usual_isotopes({FE: 1.0, SN: 0.5}, [SN, FE]) == [SN, FE]
    assert short_name([FE, SN]) == "Fe + Sn" and short_name([FE] * 6).endswith(" + …")
