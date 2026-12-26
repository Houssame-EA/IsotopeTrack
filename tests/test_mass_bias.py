"""Mass-bias setup: spike, standards before and after, sample choice, and the node using it."""

import math

import numpy as np
import pytest

from results import mass_bias as mb

CERT = 2.38714


def setup(**extra):
    base = {"method": "exponential", "mode": "spike_then_standards", "ref_num": "205Tl",
                "ref_den": "203Tl", "certified": CERT, "standards": ["STD_1", "STD_2"]}
    base.update(extra)
    return mb.setup_of({"mass_bias": base})


def tl(ratio, level=100.0):
    return {"205Tl": level * ratio, "203Tl": level}


MEANS = {"STD_1": tl(2.30), "SPIKED": tl(2.32), "PLAIN": {"205Tl": 0.3, "203Tl": 0.4},
         "STD_2": tl(2.34), "LATE": {}}
TIMES = {"STD_1": "2026-12-01T10:00:00", "SPIKED": "2026-12-01T10:30:00",
         "PLAIN": "2026-12-01T10:15:00", "STD_2": "2026-12-01T11:00:00",
         "LATE": {"raw": "2026-12-01T12:00:00"}}
SAMPLES = ["STD_1", "PLAIN", "SPIKED", "STD_2", "LATE"]


def test_each_sample_follows_the_rule_in_order():
    got = mb.resolve(setup(), SAMPLES, MEANS, TIMES)
    assert got["STD_1"]["kind"] == "standard" and got["STD_1"]["measured"] == pytest.approx(2.30)
    assert got["SPIKED"]["kind"] == "spike" and got["SPIKED"]["measured"] == pytest.approx(2.32)
    assert got["PLAIN"]["kind"] == "between"
    assert got["PLAIN"]["measured"] == pytest.approx(2.31)
    assert got["PLAIN"]["text"] == "between STD_1 and STD_2"
    assert got["LATE"]["kind"] == "nearest" and got["LATE"]["text"] == "STD_2 only (before)"


def test_background_alone_is_not_taken_for_a_spike():
    got = mb.resolve(setup(mode="spike"), SAMPLES, MEANS, TIMES)
    assert got["PLAIN"]["kind"] == "none" and got["PLAIN"]["measured"] is None


def test_standards_only_ignores_the_spike():
    got = mb.resolve(setup(mode="standards"), SAMPLES, MEANS, TIMES)
    assert got["SPIKED"]["kind"] == "between"


def test_without_times_the_standards_are_averaged():
    got = mb.resolve(setup(), ["STD_1", "PLAIN", "STD_2"], MEANS, {})
    assert got["PLAIN"]["kind"] == "standards"
    assert got["PLAIN"]["measured"] == pytest.approx(2.32)


def test_one_typed_value_for_every_sample():
    got = mb.resolve(setup(mode="value", typed=2.33), SAMPLES, MEANS, TIMES)
    assert {e["measured"] for e in got.values()} == {2.33}


def test_a_corrected_standard_returns_its_certified_value():
    s = setup()
    s["resolved"] = mb.resolve(s, SAMPLES, MEANS, TIMES)
    k = mb.factor(s, "205Tl", "203Tl", mb.measured_for(s, "STD_1"))
    assert 2.30 * k == pytest.approx(CERT)


def test_skipped_samples_and_groups():
    s = setup(skip=["SPIKED"], groups={"G": ["STD_1", "STD_2"]})
    s["resolved"] = mb.resolve(s, SAMPLES, MEANS, TIMES)
    assert mb.measured_for(s, "SPIKED") is None
    assert mb.measured_for(s, "G") == pytest.approx(2.32)
    assert mb.legacy_config(s, "SPIKED") == {"correction_method": "None"}
    assert mb.legacy_config(s, "G")["ref_measured_ratio"] == pytest.approx(2.32)


def test_inactive_setups():
    assert not mb.is_active(mb.setup_of({}))
    assert not mb.is_active(setup(certified=0))
    assert mb.factor(setup(method="none"), "208Pb", "206Pb", 2.3) is None


def test_analysis_times_are_read_in_every_form():
    assert mb.seconds({"date": "Unknown"}) is None
    assert mb.seconds("2026-12-01T10:00:00Z") == mb.seconds("2026-12-01T10:00:00+00:00")
    assert math.isclose(mb.seconds(12.5), 12.5)


def test_node_corrects_each_replicate_with_its_own_factor():
    from results.figures.isotope_ratio.correction import factors_for, settings_for
    s = setup(skip=["PLAIN"])
    s["resolved"] = mb.resolve(s, SAMPLES, MEANS, TIMES)
    sources = np.array(["SPIKED", "SPIKED", "PLAIN", "LATE"])
    cfg = {"mass_bias": s, "element1": "208Pb", "element2": "206Pb"}
    f = factors_for(cfg, None, sources, None, None)
    k_spike = mb.factor(s, "208Pb", "206Pb", 2.32)
    assert f[0] == pytest.approx(k_spike) and f[2] == 1.0
    assert f[3] == pytest.approx(mb.factor(s, "208Pb", "206Pb", 2.34))
    assert settings_for(cfg, "SPIKED")["ref_measured_ratio"] == pytest.approx(2.32)
    assert settings_for(cfg, "PLAIN")["correction_method"] == "None"


def test_settings_tab_shows_every_sample(qapp):
    from PySide6.QtCore import Qt

    from results.mass_bias_widget import MassBiasSetupWidget
    w = MassBiasSetupWidget(setup(), ["205Tl", "203Tl", "208Pb", "206Pb"], SAMPLES,
                            means=MEANS, times=TIMES, ratio=("208Pb", "206Pb"))
    assert w.table.rowCount() == len(SAMPLES)
    texts = [w.table.item(r, 2).text() for r in range(len(SAMPLES))]
    assert texts == ["standard", "between STD_1 and STD_2", "spike", "standard",
                     "STD_2 only (before)"]
    w.table.item(2, 0).setCheckState(Qt.Unchecked)
    assert w.setup()["skip"] == ["SPIKED"]
    w._tick_all(True)
    assert w.setup()["skip"] == []
    w.mode.setCurrentIndex(w.mode.findData("value"))
    assert w.typed.isVisibleTo(w) and not w.standards.isVisibleTo(w)
    w.deleteLater()


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_figure_keeps_its_own_edits_and_exports_its_values(qapp):
    from results.mass_bias_widget import MassBiasSetupWidget
    w = MassBiasSetupWidget(setup(plot={"font_size": 13}), ["205Tl", "203Tl"], SAMPLES,
                            means=MEANS, times=TIMES, ratio=("208Pb", "206Pb"))
    assert w.plot._owner_node() is w.plot
    w.plot.config["inline_axis_text"] = {"left": {"text": "Tl ratio"}}
    assert w.setup()["plot"]["inline_axis_text"]["left"]["text"] == "Tl ratio"
    rows = w.plot.table(w.setup(), SAMPLES)
    assert [r["sample"] for r in rows] == SAMPLES
    assert rows[2]["reference used"] == "spike" and rows[2]["K 208Pb/206Pb"] > 1
    w.deleteLater()
