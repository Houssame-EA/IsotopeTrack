"""What the clustering window says about each group, and the window itself."""
from __future__ import annotations

import gc

import numpy as np
import pytest

from results.cluster.best_k import why_this_number
from results.cluster.fitter import describe_clusters
from results.cluster.groups import groups_of, joined, shares_in_runs, size_bins, stability_said, summary
from results.particle_reader import isotope_values

FE, SI, SN, BI = "56Fe", "28Si", "120Sn", "209Bi"
KINDS = ({FE: 200.0}, {SI: 150.0, FE: 40.0}, {SN: 100.0, BI: 60.0})


def particles(shares, runs=3, size=200, seed=2):
    """Particles of three kinds; *shares* gives how common each kind is in each sample."""
    rng = np.random.default_rng(seed)
    rows, labels = [], []
    for sample, share in shares.items():
        for run in range(runs):
            for kind in rng.choice(3, size, p=share):
                rows.append({"elements": {label: value * rng.lognormal(0, 0.3) for label, value in KINDS[kind].items()},
                             "source_sample": sample, "original_sample": f"{sample}_{run + 1}"})
                labels.append(int(kind))
    return rows, np.array(labels)


def groups(shares, **options):
    rows, labels = particles(shares, **options)
    samples = np.array([row["source_sample"] for row in rows])
    runs = np.array([row["original_sample"] for row in rows])
    names, codes = np.unique(samples, return_inverse=True)
    isotopes = [SI, FE, SN, BI]
    described = describe_clusters(labels, isotope_values(rows, "elements", isotopes), isotopes, names, codes)
    return groups_of(described, labels, samples, runs), labels


EVEN = {"A": (0.6, 0.3, 0.1), "B": (0.6, 0.3, 0.1), "C": (0.6, 0.3, 0.1)}


def test_groups_are_named_and_sorted_by_size():
    found, labels = groups(EVEN)
    assert [group.name for group in found] == ["Fe", "Si + Fe", "Sn + Bi"]
    assert sum(group.count for group in found) == len(labels) and round(sum(group.share for group in found)) == 100
    assert dict(found[1].found) == {SI: 100.0, FE: 100.0} and found[1].parts[0][0] == SI
    assert not any(group.most_in or group.said for group in found)


