"""Tests for the SIA manager: outliers, sigma in use, labels, history and projects."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QTableWidget

from loading import sia_stats
from loading.SIA_manager import DEFAULT_SIGMA
from loading.sia_reader import _build_histogram, _weighted_stats

SIGMAS = {27.0: 0.48, 48.0: 0.49, 56.0: 0.50, 63.0: 0.47, 107.0: 0.51,
          140.0: 0.49, 159.0: 0.75, 197.0: 0.50}


def _result():
    """Synthetic worker result with one outlier mass at m/z 159."""
    rng = np.random.default_rng(1)
    c, k = _build_histogram(rng.lognormal(np.log(100), 0.47, 20000), 80)
    overall = np.stack((c, k), axis=1)
    m, s, sig = _weighted_stats(overall[:, 0], overall[:, 1])
    per = {}
    for mass, sg in SIGMAS.items():
        per[f"{mass:.4f}"] = {"distribution": overall, "mass": mass, "mean_signal": m,
                              "std_signal": s, "sigma": sg, "num_points": 5000}
    info = {"source_folder": "/data/sia", "sample_name": "SIA_test", "instrument_type": "Nu Vitesse",
            "total_counts": 1e6, "num_acquisitions": 20000, "num_masses": 200,
            "mass_range": (5.0, 250.0), "distribution_points": len(overall),
            "mean_signal": m, "std_signal": s, "calculated_sigma": sig,
            "analysis_datetime": "2026-10-01T09:00:00Z", "signal_values": overall[:, 0].copy(),
            "weights": overall[:, 1] / overall[:, 1].sum(), "average_single_ion_area": 100.0,
            "num_valid_masses": len(per)}
    return {"single_ion_distribution_data": overall, "single_ion_source_folder": "/data/sia",
            "per_mass_distributions": per, "single_ion_info": info}


@pytest.fixture
def mw(monkeypatch, tmp_path):
    """Main window with message boxes silenced and a temporary history file."""
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(sia_stats, "default_history_path", lambda: str(tmp_path / "sia_history.json"))
    from ui.main_window import MainWindow
    w = MainWindow()
    mgr = w.sia_manager
    mgr._history = None
    mgr._themed_msgbox = lambda *a, **k: None
    w.sample_parameters = {"S1": {"56Fe": {"sigma": 0.55}, "159Tb": {"sigma": 0.55}}}
    yield w
    w.unsaved_changes = False
    w.close()


def _load(w):
    w.sia_manager._on_finished(_result())


def test_loading_applies_sigma_everywhere(mw):
    _load(mw)
    mgr = mw.sia_manager
    sig = mgr.single_ion_info["calculated_sigma"]
    assert mw.detection_panel.sigma_spinbox.value() == pytest.approx(sig, abs=1e-3)
    assert mw._global_sigma == pytest.approx(mw.detection_panel.sigma_spinbox.value())
    for el in mw.sample_parameters["S1"].values():
        assert el["sigma"] == pytest.approx(mw.detection_panel.sigma_spinbox.value())
    assert mgr.sigma_source_label.text().startswith("SIA SIA_test · 2026-10-01")


def test_exclude_outliers_updates_sigma_and_back(mw):
    _load(mw)
    mgr = mw.sia_manager
    overall = mw.detection_panel.sigma_spinbox.value()
    mgr.set_exclude_outliers(True)
    expected = np.mean([v for k, v in SIGMAS.items() if k != 159.0])
    assert mw.detection_panel.sigma_spinbox.value() == pytest.approx(expected, abs=1e-3)
    assert mw.sample_parameters["S1"]["56Fe"]["sigma"] == pytest.approx(mw.detection_panel.sigma_spinbox.value())
    assert "1 outlier excluded" in mgr.sigma_source_label.text()
    mgr.set_exclude_outliers(False)
    assert mw.detection_panel.sigma_spinbox.value() == pytest.approx(overall)


def test_per_isotope_mode_skips_outlier_mass(mw):
    _load(mw)
    mgr = mw.sia_manager
    mw._sigma_mode = "per_isotope"
    mgr._assign_per_mass_sigma(quiet=True)
    assert mw.sample_parameters["S1"]["159Tb"]["sigma"] == pytest.approx(0.75)
    mgr.set_exclude_outliers(True)
    params = mw.sample_parameters["S1"]
    assert params["56Fe"]["sigma"] == pytest.approx(0.50)
    assert params["56Fe"]["_sigma_from_sia"]
    assert params["159Tb"]["sigma"] == pytest.approx(mgr.get_effective_sigma())
    assert not params["159Tb"]["_sigma_from_sia"]
    assert mgr.get_per_mass_sigma(158.93) == pytest.approx(mgr.get_effective_sigma())


def test_hand_edit_is_reported(mw):
    _load(mw)
    mw.detection_panel.sigma_spinbox.setValue(0.6)
    assert mw.sia_manager.sigma_source_label.text().startswith("σ edited by hand")


def test_clear_resets_sigma_and_label(mw):
    _load(mw)
    mgr = mw.sia_manager
    mgr.set_exclude_outliers(True)
    mgr._clear_sia_data()
    assert mw.detection_panel.sigma_spinbox.value() == pytest.approx(DEFAULT_SIGMA)
    assert all(el["sigma"] == DEFAULT_SIGMA for el in mw.sample_parameters["S1"].values())
    assert not mgr._exclude_outliers
    assert not mgr.sigma_source_label.isVisible()


def test_mass_labels_have_isotopes(mw):
    mgr = mw.sia_manager
    assert mgr.mass_label(55.9349) == "⁵⁶Fe"
    assert mgr.isotope_text(57.9353).split(" / ")[0] == "58Ni"


def test_the_window_shows_the_masses_and_leaves_out_outliers(mw):
    _load(mw)
    mgr = mw.sia_manager
    mgr.show_single_ion_info()
    window = mgr.info_window()
    texts = [window.mass_selector.itemText(i) for i in range(window.mass_selector.count())]
    assert texts[0] == "All masses together" and "⁵⁶Fe" in texts and len(texts) == len(SIGMAS) + 1
    window.view.setCurrentText("σ of each mass")
    window.outlier_checkbox.setChecked(True)
    assert mgr._exclude_outliers
    assert window._numbers["used"].text() == f"{mw._global_sigma:.3f}"
    window._open_mass("56.0000")
    assert (window.view.currentText(), window.mass_selector.currentText()) == ("Distribution", "⁵⁶Fe")
    window.view.setCurrentText("Q-Q plot")
    assert "σ = 0.500" in _texts(window.plot)
    window.close()


def _texts(plot):
    return " ".join(item.textItem.toPlainText() for item in plot.getPlotItem().items if hasattr(item, "textItem"))


def test_one_window_for_the_sia(mw):
    """Every click opened another one, and a click in an old one changed the newest."""
    _load(mw)
    mgr = mw.sia_manager
    mgr.show_single_ion_info()
    first = mgr.info_window()
    mgr.show_single_ion_info()
    assert mgr.info_window() is first
    mgr._loading_overlay = True
    mgr._on_finished(_result())
    assert not first.no_compare_button.isHidden() and "SIA_test" in first.no_compare_button.text()
    first.no_compare_button.click()
    assert not mgr.is_overlay_loaded() and first.no_compare_button.isHidden()
    first.close()


def test_a_window_that_closes_is_not_used_again(mw):
    """Qt deletes it a moment later, together with what was shown in it."""
    _load(mw)
    mw.sia_manager.show_single_ion_info()
    first = mw.sia_manager.info_window()
    first.close()
    mw.sia_manager.show_single_ion_info()
    assert mw.sia_manager.info_window() not in (None, first)
    mw.sia_manager.info_window().close()


def test_the_plots_open_their_settings(mw, monkeypatch):
    """A right-click on them raised an error."""
    from widget.plot_settings import PlotSettingsDialog
    _load(mw)
    mw.sia_manager.show_single_ion_info()
    window, opened = mw.sia_manager.info_window(), []
    monkeypatch.setattr(PlotSettingsDialog, "exec", lambda dialog: opened.append(list(dialog.parts)))
    window.plot.open_plot_settings()
    assert opened and opened[0][0].startswith("All masses")
    window.close()


def test_the_table_of_the_masses(mw, tmp_path):
    _load(mw)
    mw.sia_manager.show_single_ion_info()
    mw.sia_manager.info_window().write_table(tmp_path / "sigma.csv")
    lines = (tmp_path / "sigma.csv").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(SIGMAS) + 1 and lines[0].startswith("mass,isotopes")
    assert [line.split(",")[0] for line in lines if line.endswith("yes")] == ["159.0000"]
    mw.sia_manager.info_window().close()


def test_history_records_once_per_sia(mw):
    _load(mw)
    _load(mw)
    hist = mw.sia_manager.history()
    assert len(hist.entries) == 1
    assert hist.entries[0]["sigma"] == pytest.approx(mw.sia_manager.single_ion_info["calculated_sigma"])


def test_history_dialog_lists_sessions(mw):
    _load(mw)
    dlg = mw.sia_manager.show_history_dialog()
    QApplication.processEvents()
    table = dlg.findChild(QTableWidget)
    assert table.rowCount() == 1
    assert table.item(0, 1).text() == "SIA_test"
    dlg.close()


def test_history_message():
    from loading.SIA_manager import SingleIonDistributionManager as M
    assert "earlier session" in M._history_message({"n_previous": 1})
    text = M._history_message({"n_previous": 5, "sigma": "action", "average_single_ion_area": "ok"})
    assert "±3 SD" in text


def test_project_round_trip(mw, monkeypatch):
    from save_export import fast_project_io as fio
    _load(mw)
    mw.sia_manager.set_exclude_outliers(True)
    meta = fio.build_metadata(mw)
    assert meta["sia_state"]["exclude_outliers"]
    mgr = mw.sia_manager
    mgr.single_ion_distribution_data = None
    mgr.single_ion_info = {}
    mgr.per_mass_distributions = {}
    mgr._exclude_outliers = False
    fio._restore_metadata(mw, meta)
    assert mgr.is_sia_loaded()
    assert mgr._exclude_outliers
    assert len(mgr.per_mass_distributions) == len(SIGMAS)
    assert mgr.info_sid_button.isEnabled()


def test_build_result_global_sigma_is_per_mass_mean():
    from loading.sia_reader import SIAWorker
    rng = np.random.default_rng(3)
    n_acq = 40000
    signals = np.zeros((n_acq, 3))
    for j, sg in enumerate((0.4, 0.5, 0.6)):
        hit = rng.random(n_acq) < 0.1
        signals[hit, j] = rng.lognormal(np.log(1000), sg, hit.sum())
    signals[100:110, 2] = 5e6
    pos = signals[signals > 0]
    c, e = np.histogram(pos, bins="auto")
    dist = np.stack((0.5 * (e[:-1] + e[1:]), c), axis=1)
    pzeros = np.count_nonzero(signals, axis=0) / n_acq
    poi2 = 1.0 - np.exp(-pzeros) * (1.0 + pzeros + pzeros ** 2 / 2.0)
    res = SIAWorker()._build_result(dist, "/data/sia", {"AverageSingleIonArea": 1000.0},
                                    np.array([56.0, 89.0, 159.0]), signals, poi2)
    info = res["single_ion_info"]
    summary = sia_stats.summarize_per_mass(res["per_mass_distributions"])
    assert len(res["per_mass_distributions"]) == 3
    assert info["calculated_sigma"] == pytest.approx(summary["mean"])
    assert info["pooled_sigma"] > info["calculated_sigma"]


def test_build_result_leaves_out_masses_blanked_by_the_method():
    """The first one was also closed by the autoblanker for a while."""
    from loading.sia_reader import SIAWorker
    rng = np.random.default_rng(4)
    n_acq = 40000
    signals = np.zeros((n_acq, 3))
    for j in range(3):
        hit = rng.random(n_acq) < 0.1
        signals[hit, j] = rng.lognormal(np.log(1000), 0.5, hit.sum())
    signals[:100, 0] = np.nan
    pos = signals[signals > 0]
    c, e = np.histogram(pos, bins="auto")
    dist = np.stack((0.5 * (e[:-1] + e[1:]), c), axis=1)
    pzeros = np.count_nonzero(signals, axis=0) / n_acq
    poi2 = 1.0 - np.exp(-pzeros) * (1.0 + pzeros + pzeros ** 2 / 2.0)
    blanked = np.array([False, True, False])
    res = SIAWorker()._build_result(dist, "/data/sia", {"AverageSingleIonArea": 1000.0},
                                    np.array([30.0, 44.0, 63.0]), signals, poi2, blanked)
    kept = sorted(d["mass"] for d in res["per_mass_distributions"].values())
    assert kept == [30.0, 63.0]
    assert res["single_ion_info"]["num_blanked_masses"] == 1
    assert res["single_ion_info"]["total_counts"] == pytest.approx(pos.sum())


def test_reading_many_files_deletes_each_worker_once(mw, monkeypatch):
    """The thread and the reader end together again and again without a crash."""
    from PySide6.QtCore import QEventLoop, QTimer

    from loading.sia_reader import SIAWorker

    monkeypatch.setattr(SIAWorker, "process_sia_data",
                        lambda worker, *_: worker.finished.emit(_result()))
    manager = mw.sia_manager
    loop = QEventLoop()
    poll = QTimer()
    poll.timeout.connect(lambda: manager.sia_thread is None and loop.quit())
    poll.start(0)
    for _ in range(40):
        manager._start_sia_processing("folder", "nu")
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        assert manager.sia_thread is None and manager.sia_worker is None
    assert manager.single_ion_info["sample_name"] == "SIA_test"