@pytest.mark.parametrize("runs", [1, 4])
def test_a_sample_with_more_of_a_group(runs):
    found, _labels = groups({**EVEN, "D": (0.4, 0.2, 0.4)}, runs=runs, size=800 // runs)
    tin = found[-1] if found[-1].name == "Sn + Bi" else next(group for group in found if group.name == "Sn + Bi")
    assert tin.most_in == ("D",) and tin.more
    assert tin.said.startswith("D is different: ") and "in the other samples" in tin.said


def test_a_step_within_the_counting_error_is_not_a_difference():
    """A small group that is absent from one small sample by chance."""
    found, _labels = groups({"A": (0.68, 0.3, 0.02), "B": (0.68, 0.3, 0.02), "C": (0.69, 0.308, 0.002)}, runs=1, size=120)
    assert not any(group.most_in for group in found)


def test_one_sample_has_no_comparison():
    found, _labels = groups({"A": (0.6, 0.3, 0.1)})
    assert all(not group.in_samples and not group.said for group in found)


def test_shares_count_the_particles_in_no_group():
    labels = np.array([0] * 30 + [-1] * 10 + [0] * 10 + [1] * 30)
    samples = np.array(["A"] * 40 + ["B"] * 40)
    found = shares_in_runs(labels, samples, samples)
    assert found[0]["A"][0] == 75.0 and found[0]["B"][0] == 25.0 and found[1]["A"][0] == 0.0


def test_first_sentence():
    found, labels = groups({**EVEN, "D": (0.4, 0.2, 0.4)})
    first, rest = summary(found, len(labels), 12)
    assert first == "3 groups in 2,400 particles."
    assert "different between the samples" in rest and rest.endswith("12 particles are in no group.")
    assert summary([], 10) == ("No groups were found.", "")


def test_joined_groups_are_numbered_without_a_gap():
    assert joined([0, 1, 2, 3, -1, 1], 0, 1).tolist() == [0, 0, 1, 2, -1, 0]
    assert joined([0, 1, 2], 2, 0).tolist() == [1, 0, 1]


def test_size_bins():
    counts, edges = size_bins(np.array([0, 10, 100, 1000, np.nan]))
    assert counts.sum() == 3 and edges[0] == pytest.approx(10) and edges[-1] == pytest.approx(1000)
    assert len(size_bins(np.zeros(4))[0]) == 0 and size_bins(np.full(9, 5.0))[0].sum() == 9


def test_why_this_number():
    tested = {"K-Means": {"k_values": list(range(2, 21))}}
    first, rest = why_this_number({"Silhouette": 19, "Davies-Bouldin": 14}, "Silhouette", tested)
    assert first == "19 groups have the best Silhouette score."
    assert "Davies-Bouldin says 14." in rest and "do not agree" in rest and "no clear best one" in rest
    first, rest = why_this_number({"Silhouette": 6, "Davies-Bouldin": 6}, "Silhouette", tested)
    assert rest == "Davies-Bouldin says the same."
    assert why_this_number({}, None, {}) == ("", "")


@pytest.mark.parametrize("number, times, ending", [(6, {6: 45, 7: 5}, "best in 90%. This number is sure."),
                                                   (6, {6: 9, 7: 1}, "best in 90%. This number looks sure."),
                                                   (6, {6: 10, 9: 40}, "This number is not sure, 9 was picked more often."),
                                                   (20, {20: 50}, "Only because more groups always score better here.")])
def test_what_the_bootstrap_says_about_the_number(number, times, ending):
    tested = {"K-Means": {"k_values": list(range(2, 21))}}
    rest = why_this_number({"Silhouette": number}, "Silhouette", tested, {"n": sum(times.values()), "distribution": times})[1]
    assert rest.endswith(ending)


def test_words_about_stable_groups():
    names = {0: "Fe", 1: "Sn + Bi", 2: "Si"}
    first, rest = stability_said({"cluster_jaccard": {0: 0.99, 1: 0.4, 2: 0.7}, "particle_stability": [1.0, 0.9], "n_boot": 50}, names)
    assert first == "1 of 3 groups are stable."
    assert "Nearly stable: Si." in rest and "Not stable: Sn + Bi." in rest and "95% of the cases" in rest
    assert stability_said({"cluster_jaccard": {0: 0.9, 1: 0.9}, "n_boot": 5}, {})[0] == "All 2 groups are stable."
    assert stability_said({}, {}) == ("", "")


@pytest.fixture
def window():
    import shiboken6
    from PySide6.QtWidgets import QApplication

    from results.cluster.node import ClusteringPlotNode
    from results.cluster.output import TWO_MOST_COMMON
    from results.cluster.window.main import ClusteringDisplayDialog
    app = QApplication.instance() or QApplication([])
    rows, _labels = particles({**EVEN, "D": (0.4, 0.2, 0.4)}, size=80)
    node = ClusteringPlotNode(None)
    node.config.update(output_names=TWO_MOST_COMMON, max_clusters=6)
    node.input_data = {"type": "multiple_sample_data", "particle_data": rows, "sample_names": ["A", "B", "C", "D"],
                       "selected_isotopes": [{"label": label} for label in (SI, FE, SN, BI)]}
    d = ClusteringDisplayDialog(node, None)
    d.resize(1300, 850)
    d.show()
    yield app, d
    d._bar_timer.stop()
    d.close()
    shiboken6.delete(d)
    gc.collect()


def until(app, done, turns=1500):
    """Let the window work until something is so."""
    import time
    for _ in range(turns):
        app.processEvents()
        if done():
            break
        time.sleep(0.02)
    for _ in range(10):
        app.processEvents()
    assert done()


def cluster(app, d, number=3):
    """Click ② Cluster with a number of groups and wait for them."""
    d.k_combo.setCurrentText(str(number))
    d.cluster_btn.click()
    until(app, lambda: d._shown_number == number and d._job is None and bool(d.groups))


def test_the_buttons_are_where_they_were(window):
    _app, d = window
    row = [d._toolbar_row.itemAt(place).widget() for place in range(d._toolbar_row.count())]
    texts = [one.text() for one in row if one is not None and one.isVisibleTo(d) and hasattr(one, "text")]
    assert [text for text in texts if not text.startswith("K:")] == [
        "① Evaluate K", "↻ Bootstrap K", "↻ Stability", "Color by", "② Cluster", "Everything at once", "Export", "Methods"]
    assert [d.tabs.tabText(place) for place in range(d.tabs.count())] == [
        "① How many groups?", "② What is in the groups?", "③ Where is each particle?",
        "④ Are the groups stable?"]


def test_groups_in_the_table(window):
    app, d = window
    assert d.halves.isHidden()
    cluster(app, d)
    assert [group.name for group in d.groups] == ["Fe", "Si + Fe", "Sn + Bi"]
    sent = d.node.get_output_data()["cluster_source"]["names"]
    assert sorted(name.split("(")[1] for name in sent) == ["Fe)", "Si + Fe)", "Sn + Bi)"]
    assert d.ov_names.count() == 2 and d.node.config["output_names"] == "elements"

    tin = next(group for group in d.groups if group.name == "Sn + Bi")
    d.table.choose(tin.cluster)
    assert "Sn + Bi" in d.group_title.text() and d.group_said.text().startswith("D is different")
    assert d.sample_chart.group is not None and not d.sample_chart.isHidden()

    d._name_group(tin.cluster, "Solder")
    assert any("(Solder)" in name for name in d.node.get_output_data()["cluster_source"]["names"])
    d._name_group(tin.cluster, "")
    assert not any("Solder" in name for name in d.node.get_output_data()["cluster_source"]["names"])

    iron, silicon = d.groups[0], d.groups[1]
    d._join(iron.cluster, silicon.cluster)
    assert len(d.groups) == 2 and d.groups[0].count == iron.count + silicon.count
    assert len(d.node.get_output_data()["cluster_source"]["names"]) == 2
    cluster(app, d, 4)
    assert len(d.groups) == 4


def test_saved_groups_come_back(window):
    from results.cluster.window.main import ClusteringDisplayDialog
    app, d = window
    cluster(app, d)
    d._name_group(d.groups[0].cluster, "Iron")
    again = ClusteringDisplayDialog(d.node, None)
    again.show()
    until(app, lambda: bool(again.groups))
    assert again.groups[0].name == "Iron" and again._shown_number == 3
    again._bar_timer.stop()
    again.close()


def test_the_user_controls_how_the_groups_look(window):
    app, d = window
    cluster(app, d)
    tin = next(group for group in d.groups if group.name == "Sn + Bi")
    d.table.choose(tin.cluster)
    assert len(d.element_chart.found) == 2 and d.element_chart.found[0][0] in ("¹²⁰Sn", "²⁰⁹Bi")
    d.elements_spin.setValue(1)
    assert len(d.element_chart.found) == 1 and d.node.config["groups_elements"] == 1
    small = d.table.whole_size().height()
    d._set_look(groups_text_size=20, groups_font="Times New Roman", groups_labels="Sn")
    assert d.table.whole_size().height() > small and d.element_chart.found[0][0] in ("Sn", "Bi")
    assert not d._look()["samples"]
    d.color_by_combo.setCurrentText("Sample")
    assert set(d.table.painter_of_cells.palette["samples"]) == {"A", "B", "C", "D"}


def test_pictures_of_the_table(window, tmp_path):
    app, d = window
    cluster(app, d)
    for kind in ("png", "pdf", "svg"):
        d._write_picture(str(tmp_path / f"groups.{kind}"))
        assert (tmp_path / f"groups.{kind}").stat().st_size > 1000
    assert b"Si + Fe" in (tmp_path / "groups.svg").read_bytes()
    image = d._picture(2)
    assert image.width() == 2 * d.table.whole_size().width() and not image.isNull()
    d._copy_groups()


def test_strips_and_heatmap_are_still_there(window):
    app, d = window
    cluster(app, d)
    d._open_overview_figure()
    for view in ("Heatmap", "Strips"):
        d._overview_window.view.setCurrentText(view)
        assert d._overview_window.figure.axes
    d._overview_window.close()


def test_stability_is_shown_in_the_window(window):
    """No second window: the result is in its own tab, and is gone when the groups are found again."""
    app, d = window
    cluster(app, d)
    clusters = [group.cluster for group in d.groups]
    assert "Click" in d.stable_label.text() and d.stable_canvas.isHidden()
    d._on_stability_done({"cluster_jaccard": dict.fromkeys(clusters, 0.95), "particle_stability": np.ones(20), "n_boot": 10, "algo": "K-Means"})
    assert d.tabs.tabText(d.tabs.currentIndex()) == "④ Are the groups stable?"
    assert "groups are stable" in d.stable_label.text() and not d.stable_canvas.isHidden()
    assert [tick.get_text() for tick in d.stable_fig.axes[0].get_yticklabels()] == [
        group.name for group in sorted(d.groups, key=lambda group: group.cluster)]
    cluster(app, d, 2)
    assert d.stable_canvas.isHidden()


def test_ten_repeats_unless_a_project_says_more(window):
    from results.cluster.node import ClusteringPlotNode
    from results.cluster.window.settings import ClusteringSettingsDialog
    assert ClusteringPlotNode(None).config["bootstrap_n"] == 10
    _app, d = window
    dialog = ClusteringSettingsDialog({**d.node.config, "bootstrap_n": 50}, d, d.node.input_data)
    assert dialog.bs_n.value() == 50
    dialog.close()
